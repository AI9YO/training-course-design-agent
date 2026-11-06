"""c10c 편성표·검사 결과 내보내기 (CSV · XLSX). 이식: 이익준 to_excel 구성."""

from __future__ import annotations

import csv
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.core.models import CRITERIA, LABELS, Version

SCHEDULE_HEAD = ["과정", "교과", "구분", "시작 주차", "끝 주차", "이론", "실습", "프로젝트", "합계", "집체", "실시간 원격",
                 "비실시간 원격", "교사 구분", "학습목표", "평가 방법", "선수 교과"]
TRACK = {"common": "공통", "track": "직무", "capstone": "프로젝트"}


def schedule_rows(v: Version) -> list[list]:
    rows = []
    for c in v.curriculum.courses:
        for s in c.subjects:
            h = s.hours
            rows.append([c.name, s.name, TRACK.get(s.track, s.track), s.week_start, s.week_end, h.theory, h.practice,
                         h.project, h.total, h.onsite, h.remote_live, h.remote_async, s.instructor_type,
                         " / ".join(s.objectives), s.assessment, ", ".join(s.prerequisites)])
    return rows


def to_csv(v: Version) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(SCHEDULE_HEAD)
    w.writerows(schedule_rows(v))
    return ("﻿" + buf.getvalue()).encode("utf-8")   # 엑셀이 한글을 바로 읽도록 BOM


def _sheet(wb: Workbook, title: str, head: list[str], rows: list[list], first: bool = False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(head)
    for r in rows:
        ws.append(r)
    fill = PatternFill("solid", fgColor="E9EEFB")
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), fill
    for i, col in enumerate(ws.columns, 1):
        width = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[get_column_letter(i)].width = min(max(8, width * 1.6), 60)
        for c in col:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    return ws


def to_xlsx(v: Version, project_title: str) -> bytes:
    wb = Workbook()
    _sheet(wb, "편성표", SCHEDULE_HEAD, schedule_rows(v), first=True)
    checks = []
    if v.checks:
        for c in v.checks.courses:
            checks += [[c.course, r.rule_id, r.item, LABELS.get(r.grade, r.grade), r.criterion, str(r.actual),
                        LABELS.get(r.status, r.status), LABELS.get(r.origin, r.origin)] for r in c.results]
            checks += [[c.course, "-", f"숫자 불일치: {i}", "필수", "", "", "위반", "편성표"] for i in c.integrity_issues]
    checks += [[r.course, r.rule_id, r.item, "필수", r.criterion, str(r.actual), LABELS.get(r.status, r.status), "편성 검사"]
               for r in v.schedule_checks]
    _sheet(wb, "규정 검사", ["과정", "ID", "규정", "등급", "기준", "실제", "결과", "출처"], checks)
    _sheet(wb, "페르소나 평가", ["페르소나", "평균", *CRITERIA.values(), "수료", "막히는 지점", "반복 횟수"],
           [[p.name, p.avg, *[p.scores[k] for k in CRITERIA], LABELS.get(p.completion, p.completion),
             " / ".join(p.blockers), p.runs] for p in v.persona_results])
    verdict = []
    if v.verdict:
        verdict = [["종합", "통과" if v.verdict.passed else "불통과", ""],
                   ["규정 축", "통과" if v.verdict.rules.passed else "불통과", " / ".join(v.verdict.rules.reasons)],
                   ["학습자 축", "통과" if v.verdict.learners.passed else "불통과", " / ".join(v.verdict.learners.reasons)]]
        verdict += [["경고", "", w] for w in v.verdict.warnings]
        if v.verdict.review_score:
            verdict.append(["심사 예상 점수", "참고용", v.verdict.review_score])
    _sheet(wb, "판정", ["항목", "결과", "내용"], [[f"{project_title} v{v.no}", "", v.change_summary], *verdict])
    _sheet(wb, "지적", ["ID", "출처", "성격", "심각도", "문제", "제안", "일관성"],
           [[f.id, f.source, "객관(자동 재시도)" if f.nature == "objective" else "애매(운영자 검증)",
             LABELS.get(f.severity, f.severity), f.problem, f.suggestion, f.consistency or ""] for f in v.findings])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
