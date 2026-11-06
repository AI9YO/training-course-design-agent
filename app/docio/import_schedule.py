"""[C] 기존 편성표 가져오기. 이 앱이 내보낸 엑셀(편성표 시트)·CSV 형식을 그대로 읽는다.

필수 열: 교과 · 시작 주차 · 끝 주차 · 이론 · 실습 · 프로젝트. 나머지 열은 있으면 쓴다.
과정 날짜·주당 일수 등은 ③ 조건에서 가져온다(규정 검사용).
"""

from __future__ import annotations

import csv
import io
from pathlib import PurePath

from app.core.models import Conditions, Course, Curriculum, HourSplit, Subject
from app.core.preflight import end_date
from app.docio.extract import MAX_UPLOAD_BYTES

REQUIRED = ("교과", "시작 주차", "끝 주차", "이론", "실습", "프로젝트")
TRACK = {"공통": "common", "직무": "track", "프로젝트": "capstone", "트랙": "track", "통합프로젝트": "capstone"}


class ScheduleImportError(ValueError):
    pass


def _rows(filename: str, data: bytes) -> list[dict]:
    ext = PurePath(filename).suffix.lower()
    if ext == ".csv":
        text = data.decode("utf-8-sig", errors="replace")
        return list(csv.DictReader(io.StringIO(text)))
    if ext == ".xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb["편성표"] if "편성표" in wb.sheetnames else wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it, [])]
        return [dict(zip(head, r, strict=False)) for r in it if any(v not in (None, "") for v in r)]
    raise ScheduleImportError("편성표는 .xlsx 또는 .csv로 올려 주세요 (이 앱이 내보낸 형식).")


def _num(v, field: str, row: int) -> float:
    if v in (None, ""):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError) as e:
        raise ScheduleImportError(f"{row}행 '{field}' 값이 숫자가 아니에요: {v}") from e


def parse_schedule(filename: str, data: bytes, conditions: dict) -> Curriculum:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ScheduleImportError("파일이 너무 커요 (20MB 이하).")
    rows = _rows(filename, data)
    if not rows:
        raise ScheduleImportError("편성표에 행이 없어요.")
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        raise ScheduleImportError(f"필수 열이 없어요: {', '.join(missing)} (이 앱에서 내보낸 엑셀·CSV 형식을 쓰세요)")
    c = Conditions.model_validate(conditions) if conditions else None
    subjects = []
    for i, r in enumerate(rows, 2):
        name = str(r.get("교과") or "").strip()
        if not name:
            continue
        t, pr, pj = _num(r.get("이론"), "이론", i), _num(r.get("실습"), "실습", i), _num(r.get("프로젝트"), "프로젝트", i)
        live, asy = _num(r.get("실시간 원격"), "실시간 원격", i), _num(r.get("비실시간 원격"), "비실시간 원격", i)
        onsite = _num(r.get("집체"), "집체", i) if r.get("집체") not in (None, "") else max(t + pr + pj - live - asy, 0)
        subjects.append(Subject(
            id=f"s{len(subjects) + 1}", name=name, track=TRACK.get(str(r.get("구분") or "").strip(), "common"),
            week_start=int(_num(r.get("시작 주차"), "시작 주차", i)), week_end=int(_num(r.get("끝 주차"), "끝 주차", i)),
            hours=HourSplit(theory=t, practice=pr, project=pj, onsite=onsite, remote_live=live, remote_async=asy),
            instructor_type=str(r.get("교사 구분") or "").strip(),
            objectives=[x.strip() for x in str(r.get("학습목표") or "").split(" / ") if x.strip()],
            assessment=str(r.get("평가 방법") or "").strip(),
            prerequisites=[x.strip() for x in str(r.get("선수 교과") or "").split(",") if x.strip()],
        ))
    if not subjects:
        raise ScheduleImportError("교과 이름이 있는 행이 없어요.")
    course_name = str(rows[0].get("과정") or "").strip() or (c.course_name if c else "") or "가져온 과정"
    course = Course(name=course_name, subjects=subjects)
    if c:
        course.job_code, course.start_date, course.end_date = c.job_code, c.start_date, end_date(c)
        course.days_per_week, course.daily_hours, course.class_size = c.days_per_week, c.daily_hours, c.class_size
    return Curriculum(title=course_name, courses=[course])
