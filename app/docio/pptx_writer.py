"""c10b 발표 자료(PPTX) 초안 — 운영계획서 초안 블록과 편성표로 코드가 만든다(추가 AI 호출 없음).

이식: joupark deck(심사 발표 흐름) — 개요 → 목표 → 편성 흐름 → 프로젝트 → 운영·평가 → 취업 → 차별성 → 확인 필요.
"""

from __future__ import annotations

import io
import re

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Pt

from app.agents.writers import BLOCKS, PLACEHOLDER
from app.core.models import Version
from app.docio.style import pptx_font, pptx_table, pptx_widen

ACCENT = RGBColor(0x2B, 0x55, 0xC8)
WARN = RGBColor(0xA8, 0x64, 0x00)
TRACK = {"common": "기초·공통", "track": "직무", "capstone": "프로젝트"}
FLOW = ["overview", "goals", "structure", "projects", "learning_mgmt", "employment", "differentiation"]


def _bullets(md: str, limit: int = 7) -> list[str]:
    out = []
    for line in md.splitlines():
        s = re.sub(r"^\s*(#+|[-*]|\d+[.)])\s*", "", line).strip()
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        if s:
            out.append(s if len(s) <= 90 else s[:88] + "…")
    return out[:limit]


def _title(slide, text: str) -> None:
    slide.shapes.title.text = text
    for p in slide.shapes.title.text_frame.paragraphs:
        for r in p.runs:
            r.font.bold, r.font.size, r.font.color.rgb = True, Pt(28), ACCENT
    pptx_font(slide.shapes.title.text_frame)


def _body(slide, lines: list[str]) -> None:
    tf = slide.placeholders[1].text_frame
    tf.clear()
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(18 if len(lines) <= 5 else 15)
        p.space_after = Pt(6)
        if PLACEHOLDER.search(line):
            p.font.color.rgb = WARN
    pptx_font(tf)


def to_pptx(v: Version, title: str, draft: dict) -> bytes:
    prs = Presentation()
    old_width = prs.slide_width
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)   # 16:9
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = title
    s.placeholders[1].text = f"훈련과정 운영계획 발표 (초안)\n편성표 v{v.no}"   # 짧은 두 줄(가운데)
    pptx_font(s.shapes.title.text_frame)
    pptx_font(s.placeholders[1].text_frame)

    for key in FLOW:
        s = prs.slides.add_slide(prs.slide_layouts[1])
        _title(s, BLOCKS[key])
        _body(s, _bullets(draft["blocks"].get(key, "")) or ["[확인 필요: 내용 없음]"])
        if key == "structure":
            s = prs.slides.add_slide(prs.slide_layouts[5])
            _title(s, "주차별 편성 흐름")
            subs = [x for c in v.curriculum.courses for x in c.subjects]
            rows = min(len(subs), 14) + 1
            tbl = s.shapes.add_table(rows, 4, Emu(457200), Emu(1300000), Emu(11277600), Emu(380000 * rows)).table
            for j, h in enumerate(["주차", "교과", "구분", "시간(이론/실습/프로젝트)"]):
                tbl.cell(0, j).text = h
            for i, x in enumerate(subs[:14], 1):
                h = x.hours
                vals = [f"{x.week_start}–{x.week_end}", x.name, TRACK.get(x.track, x.track),
                        f"{h.total:g} ({h.theory:g}/{h.practice:g}/{h.project:g})"]
                for j, val in enumerate(vals):
                    tbl.cell(i, j).text = val
            pptx_table(tbl, size=11)

    needed = draft.get("operator_needed", [])
    s = prs.slides.add_slide(prs.slide_layouts[1])
    _title(s, f"발표 전 확인 필요 ({len(needed)}건) — 발표본에서 삭제")
    _body(s, [f"☐ {n}" for n in needed[:12]] or ["확인이 필요한 빈칸이 없습니다."])
    pptx_widen(prs, old_width)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
