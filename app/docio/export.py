"""c10c 편성표·검사 결과 내보내기 (CSV · XLSX). 이식: 이익준 to_excel 구성."""

from __future__ import annotations

import csv
import io
from functools import partial

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.core.models import CRITERIA, LABELS, Version
from app.docio.style import FONT, xlsx_print, xlsx_sheet

SCHEDULE_HEAD = ["과정", "교과", "구분", "시작 주차", "끝 주차", "이론", "실습", "프로젝트", "합계", "집체", "실시간 원격",
                 "비실시간 원격", "교사 구분", "학습목표", "평가 방법", "선수 교과"]
TRACK = {"common": "공통", "track": "직무", "capstone": "프로젝트"}


def _assessment(s) -> str:
    """평가 방법 칸: 제출물·프로젝트 공통 산출물이 있으면 함께 적는다."""
    extra = s.deliverable or (" / ".join(s.project_plan.deliverables) if s.project_plan else "")
    return f"{s.assessment} (제출물: {extra})" if extra else s.assessment


def schedule_rows(v: Version) -> list[list]:
    rows = []
    for c in v.curriculum.courses:
        for s in c.subjects:
            h = s.hours
            rows.append([c.name, s.name, TRACK.get(s.track, s.track), s.week_start, s.week_end, h.theory, h.practice,
                         h.project, h.total, h.onsite, h.remote_live, h.remote_async, s.instructor_type,
                         " / ".join(s.objectives), _assessment(s), ", ".join(s.prerequisites)])
    return rows


def to_csv(v: Version) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(SCHEDULE_HEAD)
    w.writerows(schedule_rows(v))
    return ("﻿" + buf.getvalue()).encode("utf-8")   # 엑셀이 한글을 바로 읽도록 BOM


def _sheet(wb: Workbook, title: str, head: list[str], rows: list[list], first: bool = False, doc_title: str = ""):
    """표 시트 하나. 모양은 문서 서식 규칙(style.xlsx_sheet)이 정한다."""
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(head)
    for r in rows:
        ws.append(r)
    xlsx_sheet(ws, title=f"{doc_title} · {title}" if doc_title else title)
    return ws


WD = "월화수목금토일"
DAY_HEAD = ["일차", "날짜", "요일", "주차", "구분", "교과·일정", "교과 시간", "비고"]
_STATUS = {"holiday": "공휴일", "optional": "선택 휴일", "closure": "기관 휴강"}


def day_parts(d: dict) -> list[dict]:
    """그날의 칸들을 하루 단위로 합친다(같은 교과·같은 일정은 시간을 더한다). 표는 오전·오후로 나누지 않는다."""
    out: list[dict] = []
    for s in d["slots"]:
        items = ([{"key": f"ev:{s['event']}", "name": s["event"], "hours": s["hours"], "event": True}] if s.get("event")
                 else [{"key": g["subject_id"], "name": g["name"], "hours": g["hours"], "event": False} for g in s["segments"]])
        for x in items:
            hit = next((y for y in out if y["key"] == x["key"]), None)
            if hit:
                hit["hours"] += x["hours"]
            else:
                out.append(dict(x))
    return out


def day_text(d: dict) -> str:
    parts = day_parts(d)
    if len(parts) == 1:
        p = parts[0]
        return f"[{p['name']}]" if p["event"] else p["name"]
    return " / ".join(f"{'[' + p['name'] + ']' if p['event'] else p['name']}({p['hours']:g}h)" for p in parts)


def day_rows(tt: dict) -> list[list]:
    rows = []
    for d in tt["days"]:
        if d["status"] in ("before", "after"):
            continue
        wd = WD[d["weekday"]]
        if d["status"] != "train":
            rows.append(["", d["date"], wd, d["week"], _STATUS.get(d["status"], d["status"]), "", 0, d["label"]])
            continue
        hours = sum(g["hours"] for s in d["slots"] for g in s["segments"])
        note = "고정" if any(s["pinned"] for s in d["slots"]) else ""
        rows.append([d["day_no"], d["date"], wd, d["week"], "훈련", day_text(d), hours, note])
    return rows


def weekly_sheet(wb: Workbook, tt: dict, title: str) -> None:
    """참고 편성표 모양: 행 = 주차, 열 = 월~금, 칸 = 그날 교과(하루 단위)."""
    ws = wb.create_sheet(title)
    ws.append([f"{tt['course']} 일차별 편성표 ({tt['start_date']} ~ {tt['end_date'] or ''}, 훈련 {tt['totals']['train_days']}일)"])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=7)
    ws["A1"].font = Font(name=FONT, bold=True, size=13)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28
    ws.append(["일정", "월", "화", "수", "목", "금", "주 합계(시간)"])
    head = PatternFill("solid", fgColor="1D3B8F")
    for c in ws[2]:
        c.font, c.fill, c.alignment = Font(name=FONT, bold=True, color="FFFFFF"), head, Alignment(horizontal="center", vertical="center")
    hol_fill, ev_fill, side = PatternFill("solid", fgColor="F4F5F8"), PatternFill("solid", fgColor="F0EEFC"), Side(style="thin", color="D5D9E0")
    weeks = {w["no"]: w for w in tt["weeks"]}
    by_week: dict[int, list[dict]] = {}
    for d in tt["days"]:
        by_week.setdefault(d["week"], []).append(d)
    r = 3
    for no, days in by_week.items():
        if no not in weeks:
            continue
        shown = [d for d in days if d["status"] not in ("before", "after")]
        rng = f"{int(shown[0]['date'][5:7])}.{int(shown[0]['date'][8:])}~{int(shown[-1]['date'][5:7])}.{int(shown[-1]['date'][8:])}" if shown else ""
        ws.cell(r, 1, f"{no}주차\n({rng})")
        ws.cell(r, 7, weeks[no]["hours"])
        for d in days:
            col = 2 + d["weekday"]
            if d["status"] in ("before", "after"):
                continue
            if d["status"] != "train":
                ws.cell(r, col, d["label"]).font = Font(color="C8372D", bold=True)
                ws.cell(r, col).fill = hol_fill
                continue
            cell = ws.cell(r, col, day_text(d))
            if all(p["event"] for p in day_parts(d)) and day_parts(d):
                cell.fill = ev_fill
        r += 1
    body = Font(name=FONT, size=10)
    for row in ws.iter_rows(min_row=2, max_row=r - 1, max_col=7):
        for c in row:
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = Border(left=side, right=side, top=side, bottom=side)
            if c.row > 2 and not (c.font and c.font.color and c.font.color.rgb and str(c.font.color.rgb).endswith("C8372D")):
                c.font = body
    for rr in range(3, r):
        ws.row_dimensions[rr].height = 44
    ws.column_dimensions["A"].width, ws.column_dimensions["G"].width = 14, 12
    for col in "BCDEF":
        ws.column_dimensions[col].width = 26
    ws.freeze_panes = "B3"
    xlsx_print(ws, header_row=2, title=title, landscape=True)


def to_xlsx(v: Version, project_title: str, timetables: list[dict] | None = None) -> bytes:
    """timetables: app.core.timetable.build 결과(과정별). 있으면 '일차별 편성표'·'훈련일 목록' 시트를 붙인다."""
    wb = Workbook()
    sheet = partial(_sheet, doc_title=f"{project_title} v{v.no}")   # 인쇄 머리글에 과정 이름
    sheet(wb, "편성표", SCHEDULE_HEAD, schedule_rows(v), first=True)
    for i, tt in enumerate(timetables or []):
        suffix = f" {i + 1}" if len(timetables) > 1 else ""
        weekly_sheet(wb, tt, f"일차별 편성표{suffix}")
        sheet(wb, f"훈련일 목록{suffix}", DAY_HEAD, day_rows(tt))
    checks = []
    if v.checks:
        for c in v.checks.courses:
            checks += [[c.course, r.rule_id, r.item, LABELS.get(r.grade, r.grade), r.criterion, str(r.actual),
                        LABELS.get(r.status, r.status), LABELS.get(r.origin, r.origin)] for r in c.results]
            checks += [[c.course, "-", f"숫자 불일치: {i}", "필수", "", "", "위반", "편성표"] for i in c.integrity_issues]
    checks += [[r.course, r.rule_id, r.item, "필수", r.criterion, str(r.actual), LABELS.get(r.status, r.status), "편성 검사"]
               for r in v.schedule_checks]
    sheet(wb, "규정 검사", ["과정", "ID", "규정", "등급", "기준", "실제", "결과", "출처"], checks)
    sheet(wb, "페르소나 평가", ["페르소나", "평균", *CRITERIA.values(), "수료", "막히는 지점", "반복 횟수"],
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
    sheet(wb, "판정", ["항목", "결과", "내용"], [[f"{project_title} v{v.no}", "", v.change_summary], *verdict])
    sheet(wb, "지적", ["ID", "출처", "성격", "심각도", "문제", "제안", "일관성"],
           [[f.id, f.source, "객관(자동 재시도)" if f.nature == "objective" else "애매(운영자 검증)",
             LABELS.get(f.severity, f.severity), f.problem, f.suggestion, f.consistency or ""] for f in v.findings])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
