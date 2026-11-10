"""c10a 기관 서식 원본 채우기. 칸 찾기와 쓰기는 코드, 칸에 넣을 값 고르기만 AI(agents/forms.py).

- DOCX: 표의 '라벨 칸 → 바로 오른쪽(또는 아래) 빈 칸' 쌍, 그리고 문단·칸 안의 {{항목}} 자리
- HWPX: 표의 빈 칸(또는 '[확인 필요: …]'·'[작성 필요: …]' 표시만 있는 칸)과 {{항목}} 자리.
  칸 이름은 같은 행 왼쪽의 항목명과 표 첫 행(머리행)의 열 이름으로 정한다. 병합 칸은 cellAddr·cellSpan으로 계산.
원본의 모양(글꼴·표·병합)은 건드리지 않고 빈 칸에 글자만 넣는다. HWPX는 바꾼 문단의 줄 배치 캐시
(linesegarray)만 지워 한글이 다시 배치하게 한다.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from lxml import etree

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


def _mark(run, text: str) -> None:
    """[확인 필요]가 든 값은 노란 형광으로 표시(브랜드 규칙: 근거·확인 필요 = 실마리 노랑)."""
    if "[확인 필요" in text:
        run.font.highlight_color = WD_COLOR_INDEX.YELLOW


def _set_cell(cell, text: str) -> None:
    p = cell.paragraphs[0]
    lines = text.split("\n")
    if p.runs:
        p.runs[0].text = lines[0]
        _mark(p.runs[0], text)
    else:
        _mark(p.add_run(lines[0]), text)
    for line in lines[1:]:
        _mark(cell.add_paragraph().add_run(line), text)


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
        _mark(p.runs[0], new)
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


HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
# 칸을 '채울 자리'로 보는 표시: 비었거나, 이 표시 하나만 있는 칸
MARKER = re.compile(r"^(?:\[(?:확인 필요|작성 필요|운영자 입력 필요|운영자 작성 필요)[^\]]*\]"
                    r"|0+\s*[가-힣㎡%]{0,2})$")  # 서식의 '000만원'·'00대'·'0%' 같은 빈 자리도 포함
# 글자 말고 다른 내용(그림·표·도형 등)이 든 칸은 건드리지 않는다
OBJECTS = {"tbl", "pic", "equation", "ole", "rect", "ellipse", "line", "arc", "polygon", "curve",
           "connectLine", "container", "textart", "video", "chart"}
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)


def _hwpx_sections(z: zipfile.ZipFile) -> list[str]:
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
        raise ExtractError("압축을 풀면 너무 큰 파일입니다.")
    names = [n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)]
    return sorted(names, key=lambda n: int(re.findall(r"\d+", n)[-1]))


def _owner(el, tag: str):
    return next(el.iterancestors(HP + tag), None)


def _tc_text(tc) -> str:
    """이 칸 자신의 글자(안에 든 표의 글자는 뺀다)."""
    return "".join(t.xpath("string()") for t in tc.iter(HP + "t") if _owner(t, "tc") is tc).strip()


def _tc_has_object(tc) -> bool:
    return any(etree.QName(e).localname in OBJECTS for e in tc.iterdescendants() if isinstance(e.tag, str))


def _fillable(tc) -> bool:
    txt = _tc_text(tc)
    return (not txt or bool(MARKER.match(txt))) and not _tc_has_object(tc)


def _is_label(txt: str) -> bool:
    return bool(txt) and len(txt) <= 40 and not MARKER.match(txt)


def _grid(tbl) -> tuple[list[tuple[int, int, object]], dict[tuple[int, int], object]]:
    """(행, 열, 칸) 목록과 병합을 펼친 (행, 열) → 칸 지도."""
    cells, grid = [], {}
    for tr in tbl.findall(HP + "tr"):
        for tc in tr.findall(HP + "tc"):
            a, sp = tc.find(HP + "cellAddr"), tc.find(HP + "cellSpan")
            if a is None:
                continue
            r, c = int(a.get("rowAddr", 0)), int(a.get("colAddr", 0))
            rs = int(sp.get("rowSpan", 1)) if sp is not None else 1
            cs = int(sp.get("colSpan", 1)) if sp is not None else 1
            cells.append((r, c, tc))
            for dr in range(max(rs, 1)):
                for dc in range(max(cs, 1)):
                    grid[(r + dr, c + dc)] = tc
    return cells, grid


def _table_slots(root, sec: int) -> list[tuple[Slot, object]]:
    out: list[tuple[Slot, object]] = []
    for ti, tbl in enumerate(root.iter(HP + "tbl")):
        cells, grid = _grid(tbl)
        top = [tc for (r, _, tc) in cells if r == 0]
        # 첫 행이 전부 항목명이면 머리행으로 본다
        header = bool(top) and all(_is_label(_tc_text(tc)) for tc in top)
        multi_rows = len({r for r, _, _ in cells}) > 1
        for r, c, tc in cells:
            if not _fillable(tc):
                continue
            row_label = ""
            for cc in range(c - 1, -1, -1):
                left = grid.get((r, cc))
                if left is None or left is tc:
                    continue
                if _is_label(_tc_text(left)):
                    row_label = _tc_text(left)
                    break
            col_label = ""
            if header and r > 0 and multi_rows:
                above = grid.get((0, c))
                col_label = _tc_text(above) if above is not None else ""
            if not row_label and not col_label:
                continue
            label = f"{row_label} / {col_label}" if row_label and col_label else row_label or col_label
            ctx = f"표 {ti + 1} {r + 1}행" + (f" (머리행: {' / '.join(_tc_text(x) for x in top[:6])[:60]})" if header else "")
            out.append((Slot(f"h{sec}t{ti}r{r}c{c}", label[:80], ctx), tc))
    return out


def _parse(raw: bytes):
    return etree.fromstring(raw, _PARSER)


def hwpx_slots(data: bytes) -> list[Slot]:
    z = zipfile.ZipFile(io.BytesIO(data))
    out: list[Slot] = []
    seen: set[str] = set()
    for si, n in enumerate(_hwpx_sections(z)):
        raw = z.read(n)
        for slot, _ in _table_slots(_parse(raw), si):
            out.append(slot)
            seen.add(slot.id)
        # 글자 노드 경계를 무시하고 찾기 위해 태그를 지운 본문에서 자리 표시를 찾는다
        text = re.sub(r"<[^>]+>", "", raw.decode("utf-8", errors="replace"))
        for m in PH.finditer(text):
            sid = "ph:" + m.group(1).strip()
            if sid not in seen:
                seen.add(sid)
                out.append(Slot(sid, m.group(1).strip(), "자리 표시"))
    return out[:MAX_SLOTS]


def _write_cell(tc, text: str) -> None:
    """칸의 첫 문단·첫 글자 묶음(run) 서식을 그대로 쓰고 글자만 바꾼다. 줄바꿈은 hp:lineBreak."""
    sub = tc.find(HP + "subList")
    paras = sub.findall(HP + "p") if sub is not None else []
    if not paras:
        return
    p = paras[0]
    for extra in paras[1:]:
        sub.remove(extra)
    runs = p.findall(HP + "run")
    if runs:
        run = runs[0]
        for other in runs[1:]:
            # 글자만 든 묶음은 지우고, 조판 부호 등 다른 것이 든 묶음은 남긴다
            if all(etree.QName(ch).localname == "t" for ch in other if isinstance(ch.tag, str)):
                p.remove(other)
        for ch in [ch for ch in run if isinstance(ch.tag, str) and etree.QName(ch).localname == "t"]:
            run.remove(ch)
    else:
        run = etree.Element(HP + "run", charPrIDRef="0")
        p.insert(0, run)
    t = etree.SubElement(run, HP + "t")
    lines = text.split("\n")
    t.text = lines[0]
    for line in lines[1:]:
        br = etree.SubElement(t, HP + "lineBreak")
        br.tail = line
    # 줄 배치 캐시는 옛 글자 기준이므로 지운다(한글이 열 때 다시 계산)
    for lsa in p.findall(HP + "linesegarray"):
        p.remove(lsa)


def _serialize(root, raw: bytes) -> bytes:
    decl = re.match(rb"<\?xml[^>]*\?>", raw)
    body = etree.tostring(root, encoding="unicode").encode("utf-8")
    return (decl.group(0) if decl else b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>') + body


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fill_hwpx(data: bytes, values: dict[str, str]) -> tuple[bytes, list[str]]:
    """표 칸은 구조를 따라 쓰고, {{항목}}은 같은 글자 노드 안에 온전히 든 것만 바꾼다.
    노드가 쪼개진 자리는 건너뛰고 그 이름 목록을 돌려준다. 바꿀 것이 없는 섹션은 원본 바이트 그대로 둔다."""
    src = zipfile.ZipFile(io.BytesIO(data))
    sections = {n: i for i, n in enumerate(_hwpx_sections(src))}
    buf = io.BytesIO()
    skipped: set[str] = set()
    with zipfile.ZipFile(buf, "w") as out:
        for info in src.infolist():
            raw = src.read(info.filename)
            if info.filename in sections:
                si = sections[info.filename]
                targets = [(s, tc) for s, tc in _table_slots(_parse(raw), si) if s.id in values]
                if targets:
                    root = _parse(raw)
                    for s, tc in _table_slots(root, si):
                        if s.id in values:
                            _write_cell(tc, values[s.id])
                    raw = _serialize(root, raw)
                xml = raw.decode("utf-8")
                if "{{" in xml:
                    new = PH.sub(lambda m: _xml_escape(values.get("ph:" + m.group(1).strip(), m.group(0))), xml)
                    plain = re.sub(r"<[^>]+>", "", new)
                    skipped |= {m.group(1).strip() for m in PH.finditer(plain) if "ph:" + m.group(1).strip() in values}
                    if new != xml:
                        raw = new.encode("utf-8")
            # mimetype은 압축하지 않고 첫 항목으로 둔다(HWPX·OPC 규칙)
            ct = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            out.writestr(info, raw, compress_type=ct)
    return buf.getvalue(), sorted(skipped)
