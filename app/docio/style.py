"""문서 서식 규칙(하우스 스타일) — 엑셀·워드·파워포인트가 같은 '암묵적 규칙'을 따르게 한 곳에 모은다.

사람이 손으로 다듬을 때 하는 일을 코드로 옮겼다. 규칙과 이유는 docs/문서_서식_규칙.md.

1. 글꼴: 한글·영문·숫자 모두 한 글꼴(맑은 고딕). 워드·파워포인트는 동아시아 글꼴 칸까지 채워야 한글이 바뀐다.
2. 용지·여백: A4. 워드 위 20 · 아래 15 · 좌우 20mm. 엑셀 인쇄 위아래 15 · 좌우 10mm, 너비 1쪽 맞춤.
3. 정렬은 칸이 아니라 '열' 단위로 정한다(한 열 안에서 정렬이 섞이면 지저분해 보인다).
   - 큰 수·소수 열(금액 등, 5자 이상): 오른쪽(천 단위 쉼표) · 작은 정수 열(주차·시간): 가운데
   - 짧은 값 열(가장 긴 값이 SHORT자 이하): 가운데 · 긴 글 열: 왼쪽
   - 모든 행이 같은 값인 열은 표에서 빼고 표 제목에 한 번만 적는다(예: 과정 이름)
   - 열 너비: 짧은 열은 내용만큼, 남는 폭은 긴 글 열이 나눠 갖는다. 머리행 글자는 단어 중간에서 끊기지 않게
   - 머리행은 항상 가운데·굵게·옅은 배경. 세로는 가운데(여러 줄 글 열만 위)
4. 길지 않은 한 줄 문장(제목·부제·표 제목·메타 줄·빈 결과 안내)은 가운데. 여러 줄 본문은 양쪽 정렬.
5. 표: 얇은 회색 안쪽 선 + 조금 진한 바깥 선, 셀 안 여백, 머리행 쪽마다 반복, 행이 쪽 사이에서 쪼개지지 않게.
6. 위아래 숨: 제목 앞을 넓게 · 뒤를 좁게(제목이 아래 내용에 붙어 보이게), 표 앞뒤 한 줄 간격, 본문 줄간격 160%.
"""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Literal

FONT = os.environ.get("UCA_DOC_FONT", "맑은 고딕")    # 기관 글꼴이 따로 있으면 환경 변수로 바꾼다
INK = "1E2129"              # 본문 글자
ACCENT = "2B55C8"           # 쪽빛(제목·머리행 선)
HEAD_FILL = "E9EEFB"        # 머리행 배경(쪽빛 옅게)
LINE = "B9BFCA"             # 안쪽 선
EDGE = "6B7484"             # 바깥 선
SHORT = 12                  # 이 글자 수 이하면 '짧은 값'
SHORT_SENTENCE = 40         # 이 글자 수 이하 한 줄 문장은 가운데에 둘 수 있다

Align = Literal["left", "center", "right"]
_NUM = re.compile(r"^[-+]?\d{1,3}(,\d{3})*(\.\d+)?%?$|^[-+]?\d+(\.\d+)?%?$")


def text_width(s: object) -> int:
    """화면 폭 단위: 한글·전각 = 2, 그 밖 = 1. 엑셀 열 너비 계산용."""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(s or ""))


def is_number(v: object) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, int | float):
        return True
    return isinstance(v, str) and bool(_NUM.match(v.strip()))


def column_align(values: list[object], header: str = "") -> Align:
    """열 하나의 정렬. 비어 있는 칸은 판단에서 뺀다."""
    vals = [v for v in values if v not in (None, "")]
    if not vals:
        return "center"
    if all(is_number(v) for v in vals):
        big = any(len(f"{v:,g}" if isinstance(v, int | float) else str(v)) >= 5 for v in vals)
        return "right" if big else "center"
    longest = max(len(str(v)) for v in vals)
    if longest <= SHORT and not any("\n" in str(v) for v in vals):
        return "center"
    return "left"


def is_short_sentence(s: str) -> bool:
    s = s.strip()
    return bool(s) and "\n" not in s and len(s) <= SHORT_SENTENCE


# ── 엑셀(openpyxl) ─────────────────────────────────────────

def xlsx_sheet(ws, *, header_row: int = 1, title: str = "", landscape: bool | None = None,
               max_width: int = 60, number_format: str = "#,##0.##") -> None:
    """표 모양 시트 하나를 규칙대로 다듬는다. header_row 위의 행(제목)은 건드리지 않는다."""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    last_row, last_col = ws.max_row, ws.max_column
    if last_col == 0:
        return
    inner, edge = Side(style="thin", color=LINE), Side(style="medium", color=EDGE)
    body_font, head_font = Font(name=FONT, size=10, color=INK), Font(name=FONT, size=10, bold=True, color=INK)
    fill = PatternFill("solid", fgColor=HEAD_FILL)
    widths: dict[int, int] = {}
    for ci in range(1, last_col + 1):
        col = [ws.cell(r, ci).value for r in range(header_row + 1, last_row + 1)]
        align = column_align(col)
        multiline = align == "left" and any(text_width(v) > max_width for v in col)
        head = ws.cell(header_row, ci)
        head.font, head.fill = head_font, fill
        head.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for ri in range(header_row + 1, last_row + 1):
            c = ws.cell(ri, ci)
            if c.coordinate in ws.merged_cells and c.value is None:
                continue
            c.font = body_font
            c.alignment = Alignment(horizontal=align, vertical="top" if multiline else "center", wrap_text=True)
            if align == "right" and isinstance(c.value, int | float) and not isinstance(c.value, bool):
                c.number_format = number_format
        for ri in range(header_row, last_row + 1):
            c = ws.cell(ri, ci)
            c.border = Border(left=edge if ci == 1 else inner, right=edge if ci == last_col else inner,
                              top=edge if ri == header_row else inner, bottom=edge if ri == last_row else inner)
        longest = max([text_width(head.value)] + [max((text_width(x) for x in str(v).split("\n")), default=0)
                                                   for v in col if v is not None])
        widths[ci] = min(max(6, longest + 2), max_width)
    for ci, w in widths.items():
        ws.column_dimensions[get_column_letter(ci)].width = w
    ws.row_dimensions[header_row].height = 24
    ws.freeze_panes = ws.cell(header_row + 1, 1).coordinate
    xlsx_print(ws, header_row=header_row, title=title,
               landscape=landscape if landscape is not None else sum(widths.values()) > 100)


def xlsx_print(ws, *, header_row: int = 1, title: str = "", landscape: bool = False) -> None:
    """인쇄 설정: A4, 여백, 너비 1쪽 맞춤(높이는 자유), 머리행 반복, 가운데 놓기, 머리글·쪽 번호."""
    from openpyxl.worksheet.properties import PageSetupProperties

    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    m = ws.page_margins                       # 인치 단위: 위아래 15mm, 좌우 10mm, 머리글·바닥글 8mm
    m.top = m.bottom = 15 / 25.4
    m.left = m.right = 10 / 25.4
    m.header = m.footer = 8 / 25.4
    ws.print_options.horizontalCentered = True
    ws.print_title_rows = f"{header_row}:{header_row}"
    ws.oddHeader.center.text = title.replace("&", "&&")
    ws.oddHeader.center.font, ws.oddHeader.center.size = FONT, 9
    ws.oddFooter.center.text = "&P / &N"
    ws.oddFooter.center.font, ws.oddFooter.center.size = FONT, 9


# ── 워드(python-docx) ─────────────────────────────────────

def _rfonts(el, font: str = FONT) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    rpr = el.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(k), font)
    for k in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):   # 테마 글꼴이 이기지 않게
        rf.attrib.pop(qn(k), None)


def docx_setup(doc) -> None:
    """A4·여백·글꼴·줄간격·제목 숨. 문서를 만든 직후 한 번 부른다."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt, RGBColor

    for s in doc.sections:
        s.page_width, s.page_height = Mm(210), Mm(297)
        s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Mm(20), Mm(15), Mm(20), Mm(20)
        s.header_distance = s.footer_distance = Mm(10)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size, normal.font.color.rgb = FONT, Pt(10.5), RGBColor.from_string(INK)
    _rfonts(normal.element)
    pf = normal.paragraph_format
    pf.line_spacing, pf.space_before, pf.space_after = 1.6, Pt(0), Pt(4)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    sizes = {"Title": 20, "Heading 1": 14, "Heading 2": 12, "Heading 3": 11}
    for name, size in sizes.items():
        try:
            st = doc.styles[name]
        except KeyError:
            continue
        st.font.name, st.font.size, st.font.bold = FONT, Pt(size), True
        st.font.color.rgb = RGBColor.from_string(ACCENT if name in ("Title", "Heading 1") else INK)
        _rfonts(st.element)
        f = st.paragraph_format
        f.space_before, f.space_after, f.line_spacing = Pt(size * 1.2 if name != "Title" else 0), Pt(size * 0.4), 1.3
        f.keep_with_next = True                    # 제목만 쪽 끝에 홀로 남지 않게
        f.alignment = WD_ALIGN_PARAGRAPH.CENTER if name == "Title" else WD_ALIGN_PARAGRAPH.LEFT
    for name in ("List Bullet", "List Number"):
        try:
            f = doc.styles[name].paragraph_format
            f.space_after, f.line_spacing = Pt(2), 1.5
            f.alignment = WD_ALIGN_PARAGRAPH.LEFT
        except KeyError:
            pass
    # 쪽 번호(바닥글 가운데)
    _page_number(doc.sections[0].footer.paragraphs[0])


def _page_number(p) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        r = p.add_run()
        r.font.size = Pt(9)
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        r._r.append(el)


def docx_center(p):
    """길지 않은 한 줄(메타·안내·표 제목)은 가운데."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def docx_caption(doc, text: str):
    """표 위 제목: 가운데·굵게, 표에 붙게."""
    from docx.shared import Pt
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(8), Pt(4)
    p.paragraph_format.keep_with_next = True
    return docx_center(p)


def docx_table(doc, head: list[str], rows: list[list], *, size: float = 9, widths_mm: list[float] | None = None):
    """규칙대로 그린 표: 열 정렬·머리행 배경·반복·쪼개짐 막기·셀 여백·선."""
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt

    al = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}
    aligns = [column_align([r[i] for r in rows]) for i in range(len(head))]
    t = doc.add_table(rows=1, cols=len(head))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{edge}")
        outer = edge in ("top", "left", "bottom", "right")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "8" if outer else "4")
        b.set(qn("w:color"), EDGE if outer else LINE)
        borders.append(b)
    tbl_pr.append(borders)
    mar = OxmlElement("w:tblCellMar")                 # 셀 안 여백: 위아래 1mm, 좌우 1.5mm
    for side, tw in (("top", 57), ("bottom", 57), ("left", 85), ("right", 85)):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(tw))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tbl_pr.append(mar)

    def fill(cell, value, align, *, header=False):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = al["center"] if header else al[align]
        pf = p.paragraph_format
        pf.space_before, pf.space_after, pf.line_spacing = Pt(0), Pt(0), 1.25
        run = p.add_run("" if value is None else (f"{value:,g}" if is_number(value) and not isinstance(value, str) else str(value)))
        run.font.size, run.bold = Pt(size), header
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        if header:
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), HEAD_FILL)
            cell._tc.get_or_add_tcPr().append(shd)

    for i, h in enumerate(head):
        fill(t.rows[0].cells[i], h, "center", header=True)
    trp = t.rows[0]._tr.get_or_add_trPr()
    trp.append(OxmlElement("w:tblHeader"))            # 머리행을 쪽마다 반복
    for r in rows:
        row = t.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))   # 한 행이 두 쪽에 걸치지 않게
        for i, v in enumerate(r):
            fill(row.cells[i], v, aligns[i])
    if widths_mm:
        t.autofit = False
        layout = OxmlElement("w:tblLayout")
        layout.set(qn("w:type"), "fixed")
        tbl_pr.append(layout)
        for i, w in enumerate(widths_mm):
            t.columns[i].width = Mm(w)
            for cell in t.columns[i].cells:
                cell.width = Mm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)   # 표 뒤 숨 한 줄
    return t


def constant_columns(head: list[str], rows: list[list]) -> tuple[list[str], list[list], list[str]]:
    """모든 행이 같은 값인 열을 빼고 (머리, 행, ['열: 값' …])을 돌려준다. 행이 2개 미만이면 그대로."""
    if len(rows) < 2:
        return head, rows, []
    keep = [i for i in range(len(head)) if len({str(r[i]) for r in rows}) > 1]
    fmt = lambda v: f"{v:,g}" if isinstance(v, int | float) and not isinstance(v, bool) else str(v)
    gone = [f"{head[i]}: {fmt(rows[0][i])}" for i in range(len(head)) if i not in keep and rows[0][i] not in (None, "")]
    return [head[i] for i in keep], [[r[i] for i in keep] for r in rows], gone


def docx_widths(head: list[str], rows: list[list], total_mm: float = 170, size: float = 9) -> list[float]:
    """짧은 열(가운데·숫자)은 내용 폭만큼, 남는 폭은 긴 글 열이 내용 길이 비율로 나눈다(최소 22mm)."""
    unit = size * 0.3528 * 0.55            # 반각 한 칸 폭(mm) ≈ 글자 크기(pt→mm)의 0.55배
    pad = 4.4                              # 셀 좌우 여백 3mm + 글꼴 차이 여유
    fixed, flex = {}, {}
    for i, h in enumerate(head):
        col = [r[i] for r in rows]
        words = str(h).split() or [""]
        head_w = max(max(text_width(w) for w in words), (text_width(h) + 1) // 2)   # 머리행은 두 줄까지, 단어는 안 끊음
        body_w = max([text_width(v) for v in col if v is not None] or [0])
        if column_align(col) != "left":
            fixed[i] = max(head_w, body_w) * unit + pad
        else:
            flex[i] = max(body_w, head_w, 8)
    room = total_mm - sum(fixed.values())
    if flex and room < 22 * len(flex):              # 짧은 열이 너무 많으면 모두 비율로 줄인다
        scale = (total_mm - 22 * len(flex)) / max(sum(fixed.values()), 1)
        fixed = {k: v * scale for k, v in fixed.items()}
        room = total_mm - sum(fixed.values())
    total_flex = sum(flex.values()) or 1
    out = []
    for i in range(len(head)):
        if i in fixed:
            out.append(fixed[i] if flex else fixed[i] * total_mm / sum(fixed.values()))
        else:
            out.append(room * flex[i] / total_flex)
    return out


# ── 파워포인트(python-pptx) ─────────────────────────────────

def pptx_font(text_frame, *, font: str = FONT) -> None:
    """한글이 실제로 바뀌도록 라틴·동아시아 글꼴을 모두 지정."""
    from pptx.oxml.ns import qn
    for p in text_frame.paragraphs:
        for r in p.runs:
            r.font.name = font
            rpr = r._r.get_or_add_rPr()
            for tag in ("a:ea", "a:cs"):
                el = rpr.find(qn(tag))
                if el is None:
                    el = rpr.makeelement(qn(tag), {})
                    rpr.append(el)
                el.set("typeface", font)


def pptx_table(tbl, *, size: int = 11) -> None:
    """머리행 쪽빛 배경·흰 글자·가운데, 열 정렬 규칙, 셀 여백."""
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt

    al = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
    rows = list(tbl.rows)
    ncol = len(tbl.columns)
    aligns = [column_align([r.cells[i].text for r in rows[1:]]) for i in range(ncol)]
    for ri, r in enumerate(rows):
        for ci, c in enumerate(r.cells):
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.margin_left = c.margin_right = Pt(6)
            c.margin_top = c.margin_bottom = Pt(3)
            for p in c.text_frame.paragraphs:
                p.alignment = PP_ALIGN.CENTER if ri == 0 else al[aligns[ci]]
                for run in p.runs:
                    run.font.size, run.font.bold = Pt(size), ri == 0
                    if ri == 0:
                        run.font.color.rgb = RGBColor.from_string("FFFFFF")
            if ri == 0:
                c.fill.solid()
                c.fill.fore_color.rgb = RGBColor.from_string(ACCENT)
            pptx_font(c.text_frame)


def pptx_widen(prs, old_width: int) -> None:
    """기본 서식(4:3)의 자리 표시 상자를 16:9 폭에 맞게 가로로 늘린다(제목이 왼쪽에 치우치지 않게)."""
    ratio = prs.slide_width / old_width
    if abs(ratio - 1) < 1e-6:
        return
    for slide in prs.slides:
        for sh in slide.placeholders:
            x, y, w, h = sh.left, sh.top, sh.width, sh.height        # 상속값을 먼저 읽고 네 값을 함께 쓴다
            if None in (x, y, w, h):
                continue
            sh.left, sh.top, sh.width, sh.height = int(x * ratio), y, int(w * ratio), h
