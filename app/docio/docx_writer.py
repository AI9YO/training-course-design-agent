"""c10b 운영계획서 초안 DOCX. 공통 서술 블록 + 코드가 만든 편성표 + 심사채점표 대응표 + 제출 전 확인 목록.

기관 서식 원본(HWPX·DOCX)의 칸 구조를 그대로 채우는 c10a는 별도(서식 파일 필요). 이 문서는 서식에 옮겨 쓸 초안이다.
"""

from __future__ import annotations

import io
import re

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import Pt, RGBColor

from app.agents.writers import BLOCKS, PLACEHOLDER
from app.core.models import Version
from app.docio.export import SCHEDULE_HEAD, schedule_rows
from app.docio.style import (
    constant_columns,
    docx_caption,
    docx_center,
    docx_setup,
    docx_table,
    docx_widths,
    is_short_sentence,
)

WARN = RGBColor(0xA8, 0x64, 0x00)


def _runs(p, text: str) -> None:
    """**굵게**와 [확인 필요: …](노란 형광)를 살려 문단에 넣는다."""
    for part in re.split(r"(\*\*[^*]+\*\*|\[확인 필요:[^\]]+\])", text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            p.add_run(part[2:-2]).bold = True
        elif PLACEHOLDER.fullmatch(part):
            r = p.add_run(part)
            r.bold = True
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW   # 브랜드 규칙: 근거·확인 필요 = 실마리 노랑
        else:
            p.add_run(part)


def _markdown(doc: Document, md: str) -> None:
    """본문은 양쪽 정렬(Normal 스타일). 블록에 한 줄짜리 짧은 문장만 있으면 가운데."""
    lines = [x for x in md.splitlines() if x.strip()]
    if len(lines) == 1 and is_short_sentence(lines[0]) and not re.match(r"^\s*(#|[-*]|\d+[.)])\s*", lines[0]):
        _runs(docx_center(doc.add_paragraph()), lines[0].strip())
        return
    for line in md.splitlines():
        s = line.rstrip()
        if not s.strip():
            continue
        if s.startswith("#"):
            doc.add_heading(s.lstrip("#").strip(), level=3)
        elif re.match(r"^\s*[-*]\s+", s):
            _runs(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*]\s+", "", s))
        elif re.match(r"^\s*\d+[.)]\s+", s):
            _runs(doc.add_paragraph(style="List Number"), re.sub(r"^\s*\d+[.)]\s+", "", s))
        else:
            _runs(doc.add_paragraph(), s)


def _table(doc: Document, caption: str, head: list[str], rows: list[list]) -> None:
    head, rows, same = constant_columns(head, rows)          # 모든 행이 같은 값인 열은 제목으로 올린다
    docx_caption(doc, caption + (f" — {' · '.join(same)}" if same else ""))
    size = 8.5 if len(head) > 8 else 9.5
    docx_table(doc, head, rows, size=size, widths_mm=docx_widths(head, rows, size=size))


def to_docx(v: Version, title: str, draft: dict, approved_by: str | None) -> bytes:
    doc = Document()
    docx_setup(doc)
    doc.add_heading(f"{title} 운영계획서 (초안)", level=0)
    meta = docx_center(doc.add_paragraph())
    r = meta.add_run(f"편성표 v{v.no}" + (f" · 승인 {approved_by}" if approved_by else " · 미승인 버전") +
                     " · AI 초안 — 제출 전 사람이 검토·수정해야 함")
    r.font.size, r.font.color.rgb = Pt(9), RGBColor(0x6B, 0x74, 0x84)
    meta.paragraph_format.space_after = Pt(14)

    needed = draft.get("operator_needed", [])
    doc.add_heading(f"제출 전 확인 목록 ({len(needed)}건)", level=1)
    if needed:
        for n in needed:
            _runs(doc.add_paragraph(style="List Bullet"), f"☐ [확인 필요: {n}]")
    else:
        docx_center(doc.add_paragraph("확인이 필요한 빈칸이 없습니다."))

    for i, (key, label) in enumerate(BLOCKS.items(), 1):
        doc.add_heading(f"{i}. {label}", level=1)
        _markdown(doc, draft["blocks"].get(key, ""))
        if key == "structure":
            _table(doc, "<표> 교과 편성표 (프로그램 계산)", [h for h in SCHEDULE_HEAD if h not in ("학습목표", "선수 교과")],
                   [[c for j, c in enumerate(r) if SCHEDULE_HEAD[j] not in ("학습목표", "선수 교과")] for r in schedule_rows(v)])

    if draft.get("criteria_map"):
        doc.add_heading("심사채점표 대응", level=1)
        _table(doc, "<표> 심사채점표 항목별 대응", ["항목", "다룬 곳", "충실도", "메모"],
               [[x["item"], x["where"], x["coverage"], x["memo"]] for x in draft["criteria_map"]])

    if v.verdict:
        doc.add_heading("검증 요약 (내부 참고, 제출본에서 삭제)", level=1)
        docx_center(doc.add_paragraph(f"설계 판정: {'통과' if v.verdict.passed else '미통과'} · 학습자 평균 {v.verdict.avg:.2f} / 기준 {v.verdict.threshold}"))
        for w in v.verdict.warnings:
            doc.add_paragraph(w, style="List Bullet")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
