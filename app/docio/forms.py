"""c10a 기관 서식 원본 채우기. 칸 찾기와 쓰기는 코드, 칸에 넣을 값 고르기만 AI(agents/forms.py).

- DOCX: 표의 '라벨 칸 → 바로 오른쪽(또는 아래) 빈 칸' 쌍, 그리고 문단·칸 안의 {{항목}} 자리
- HWPX: {{항목}} 자리만 (표 칸 구조를 직접 고치면 한글에서 파일이 깨질 위험이 있어 보류)
원본의 모양(글꼴·표·병합)은 건드리지 않고 빈 칸에 글자만 넣는다.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

from docx import Document

from app.docio.extract import MAX_UNZIPPED_BYTES, ExtractError

PH = re.compile(r"\{\{\s*([^{}]{1,40}?)\s*\}\}")
MAX_SLOTS = 120


@dataclass
class Slot:
    id: str
    label: str
    context: str


def _cell_text(cell) -> str:
    return "\n".join(p.text for p in cell.paragraphs).strip()


def docx_slots(data: bytes) -> list[Slot]:
    doc = Document(io.BytesIO(data))
    slots: list[Slot] = []
    seen: set[str] = set()
    for ti, t in enumerate(doc.tables):
        for ri, row in enumerate(t.rows):
            cells = row.cells
            for ci in range(len(cells) - 1):
                label, val = _cell_text(cells[ci]), _cell_text(cells[ci + 1])
                if label and not val and len(label) <= 40 and cells[ci]._tc is not cells[ci + 1]._tc:
                    sid = f"t{ti}r{ri}c{ci + 1}"
                    if sid not in seen:
                        seen.add(sid)
                        head = " / ".join(_cell_text(c) for c in t.rows[0].cells[:4]) if ri else ""
                        slots.append(Slot(sid, label, f"표 {ti + 1}" + (f" (머리행: {head[:60]})" if head else "")))
    texts = [p.text for p in doc.paragraphs] + [_cell_text(c) for t in doc.tables for r in t.rows for c in r.cells]
    for txt in texts:
        for m in PH.finditer(txt):
            sid = "ph:" + m.group(1).strip()
            if sid not in seen:
                seen.add(sid)
                slots.append(Slot(sid, m.group(1).strip(), "자리 표시"))
    return slots[:MAX_SLOTS]


def _set_cell(cell, text: str) -> None:
    p = cell.paragraphs[0]
    lines = text.split("\n")
    if p.runs:
        p.runs[0].text = lines[0]
    else:
        p.add_run(lines[0])
    for line in lines[1:]:
        cell.add_paragraph(line)


def _replace_in_paragraph(p, values: dict[str, str]) -> None:
    full = p.text
    if "{{" not in full:
        return
    new = PH.sub(lambda m: values.get("ph:" + m.group(1).strip(), m.group(0)), full)
    if new == full:
        return
    # 자리 표시가 여러 run에 걸쳐 쪼개져 있을 수 있어 첫 run에 합쳐 쓰고 나머지는 비운다(첫 run 서식 유지)
    if p.runs:
        p.runs[0].text = new
        for r in p.runs[1:]:
            r.text = ""


def fill_docx(data: bytes, values: dict[str, str]) -> bytes:
    doc = Document(io.BytesIO(data))
    for ti, t in enumerate(doc.tables):
        for ri, row in enumerate(t.rows):
            for ci, cell in enumerate(row.cells):
                sid = f"t{ti}r{ri}c{ci}"
                if sid in values and not _cell_text(cell):
                    _set_cell(cell, values[sid])
                for p in cell.paragraphs:
                    _replace_in_paragraph(p, values)
    for p in doc.paragraphs:
        _replace_in_paragraph(p, values)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _hwpx_sections(z: zipfile.ZipFile) -> list[str]:
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
        raise ExtractError("압축을 풀면 너무 큰 파일입니다.")
    return [n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)]


def hwpx_slots(data: bytes) -> list[Slot]:
    z = zipfile.ZipFile(io.BytesIO(data))
    out, seen = [], set()
    for n in _hwpx_sections(z):
        # 글자 노드 경계를 무시하고 찾기 위해 태그를 지운 본문에서 자리 표시를 찾는다
        text = re.sub(r"<[^>]+>", "", z.read(n).decode("utf-8", errors="replace"))
        for m in PH.finditer(text):
            sid = "ph:" + m.group(1).strip()
            if sid not in seen:
                seen.add(sid)
                out.append(Slot(sid, m.group(1).strip(), "자리 표시"))
    return out[:MAX_SLOTS]


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fill_hwpx(data: bytes, values: dict[str, str]) -> tuple[bytes, list[str]]:
    """같은 글자 노드 안에 온전히 들어 있는 {{항목}}만 바꾼다. 노드가 쪼개진 자리는 건너뛰고 목록으로 돌려준다."""
    src = zipfile.ZipFile(io.BytesIO(data))
    sections = set(_hwpx_sections(src))
    buf = io.BytesIO()
    skipped: set[str] = set()
    with zipfile.ZipFile(buf, "w") as out:
        for info in src.infolist():
            raw = src.read(info.filename)
            if info.filename in sections:
                xml = raw.decode("utf-8")
                xml = PH.sub(lambda m: _xml_escape(values.get("ph:" + m.group(1).strip(), m.group(0))), xml)
                plain = re.sub(r"<[^>]+>", "", xml)
                skipped |= {m.group(1).strip() for m in PH.finditer(plain) if "ph:" + m.group(1).strip() in values}
                raw = xml.encode("utf-8")
            # mimetype은 압축하지 않고 첫 항목으로 둔다(HWPX·OPC 규칙)
            ct = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            out.writestr(info, raw, compress_type=ct)
    return buf.getvalue(), sorted(skipped)
