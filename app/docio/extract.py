"""c2a 서류 본문 추출. TXT · MD · CSV · PDF · DOCX · HWPX · HWP(5.x 바이너리).

팀원 C 원본(c2a)은 `.env`가 든 zip 안에 있어 열지 않았다(보안 결정). 공개 형식 명세대로 새로 구현했다.
- HWP: OLE 복합 문서의 BodyText/Section* 스트림(압축 시 raw deflate) → HWPTAG_PARA_TEXT 레코드의 UTF-16 본문
- HWPX/DOCX: zip 안의 XML 본문
업로드 파일은 신뢰하지 않는다: 크기 상한, zip 해제 크기 상한, 실행 없음.
"""

from __future__ import annotations

import io
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import PurePath
from xml.etree import ElementTree as ET

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_UNZIPPED_BYTES = 60 * 1024 * 1024
SUPPORTED = (".txt", ".md", ".csv", ".pdf", ".docx", ".hwpx", ".hwp")


class ExtractError(ValueError):
    """화면에 그대로 보여 줄 수 있는 오류 문장."""


@dataclass
class Extracted:
    text: str
    source_format: str
    warnings: list[str] = field(default_factory=list)


def extract(filename: str, data: bytes) -> Extracted:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ExtractError(f"파일이 너무 큽니다 ({len(data) // 1024 // 1024}MB). 20MB 이하만 올릴 수 있어요.")
    ext = PurePath(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise ExtractError(f"지원하지 않는 형식입니다: {ext or '확장자 없음'} (가능: {', '.join(SUPPORTED)})")
    fn = {".txt": _text, ".md": _text, ".csv": _text, ".pdf": _pdf, ".docx": _docx, ".hwpx": _hwpx, ".hwp": _hwp}[ext]
    try:
        out = fn(data)
    except ExtractError:
        raise
    except Exception as e:  # 손상 파일 등
        raise ExtractError(f"{ext} 파일을 읽지 못했어요. 파일이 손상됐거나 확장자와 실제 형식이 다를 수 있어요. ({type(e).__name__})") from e
    out.text = _tidy(out.text)
    if not out.text.strip():
        out.warnings.append("본문 글자를 찾지 못했어요. 스캔한 이미지 PDF일 수 있어요. 원본(HWP·DOCX)이 있으면 그 파일을 올려 주세요.")
    return out


def _tidy(s: str) -> str:
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    s = re.sub(r"[ \t ]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip() + "\n"


def _text(data: bytes) -> Extracted:
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return Extracted(data.decode(enc), "text" if enc.startswith("utf") else f"text({enc})")
        except UnicodeDecodeError:
            continue
    return Extracted(data.decode("utf-8", errors="replace"), "text", ["일부 글자를 읽지 못했어요(문자 인코딩). UTF-8로 저장해 다시 올리면 정확해요."])


def _pdf(data: bytes) -> Extracted:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as e:
            raise ExtractError("암호가 걸린 PDF는 읽을 수 없어요.") from e
    pages = [(p.extract_text() or "") for p in reader.pages]
    warnings = []
    empty = sum(1 for p in pages if not p.strip())
    if empty and empty < len(pages):
        warnings.append(f"{len(pages)}쪽 중 {empty}쪽은 글자가 없어요(이미지일 수 있어요).")
    warnings.append("PDF 표는 줄 단위로 풀려 읽힐 수 있어요. 숫자 규정은 원문과 대조해 확인하세요.")
    return Extracted("\n\n".join(f"[{i}쪽]\n{t}" for i, t in enumerate(pages, 1)), "pdf", warnings)


def _safe_zip(data: bytes) -> zipfile.ZipFile:
    z = zipfile.ZipFile(io.BytesIO(data))
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
        raise ExtractError("압축을 풀면 너무 큰 파일입니다.")
    return z


def _xml_paragraphs(xml: bytes, para_tag: str, text_tag: str) -> list[str]:
    root = ET.fromstring(xml)
    out = []
    for p in root.iter():
        if p.tag.endswith("}" + para_tag) or p.tag == para_tag:
            t = "".join(x.text or "" for x in p.iter() if x.tag.endswith("}" + text_tag) or x.tag == text_tag)
            out.append(t)
    return out


def _docx(data: bytes) -> Extracted:
    z = _safe_zip(data)
    if "word/document.xml" not in z.namelist():
        raise ExtractError("DOCX 본문을 찾지 못했어요. 워드에서 다시 저장해 올려 주세요.")
    paras = _xml_paragraphs(z.read("word/document.xml"), "p", "t")
    return Extracted("\n".join(paras), "docx")


def _hwpx(data: bytes) -> Extracted:
    z = _safe_zip(data)
    sections = sorted((n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)),
                      key=lambda n: int(re.findall(r"\d+", n)[-1]))
    if not sections:
        raise ExtractError("HWPX 본문을 찾지 못했어요. 한글에서 다시 저장해 올려 주세요.")
    paras: list[str] = []
    for n in sections:
        paras += _xml_paragraphs(z.read(n), "p", "t")
    return Extracted("\n".join(paras), "hwpx",
                     ["HWPX 표는 칸 순서대로 줄바꿈되어 읽혀요. 표 구조(칸 위치)는 남지 않아요."])


# ── HWP 5.x 바이너리 ──
HWPTAG_PARA_TEXT = 67
_ONE_UNIT_CTRL = {0, 10, 13} | set(range(24, 32))


def _hwp_records(stream: bytes):
    i, n = 0, len(stream)
    while i + 4 <= n:
        (header,) = struct.unpack_from("<I", stream, i)
        tag, size = header & 0x3FF, (header >> 20) & 0xFFF
        i += 4
        if size == 0xFFF:
            (size,) = struct.unpack_from("<I", stream, i)
            i += 4
        yield tag, stream[i:i + size]
        i += size


def _hwp_para_text(payload: bytes) -> str:
    out, i, n = [], 0, len(payload) // 2
    units = struct.unpack(f"<{n}H", payload[: n * 2])
    while i < n:
        c = units[i]
        if c < 32:
            if c in (10, 13):
                out.append("\n")
            elif c == 9:
                out.append("\t")
            i += 1 if c in _ONE_UNIT_CTRL else 8
            continue
        out.append(chr(c))
        i += 1
    return "".join(out)


def _hwp(data: bytes) -> Extracted:
    import olefile

    if not olefile.isOleFile(io.BytesIO(data)):
        raise ExtractError("HWP 5.x 형식이 아닙니다. HWP 3.x 이하 파일은 한글에서 HWPX나 PDF로 저장해 올려 주세요.")
    ole = olefile.OleFileIO(io.BytesIO(data))
    header = ole.openstream("FileHeader").read()
    flags = struct.unpack_from("<I", header, 36)[0]
    compressed, encrypted, distribution = bool(flags & 1), bool(flags & 2), bool(flags & 4)
    if encrypted:
        raise ExtractError("암호가 걸린 HWP는 읽을 수 없어요.")
    if distribution:
        raise ExtractError("배포용 문서(복사 방지)는 읽을 수 없어요. 원본 HWP나 PDF로 올려 주세요.")
    sections = sorted((e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText" and e[1].startswith("Section")),
                      key=lambda e: int(e[1][7:] or 0))
    texts = []
    total = 0
    for e in sections:
        raw = ole.openstream(e).read()
        if compressed:
            d = zlib.decompressobj(-15)
            raw = d.decompress(raw, MAX_UNZIPPED_BYTES)
        total += len(raw)
        if total > MAX_UNZIPPED_BYTES:
            raise ExtractError("압축을 풀면 너무 큰 파일입니다.")
        texts += [_hwp_para_text(p) for tag, p in _hwp_records(raw) if tag == HWPTAG_PARA_TEXT]
    return Extracted("".join(t if t.endswith("\n") else t + "\n" for t in texts), "hwp",
                     ["HWP 표는 칸 순서대로 줄바꿈되어 읽혀요. 표 구조(칸 위치)는 남지 않아요."])
