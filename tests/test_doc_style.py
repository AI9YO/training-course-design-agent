"""문서 서식 규칙(app/docio/style.py): 정렬·글꼴·용지·여백·표 모양이 실제 파일에 들어가는지."""

import io

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Mm
from openpyxl import Workbook, load_workbook
from pptx import Presentation

from app.docio.style import (
    FONT,
    column_align,
    constant_columns,
    docx_setup,
    docx_table,
    docx_widths,
    xlsx_sheet,
)


def test_column_align_rules():
    assert column_align([1, 2, 12]) == "center"                    # 작은 정수(주차·시간)
    assert column_align([12000, 300]) == "right"                   # 큰 수(금액)
    assert column_align(["공통", "직무", None]) == "center"          # 짧은 값
    assert column_align(["팀 결과물 시연 평가(기업 인증 교사 루브릭) + 동료 평가"]) == "left"


def test_constant_columns_move_to_caption():
    head, rows, same = constant_columns(["과정", "교과", "원격"], [["A", "x", 0.0], ["A", "y", 0.0]])
    assert head == ["교과"] and rows == [["x"], ["y"]] and same == ["과정: A", "원격: 0"]


def test_xlsx_sheet_print_and_fonts():
    wb = Workbook()
    ws = wb.active
    ws.append(["교과", "시간", "평가 방법"])
    ws.append(["C# 기초", 120, "주간 코딩 과제(개인) + 중간 코딩 테스트 그리고 아주 긴 설명이 이어지는 경우"])
    xlsx_sheet(ws, title="과정 v1")
    wb2 = load_workbook(io.BytesIO(_save(wb)))
    w = wb2.active
    assert w["A1"].font.name == FONT and w["A1"].font.b and w["A1"].alignment.horizontal == "center"
    assert w["B2"].alignment.horizontal == "center" and w["C2"].alignment.horizontal == "left"
    assert int(w.page_setup.paperSize) == 9 and int(w.page_setup.fitToWidth) == 1 and int(w.page_setup.fitToHeight) == 0
    assert w.sheet_properties.pageSetUpPr.fitToPage and w.print_title_rows == "$1:$1" and w.freeze_panes == "A2"
    assert abs(w.page_margins.left - 10 / 25.4) < 1e-6 and "&P" in w.oddFooter.center.text


def test_docx_setup_and_table():
    doc = Document()
    docx_setup(doc)
    head, rows = ["교과", "주차", "평가 방법"], [["C# 기초", 3, "주간 코딩 과제(개인) + 중간 코딩 테스트"]]
    docx_table(doc, head, rows, widths_mm=docx_widths(head, rows))
    d = Document(io.BytesIO(_save(doc)))
    s = d.sections[0]
    near = lambda a, b: abs(a - b) < Mm(0.1)
    assert near(s.page_width, Mm(210)) and near(s.page_height, Mm(297)) and near(s.top_margin, Mm(20)) and near(s.bottom_margin, Mm(15))
    rf = d.styles["Heading 1"].element.rPr.find(qn("w:rFonts"))
    assert rf.get(qn("w:eastAsia")) == FONT and rf.get(qn("w:asciiTheme")) is None
    t = d.tables[0]
    assert t.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None              # 머리행 반복
    assert t.rows[1]._tr.trPr.find(qn("w:cantSplit")) is not None              # 행 쪼개짐 막기
    assert t.rows[1].cells[1].paragraphs[0].alignment == 1                     # 주차 열 가운데
    assert t.rows[1].cells[2].paragraphs[0].alignment == 0                     # 긴 글 왼쪽


def test_generated_documents_follow_rules(client):
    from tests.conftest import SAMPLES
    from tests.test_flow import H, wait
    pid = client.post("/api/projects", json={"mode": "demo", "title": "서식 과정"}).json()["id"]
    client.post(f"/api/projects/{pid}/docs/text", json={"text": (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")})
    wait(client, client.post(f"/api/projects/{pid}/rules/extract").json())
    proj = client.get(f"/api/projects/{pid}").json()
    for rid in proj["blockers"]:
        rule = next(r for r in proj["rules"] if r["id"] == rid)
        client.post(f"/api/projects/{pid}/rules/{rid}/decision",
                    json={"decision": "apply" if rule["merge_flag"] == "conflict" else "exclude"}, headers=H)
    client.post(f"/api/projects/{pid}/rules/confirm", headers=H)
    d = client.get(f"/api/projects/{pid}/conditions/defaults").json()
    client.put(f"/api/projects/{pid}/conditions", json={"conditions": d["conditions"], "roster": d["roster"], "runs": 1})
    wait(client, client.post(f"/api/projects/{pid}/generate").json())
    wait(client, client.post(f"/api/projects/{pid}/versions/1/documents").json())

    doc = Document(io.BytesIO(client.get(f"/api/projects/{pid}/versions/1/documents.docx").content))
    assert abs(doc.sections[0].page_width - Mm(210)) < Mm(0.1)
    assert "과정" not in [c.text for c in doc.tables[0].rows[0].cells]       # 같은 값 열은 제목으로
    assert any("과정: " in p.text for p in doc.paragraphs)

    prs = Presentation(io.BytesIO(client.get(f"/api/projects/{pid}/versions/1/documents.pptx").content))
    title = prs.slides[0].shapes.title
    assert abs((title.left * 2 + title.width) - prs.slide_width) < prs.slide_width * 0.02   # 가로 가운데
    ea = title.text_frame.paragraphs[0].runs[0]._r.rPr.find(qn("a:ea"))
    assert ea is not None and ea.get("typeface") == FONT

    wb = load_workbook(io.BytesIO(client.get(f"/api/projects/{pid}/versions/1/export.xlsx").content))
    for ws in wb.worksheets:
        assert int(ws.page_setup.paperSize) == 9 and ws.print_title_rows, ws.title


def _save(x) -> bytes:
    buf = io.BytesIO()
    x.save(buf)
    return buf.getvalue()
