"""일차별 편성표(달력 배치) API — 공휴일 자료, 버전별 배치 설정 저장·계산.

배치 설정은 과정 data["timetables"]["<버전 번호>"]에 둔다. 교과 내용은 바꾸지 않고, 날짜에 놓는 방법만 기록한다.
- 설정이 없는 버전은 바로 앞 버전의 설정(개강일·하루 나눔·휴강일·선택 휴일·교과 외 일정)을 이어받는다.
  교과 고정은 버전마다 교과가 달라질 수 있어 이어받지 않는다.
- 승인할 때 배치 결과를 snapshot으로 얼려 둔다. 승인된 버전은 그 결과를 보여 주고 내보내며, 고칠 수 없다.
  승인 뒤 과정 조건이 바뀌어 지금 계산과 달라지면 알린다.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Header, HTTPException
from pydantic import ValidationError

from app import deps
from app.core.models import Conditions
from app.core.preflight import project_ratio_floor
from app.core.timetable import (
    EVENT_PRESETS,
    TimetableSettings,
    build,
    default_start,
    holiday_sources,
    holiday_years,
    holidays_between,
    optional_days_between,
)
from app.services.workflow import rules_of

router = APIRouter(prefix="/api")
PIN_RANGE_DAYS = 3 * 366          # 고정 칸·휴강일은 개강일 앞뒤 이 범위 안만 받는다
MAX_PINS, MAX_CLOSURES, MAX_OPTIONAL = 2000, 400, 50


@router.get("/calendar/holidays")
def holidays(year: int | None = None) -> dict:
    years = holiday_years()
    ys = [year] if year else years
    if year and year not in years:
        raise HTTPException(404, f"{year}년 공휴일 자료가 없어요. 있는 해: {', '.join(map(str, years))}")
    out = []
    for y in ys:
        a, b = date(y, 1, 1), date(y, 12, 31)
        out += holidays_between(a, b) + [{**h, "optional": True} for h in optional_days_between(a, b)]
    return {"years": years, "holidays": sorted(out, key=lambda h: h["date"]), "sources": holiday_sources()}


def _ctx(pid: str, no: int):
    p = deps.store.project(pid)
    if not p:
        raise HTTPException(404, f"없는 과정: {pid}")
    v = deps.store.version(pid, no)
    if v is None:
        raise HTTPException(404, f"없는 버전: v{no}")
    if not p["data"].get("conditions"):
        raise HTTPException(409, "과정 조건이 없어요. 3단계 조건을 먼저 저장해 주세요.")
    return p, v, Conditions.model_validate(p["data"]["conditions"])


def _parse(raw: dict) -> TimetableSettings:
    try:
        return TimetableSettings.model_validate(raw.get("settings") or {})
    except ValidationError:
        return TimetableSettings()


def _stored(p: dict, no: int) -> tuple[TimetableSettings, dict]:
    """(설정, meta). 이 버전 설정이 없으면 앞 버전에서 이어받는다(교과 고정 제외)."""
    tts = p["data"].get("timetables") or {}
    raw = tts.get(str(no))
    if raw and raw.get("settings") is not None:
        return _parse(raw), {k: raw.get(k) for k in ("updated_at", "updated_by")}
    prev = sorted((int(k) for k, x in tts.items() if k.isdigit() and int(k) < no and x.get("settings") is not None),
                  reverse=True)
    if prev:
        st = _parse(tts[str(prev[0])])
        st.pins = [x for x in st.pins if x.event]
        return st, {"inherited_from": prev[0]}
    return TimetableSettings(), {}


def _compute(p: dict, v, c: Conditions, st: TimetableSettings) -> list[dict]:
    floor = project_ratio_floor(c, rules_of(p))
    return [build(course, c, st, project_floor=floor, course_index=i) for i, course in enumerate(v.curriculum.courses)]


def _courses(p: dict, v, c: Conditions, st: TimetableSettings) -> list[dict]:
    """승인된 버전은 승인 때 얼린 결과. 지금 계산과 수료일·개강일이 다르면 알림을 붙인다."""
    live = _compute(p, v, c, st)
    snap = ((p["data"].get("timetables") or {}).get(str(v.no)) or {}).get("snapshot")
    if not v.approved:
        return live
    if not snap:
        for x in live:
            x["issues"].insert(0, {"level": "info", "code": "no_snapshot",
                                   "text": "이 버전은 일차별 편성표 기능 전에 승인돼 얼린 배치가 없어요. 지금 조건으로 계산한 결과예요."})
        return live
    out = json.loads(json.dumps(snap["courses"]))
    for frozen, now in zip(out, live, strict=False):
        key = ("start_date", "end_date", "limit_date")
        if [frozen[k] for k in key] + [frozen["totals"]["train_days"]] != [now[k] for k in key] + [now["totals"]["train_days"]]:
            frozen["issues"].insert(0, {"level": "warn", "code": "approved_drift",
                                        "text": f"승인({snap.get('at', '')[:16].replace('T', ' ')}) 뒤 과정 조건이나 공휴일 자료가 바뀌어, "
                                                f"지금 다시 놓으면 {now['start_date']} ~ {now['end_date']}(훈련 {now['totals']['train_days']}일, 기간 상한 {now['limit_date']})이 돼요. "
                                                "승인된 배치를 그대로 보여 줘요."})
    return out


def _view(p: dict, v, c: Conditions, st: TimetableSettings, meta: dict) -> dict:
    return {"settings": st.model_dump(), "meta": meta, "courses": _courses(p, v, c, st), "locked": bool(v.approved),
            "event_presets": list(EVENT_PRESETS), "holiday_years": holiday_years(), "sources": holiday_sources()}


def timetables_for(p: dict, v) -> list[dict]:
    """엑셀 내보내기용(승인된 버전은 얼린 배치). 과정 조건이 없으면 빈 목록."""
    if not p["data"].get("conditions"):
        return []
    c = Conditions.model_validate(p["data"]["conditions"])
    st, _ = _stored(p, v.no)
    return _courses(p, v, c, st)


def _write(pid: str, no: int, entry: dict, *, base: str | None = None) -> None:
    """이 버전 키만 트랜잭션 안에서 고친다(다른 버전 설정을 덮어쓰지 않게). base가 다르면 409."""
    with deps.store.tx() as conn:
        row = conn.execute("SELECT data FROM projects WHERE id=?", (pid,)).fetchone()
        data = json.loads(row["data"])
        tts = data.get("timetables") or {}
        cur = tts.get(str(no)) or {}
        if base is not None and (cur.get("updated_at") or "") != base:
            raise HTTPException(409, "다른 사람이 먼저 배치를 바꿨어요. 새로 불러온 뒤 다시 고쳐 주세요.")
        tts[str(no)] = {**cur, **entry}
        data["timetables"] = tts
        conn.execute("UPDATE projects SET data=?, updated_at=? WHERE id=?",
                     (json.dumps(data, ensure_ascii=False, default=str), datetime.now().isoformat(timespec="seconds"), pid))


def snapshot(pid: str, no: int) -> None:
    """승인 직후 호출: 그 순간의 배치 결과를 얼린다. 조건이 없으면 건너뛴다."""
    p = deps.store.project(pid)
    v = deps.store.version(pid, no)
    if not p or not v or not p["data"].get("conditions"):
        return
    c = Conditions.model_validate(p["data"]["conditions"])
    st, meta = _stored(p, no)
    entry = {"snapshot": {"at": datetime.now().isoformat(timespec="seconds"), "courses": _compute(p, v, c, st)}}
    if meta.get("inherited_from"):
        entry["settings"] = st.model_dump()       # 이어받은 설정도 이 버전 것으로 굳힌다
    _write(pid, no, entry)


@router.get("/projects/{pid}/versions/{no}/timetable")
def get_timetable(pid: str, no: int) -> dict:
    p, v, c = _ctx(pid, no)
    st, meta = _stored(p, no)
    return _view(p, v, c, st, meta)


def _validate(body: TimetableSettings, v, c: Conditions) -> None:
    if len(body.pins) > MAX_PINS or len(body.closures) > MAX_CLOSURES or len(body.observe_optional) > MAX_OPTIONAL:
        raise HTTPException(422, "고정 칸·휴강일·선택 휴일이 너무 많아요.")
    for d in body.observe_optional:
        try:
            date.fromisoformat(d)
        except ValueError as e:
            raise HTTPException(422, f"선택 휴일 날짜 형식이 틀려요: {d}") from e
    courses = v.curriculum.courses
    for x in body.pins:
        if not 0 <= x.course < len(courses):
            raise HTTPException(422, f"없는 과정 번호: {x.course}")
        if bool(x.subject_id) == bool(x.event):
            raise HTTPException(422, "고정 칸은 교과나 교과 외 일정 중 하나만 정해야 해요.")
        if x.subject_id and x.subject_id not in {s.id for s in courses[x.course].subjects}:
            raise HTTPException(422, f"이 과정에 없는 교과: {x.subject_id}")
    daily = min(float(co.daily_hours or c.daily_hours) for co in courses) if courses else c.daily_hours
    if body.am_hours is not None and body.am_hours >= daily:
        raise HTTPException(422, f"오전 시간은 1일 훈련시간({daily:g}시간)보다 짧아야 해요.")
    start = date.fromisoformat(body.start_date) if body.start_date else date.today()
    lo, hi = (start - timedelta(days=7)).isoformat(), (start + timedelta(days=PIN_RANGE_DAYS)).isoformat()
    far = [x.date for x in [*body.pins, *body.closures] if not lo <= x.date <= hi]
    if far:
        raise HTTPException(422, f"개강일에서 너무 먼 날짜예요(개강 1주 전 ~ 3년 뒤까지): {', '.join(sorted(far)[:3])}")


@router.put("/projects/{pid}/versions/{no}/timetable")
def put_timetable(pid: str, no: int, body: TimetableSettings, base: str | None = None,
                  x_operator: Annotated[str | None, Header()] = None) -> dict:
    """base: 화면이 불러온 meta.updated_at(처음 저장이면 빈 문자열). 다르면 409로 덮어쓰기를 막는다."""
    _, v, c = _ctx(pid, no)
    if v.approved:
        raise HTTPException(409, "승인된 버전의 일차별 편성표는 고칠 수 없어요. 승인을 취소한 뒤 고쳐 주세요.")
    if not body.start_date:                       # 임시 개강일은 처음 저장할 때 굳혀서 날마다 움직이지 않게 한다
        body.start_date, body.start_provisional = default_start(c)[0], not c.start_date
        if c.start_date:
            body.start_date = c.start_date
    _validate(body, v, c)
    seen: dict[tuple, object] = {}
    for x in body.pins:                           # 같은 칸을 두 번 고정하면 마지막 것만 남긴다
        seen[(x.course, x.date, x.slot)] = x
    body.pins = list(seen.values())
    body.closures = list({x.date: x for x in body.closures}.values())
    body.observe_optional = sorted(set(body.observe_optional))
    meta = {"updated_at": datetime.now().isoformat(timespec="microseconds"),
            "updated_by": unquote(x_operator or "").strip()[:40] or "운영자"}
    _write(pid, no, {"settings": body.model_dump(), **meta}, base=base)
    return _view(deps.store.project(pid), v, c, body, meta)
