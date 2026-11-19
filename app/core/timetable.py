"""일차별 편성표(달력 배치) — LLM 없음.

교과(주차 범위·시간)를 실제 달력의 훈련일(월~금, 공휴일·기관 휴강일 제외)에 오전·오후 칸으로 놓는다.

배치 규칙
- 칸은 하루 두 개(오전·오후). 칸 시간 = 오전 시간 / (1일 시간 - 오전 시간).
- 운영자가 고정한 칸(교과 지정·교과 외 일정)을 먼저 채우고, 나머지 칸은 앞에서부터 차례로 채운다.
- 칸마다 '지금 시작할 수 있는 교과'(계획 시작 시점에 도달) 중 계획 끝 주차가 가장 이른 것을 먼저 고른다.
  같은 기간에 걸친 교과가 둘 이상이면 오전은 이론 비중이 큰 교과, 오후는 실습·프로젝트 비중이 큰 교과를 넣어
  참고 편성표처럼 오전·오후가 엮이게 한다.
- 교과 시간이 칸 시간으로 나누어떨어지지 않으면 한 칸을 두 교과가 나눠 쓴다.
- 이론·실습·프로젝트 시간은 교과의 시간 비율대로 나눠 센다(칸마다 실제 수업 방식은 운영자가 정한다).
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app import config
from app.core.models import Conditions, Course, Subject

HOLIDAYS_FILE = config.DATA / "calendar" / "kr_holidays.json"
WEEKDAYS = "월화수목금토일"
SLOTS = ("am", "pm")
SLOT_LABEL = {"am": "오전", "pm": "오후"}
EVENT_PRESETS = ("입교식", "수료식", "오리엔테이션", "기업탐방", "특강", "평가", "문화행사", "경진대회", "취업 상담")
MAX_DAYS = 600          # 무한 반복 방지(약 2년 4개월치 훈련일)


# ── 공휴일 자료 ──────────────────────────────────────────────

@lru_cache(maxsize=1)
def _holiday_data() -> dict:
    if not HOLIDAYS_FILE.exists():
        return {"years": [], "holidays": [], "optional": [], "sources": []}
    return json.loads(HOLIDAYS_FILE.read_text(encoding="utf-8"))


def holiday_years() -> list[int]:
    return list(_holiday_data().get("years", []))


def holidays_between(start: date, end: date) -> list[dict]:
    """[{date, name, kind}] 쉬는 공휴일(대체·임시·선거일 포함)."""
    s, e = start.isoformat(), end.isoformat()
    return [h for h in _holiday_data().get("holidays", []) if s <= h["date"] <= e]


def optional_days_between(start: date, end: date) -> list[dict]:
    """관공서 공휴일은 아니지만 기관에 따라 쉬는 날(예: 노동절). 운영자가 고르면 쉰다."""
    s, e = start.isoformat(), end.isoformat()
    return [h for h in _holiday_data().get("optional", []) if s <= h["date"] <= e]


def holiday_sources() -> list[dict]:
    return list(_holiday_data().get("sources", []))


# ── 설정 ────────────────────────────────────────────────────

class Closure(BaseModel):
    date: str
    label: str = Field(default="기관 휴강", max_length=40)

    @field_validator("date")
    @classmethod
    def _iso(cls, v: str) -> str:
        date.fromisoformat(v)
        return v


class SlotPin(BaseModel):
    """운영자가 고정한 칸. subject_id(교과 지정) 또는 event(교과 외 일정) 중 하나."""

    date: str
    slot: Literal["am", "pm", "day"]
    course: int = 0
    subject_id: str | None = None
    event: str | None = Field(default=None, max_length=40)

    @field_validator("date")
    @classmethod
    def _iso(cls, v: str) -> str:
        date.fromisoformat(v)
        return v


class TimetableSettings(BaseModel):
    start_date: str | None = None
    start_provisional: bool = False      # 개강일을 운영자가 정하지 않고 임시값을 저장해 둔 것(날마다 움직이지 않게)
    am_hours: float | None = Field(default=None, gt=0, le=8)    # 비우면 1일 시간의 절반
    closures: list[Closure] = Field(default_factory=list)
    observe_optional: list[str] = Field(default_factory=list)   # 쉬기로 한 선택 휴일 날짜
    pins: list[SlotPin] = Field(default_factory=list)

    @field_validator("start_date")
    @classmethod
    def _iso(cls, v: str | None) -> str | None:
        if v:
            date.fromisoformat(v)
        return v or None


# ── 결과 ────────────────────────────────────────────────────

class Segment(BaseModel):
    subject_id: str
    name: str
    hours: float


class Slot(BaseModel):
    slot: Literal["am", "pm"]
    hours: float
    segments: list[Segment] = Field(default_factory=list)
    event: str | None = None
    pinned: bool = False


class Day(BaseModel):
    date: str
    weekday: int                 # 0 = 월
    week: int                    # 개강 주(월요일 기준) = 1
    status: Literal["train", "holiday", "optional", "closure", "before", "after"]
    day_no: int | None = None    # 훈련 일차
    label: str = ""              # 공휴일·휴강 이름
    slots: list[Slot] = Field(default_factory=list)


def _r(x: float) -> float:
    return round(x + 1e-9, 2)


def _split(s: Subject) -> tuple[float, float, float]:
    t = s.hours.total
    if t <= 0:
        return (0.0, 0.0, 0.0)
    return (s.hours.theory / t, s.hours.practice / t, s.hours.project / t)


def default_start(c: Conditions | None, today: date | None = None) -> tuple[str, bool]:
    """(개강일, 임시 여부). 조건에 개강일이 없으면 다음 월요일을 임시로 쓴다."""
    if c and c.start_date:
        return c.start_date, False
    t = today or date.today()
    return (t + timedelta(days=(7 - t.weekday()) % 7 or 7)).isoformat(), True


def build(course: Course, c: Conditions, st: TimetableSettings, *, project_floor: float = 0.0,
          course_index: int = 0, today: date | None = None) -> dict:
    start_s, provisional = (st.start_date, st.start_provisional) if st.start_date else default_start(c, today)
    start = date.fromisoformat(start_s)
    # 주차는 첫 훈련 주(주말 개강이면 다음 주) 월요일부터 센다
    first_day = start + timedelta(days=(7 - start.weekday()) % 7) if start.weekday() >= 5 else start
    base_monday = first_day - timedelta(days=first_day.weekday())
    daily = float(course.daily_hours or c.daily_hours)
    am_h = min(st.am_hours or daily / 2, daily)
    slot_h = {"am": _r(am_h), "pm": _r(daily - am_h)}
    weekly = daily * (course.days_per_week or c.days_per_week)
    subjects, seen_ids, dup_ids = [], set(), 0
    for i, s0 in enumerate(x for x in course.subjects if x.hours.total > 0):
        if not s0.id or s0.id in seen_ids:                # 비었거나 겹친 id는 시간이 합쳐지지 않게 따로 붙인다
            s0 = s0.model_copy(update={"id": f"{s0.id or 'subject'}#{i + 1}"})
            dup_ids += 1
        seen_ids.add(s0.id)
        subjects.append(s0)
    by_id = {s.id: s for s in subjects}
    remain = {s.id: float(s.hours.total) for s in subjects}
    order = {s.id: i for i, s in enumerate(sorted(subjects, key=lambda s: (s.week_start or 1, s.week_end or 1)))}
    # 계획상 시작·끝을 누적 시간으로 바꿔 둔다(주차 × 주당 시간)
    plan_start = {s.id: ((s.week_start or 1) - 1) * weekly for s in subjects}
    plan_end = {s.id: (s.week_end or s.week_start or 1) * weekly for s in subjects}
    total_need = sum(remain.values())

    closures = {x.date: x.label for x in st.closures}
    observed = set(st.observe_optional)
    horizon = start + timedelta(days=MAX_DAYS * 7 // 5 + 30)
    hol = {h["date"]: h for h in holidays_between(start - timedelta(days=7), horizon)}
    opt = {h["date"]: h for h in optional_days_between(start, horizon)}
    pins: dict[tuple[str, str], SlotPin] = {}
    my_pins = [p for p in st.pins if p.course == course_index]
    for p in my_pins:
        for sl in (SLOTS if p.slot == "day" else (p.slot,)):
            pins[(p.date, sl)] = p
    last_pin = max((p.date for p in my_pins), default="")

    days: list[Day] = []
    placed = 0.0
    day_no = 0
    d = base_monday                                       # 첫 훈련 주 월요일부터 그린다
    ignored_pins: set[tuple[str, str]] = set()
    over_hours: dict[str, float] = {}
    stats = {"holiday_days": 0, "closure_days": 0, "event_hours": 0.0}
    first_seen: dict[str, str] = {}
    last_seen: dict[str, str] = {}
    sessions: dict[str, int] = {}
    split_hours = {"theory": 0.0, "practice": 0.0, "project": 0.0}

    def pick(sl: str) -> str | None:
        ready = [i for i in remain if remain[i] > 1e-9 and plan_start[i] <= placed + 1e-9]
        if not ready:                                     # 계획보다 빨리 끝났으면 다음 교과를 당겨 온다
            ready = [i for i in remain if remain[i] > 1e-9]
        if not ready:
            return None
        ready.sort(key=lambda i: (plan_end[i], order[i]))
        top = ready[:2]                                   # 기간이 겹치는 두 교과를 오전·오후로 엮는다
        if len(top) == 1:
            return top[0]
        a, b = top
        ta, tb = _split(by_id[a])[0], _split(by_id[b])[0]
        if abs(ta - tb) < 1e-9:
            return a
        return (a if ta > tb else b) if sl == "am" else (b if ta > tb else a)

    while True:
        iso = d.isoformat()
        wd = d.weekday()
        week = (d - base_monday).days // 7 + 1
        done = placed >= total_need - 1e-9 and iso > last_pin
        if wd >= 5:
            d += timedelta(days=1)
            if done and wd == 6:
                break
            continue
        if (iso, "am") in pins or (iso, "pm") in pins:
            ignored_pins.update(k for k in ((iso, "am"), (iso, "pm")) if k in pins)   # 훈련일이면 아래에서 지운다
        if d < start:
            days.append(Day(date=iso, weekday=wd, week=week, status="before", label=hol.get(iso, {}).get("name", "")))
        elif done:
            days.append(Day(date=iso, weekday=wd, week=week, status="after", label=hol.get(iso, {}).get("name", "")))
        elif iso in hol:
            days.append(Day(date=iso, weekday=wd, week=week, status="holiday", label=hol[iso]["name"]))
            stats["holiday_days"] += 1
        elif iso in opt and iso in observed:
            days.append(Day(date=iso, weekday=wd, week=week, status="optional", label=opt[iso]["name"]))
            stats["holiday_days"] += 1
        elif iso in closures:
            days.append(Day(date=iso, weekday=wd, week=week, status="closure", label=closures[iso]))
            stats["closure_days"] += 1
        else:
            day_no += 1
            ignored_pins.discard((iso, "am"))
            ignored_pins.discard((iso, "pm"))
            slots = []
            for sl in SLOTS:
                cap = slot_h[sl]
                slot = Slot(slot=sl, hours=cap)
                pin = pins.get((iso, sl))
                if pin and pin.event:
                    slot.event, slot.pinned = pin.event, True
                    stats["event_hours"] += cap
                    cap = 0
                elif pin and pin.subject_id in remain:
                    slot.pinned = True
                    use = min(cap, remain[pin.subject_id])
                    if use <= 1e-9:                         # 시간을 다 쓴 교과를 고정: 계획보다 한 칸 더 놓인다
                        over_hours[pin.subject_id] = over_hours.get(pin.subject_id, 0.0) + cap
                        use = cap
                    else:
                        remain[pin.subject_id] -= use
                        placed += use
                    slot.segments.append(Segment(subject_id=pin.subject_id, name=by_id[pin.subject_id].name, hours=_r(use)))
                    cap -= use
                while cap > 1e-9:
                    sid = pick(sl)
                    if sid is None:
                        break
                    use = min(cap, remain[sid])
                    if slot.segments and slot.segments[-1].subject_id == sid:
                        slot.segments[-1].hours = _r(slot.segments[-1].hours + use)
                    else:
                        slot.segments.append(Segment(subject_id=sid, name=by_id[sid].name, hours=_r(use)))
                    remain[sid] -= use
                    placed += use
                    cap -= use
                for seg in slot.segments:
                    first_seen.setdefault(seg.subject_id, iso)
                    last_seen[seg.subject_id] = iso
                    sessions[seg.subject_id] = sessions.get(seg.subject_id, 0) + 1
                    t, p, j = _split(by_id[seg.subject_id])
                    split_hours["theory"] += seg.hours * t
                    split_hours["practice"] += seg.hours * p
                    split_hours["project"] += seg.hours * j
                slots.append(slot)
            days.append(Day(date=iso, weekday=wd, week=week, status="train", day_no=day_no, slots=slots))
        d += timedelta(days=1)
        if day_no >= MAX_DAYS:
            while d.weekday() < 5:                        # 상한에서 멈춰도 그 주는 금요일까지 채워 표 열을 맞춘다
                days.append(Day(date=d.isoformat(), weekday=d.weekday(), week=(d - base_monday).days // 7 + 1, status="after"))
                d += timedelta(days=1)
            break

    train = [x for x in days if x.status == "train"]
    end = train[-1].date if train else None
    placed_total = _r(total_need - sum(remain.values()))          # 계획 시간 중 놓인 시간(더 놓인 시간 제외)
    over_total = _r(sum(over_hours.values()))
    # 마지막 주의 남은 칸(교과 시간이 다 들어가서 빈 칸)
    empty_hours = _r(sum(s.hours - sum(g.hours for g in s.segments) for x in train for s in x.slots if not s.event))

    weeks: dict[int, dict] = {}
    for x in days:
        w = weeks.setdefault(x.week, {"no": x.week, "start": x.date, "end": x.date, "hours": 0.0, "train_days": 0,
                                      "off_days": 0, "theory": 0.0, "practice": 0.0, "project": 0.0, "event_hours": 0.0})
        w["end"] = x.date
        if x.status == "train":
            w["train_days"] += 1
            for s in x.slots:
                if s.event:
                    w["event_hours"] += s.hours
                for seg in s.segments:
                    t, p, j = _split(by_id[seg.subject_id])
                    w["hours"] += seg.hours
                    w["theory"] += seg.hours * t
                    w["practice"] += seg.hours * p
                    w["project"] += seg.hours * j
        elif x.status in ("holiday", "optional", "closure"):
            w["off_days"] += 1
    week_list = [{k: (_r(v) if isinstance(v, float) else v) for k, v in w.items()} for w in weeks.values()
                 if any(y.status not in ("before", "after") for y in days if y.week == w["no"])]

    subj = []
    for s in sorted(subjects, key=lambda s: order[s.id]):
        fs, ls = first_seen.get(s.id), last_seen.get(s.id)
        wk = lambda iso: (date.fromisoformat(iso) - base_monday).days // 7 + 1
        aw = (wk(fs), wk(ls)) if fs and ls else None
        subj.append({"id": s.id, "name": s.name, "track": s.track, "hours": s.hours.total,
                     "theory": s.hours.theory, "practice": s.hours.practice, "project": s.hours.project,
                     "placed": _r(s.hours.total - remain[s.id]), "over": _r(over_hours.get(s.id, 0.0)), "first": fs, "last": ls, "sessions": sessions.get(s.id, 0),
                     "plan_weeks": [s.week_start, s.week_end], "actual_weeks": list(aw) if aw else None,
                     "shift": (aw[1] - (s.week_end or aw[1])) if aw else 0})

    tot = sum(split_hours.values()) or 1
    ratios = {k: _r(v / tot) for k, v in split_hours.items()}
    limit = period_end(start, c.months)
    issues = []
    if provisional:
        issues.append({"level": "warn", "code": "provisional_start",
                       "text": f"개강일이 정해지지 않아 {start_s}(다음 월요일)로 임시 배치했어요. 개강일을 넣어 주세요."})
    if start.weekday() >= 5:
        issues.append({"level": "warn", "code": "weekend_start", "text": "개강일이 주말이에요. 첫 훈련일은 다음 월요일부터예요."})
    dpw = course.days_per_week or c.days_per_week
    if dpw != 5:
        issues.append({"level": "warn", "code": "days_per_week",
                       "text": f"과정 조건은 주 {dpw}일인데 일차별 편성표는 월~금 5일로 놓았어요. 실제 운영 요일과 맞는지 확인해 주세요."})
    if over_total:
        names = ", ".join(f"{by_id[k].name}(+{v:g}h)" for k, v in over_hours.items())
        issues.append({"level": "warn", "code": "over_pinned",
                       "text": f"시간을 다 쓴 교과를 고정해 계획보다 {over_total:g}시간이 더 놓였어요: {names}. 고정을 풀거나 교과 시간을 늘려 주세요."})
    if ignored_pins:
        issues.append({"level": "info", "code": "ignored_pin",
                       "text": f"훈련일이 아닌 날(개강 전·공휴일·휴강일)에 걸린 고정 칸 {len(ignored_pins)}개는 반영하지 않았어요: "
                               + ", ".join(sorted({k[0] for k in ignored_pins})[:4])})
    useless = sorted(x.date for x in st.closures if date.fromisoformat(x.date).weekday() >= 5 or x.date < start_s
                     or x.date in hol)
    if useless:
        issues.append({"level": "info", "code": "useless_closure",
                       "text": f"주말·공휴일·개강 전이라 효과가 없는 휴강일: {', '.join(useless[:4])}"})
    if empty_hours > slot_h["am"] + slot_h["pm"]:
        issues.append({"level": "warn", "code": "empty_tail",
                       "text": f"교과가 다 놓인 뒤에도 고정 칸 때문에 빈 칸 {empty_hours:g}시간이 생겼어요(마지막 고정 {last_pin}). 그 고정 칸을 확인해 주세요."})
    if dup_ids:
        issues.append({"level": "warn", "code": "dup_subject_id",
                       "text": f"id가 비었거나 겹치는 교과 {dup_ids}개에 임시 id를 붙였어요. 이 교과는 고정이 저장되지 않을 수 있어요."})
    unplaced = _r(total_need - placed)
    if unplaced > 0:
        issues.append({"level": "fail", "code": "unplaced",
                       "text": f"{unplaced:g}시간을 배치하지 못했어요(훈련일 {MAX_DAYS}일 상한)."})
    if end and date.fromisoformat(end) > limit:
        issues.append({"level": "fail", "code": "over_period",
                       "text": f"수료일 {end}이 훈련 기간 {c.months:g}개월({limit.isoformat()}까지)을 넘어요. "
                               f"공휴일·휴강 {stats['holiday_days'] + stats['closure_days']}일과 교과 외 일정 "
                               f"{stats['event_hours']:g}시간만큼 밀렸어요."})
    if project_floor and ratios["project"] + 1e-9 < project_floor:
        issues.append({"level": "fail", "code": "project_ratio",
                       "text": f"프로젝트 비율 {ratios['project']:.1%}가 하한 {project_floor:.0%}보다 낮아요."})
    late = sorted((x for x in subj if x["shift"] > 0), key=lambda x: -x["shift"])
    if late:
        why = [w for w, n in (("공휴일", stats["holiday_days"]), ("기관 휴강", stats["closure_days"]),
                              ("교과 외 일정", stats["event_hours"]), ("주 중간 개강", 0 < start.weekday() < 5)) if n]
        issues.append({"level": "info", "code": "shifted",
                       "text": f"계획 주차보다 늦게 끝나는 교과 {len(late)}개({'·'.join(why) or '배치 순서'} 때문). "
                               f"가장 많이 밀린 교과: {late[0]['name']}(+{late[0]['shift']}주)"})
    years = holiday_years()
    if train and years and (int(train[-1].date[:4]) > max(years) or start.year < min(years)):
        issues.append({"level": "warn", "code": "holiday_coverage",
                       "text": f"공휴일 자료는 {min(years)}~{max(years)}년만 있어요. 그 밖의 해는 공휴일을 빼지 못했어요(확인 필요)."})
    unknown_pins = [p for p in my_pins if p.subject_id and p.subject_id not in by_id]
    if unknown_pins:
        issues.append({"level": "warn", "code": "stale_pin",
                       "text": f"없어진 교과를 가리키는 고정 칸 {len(unknown_pins)}개는 무시했어요."})

    return {
        "course": course.name,
        "start_date": start_s, "provisional_start": provisional, "end_date": end, "limit_date": limit.isoformat(),
        "slot_hours": slot_h, "daily_hours": daily,
        "days": [x.model_dump() for x in days], "weeks": week_list, "subjects": subj,
        "totals": {"train_days": len(train), "holiday_days": stats["holiday_days"], "closure_days": stats["closure_days"],
                   "event_hours": _r(stats["event_hours"]), "need_hours": _r(total_need), "placed_hours": placed_total,
                   "target_hours": c.total_hours, "over_hours": over_total, "empty_hours": empty_hours, "calendar_weeks": len(week_list),
                   "split": {k: _r(v) for k, v in split_hours.items()}, "ratios": ratios, "project_floor": project_floor},
        # 달력에 그릴 공휴일(주말 포함, 개강 주 월요일 ~ 수료 주 일요일). 평일에 빠진 날은 totals.holiday_days
        "holidays": holidays_between(base_monday,
                                     date.fromisoformat(days[-1].date) + timedelta(days=6 - days[-1].weekday)) if days else [],
        "optional_days": [{**o, "observed": o["date"] in observed} for o in opt.values()
                          if date.fromisoformat(o["date"]).weekday() < 5 and (not end or o["date"] <= end or o["date"] in observed)],
        "issues": issues,
    }


def period_end(d: date, months: float) -> date:
    """개강일부터 n개월 기간의 마지막 날. 민법 제160조처럼 같은 날짜의 전날, 그 날짜가 없는 달이면 그 달 말일.
    소수 개월은 30일로 셈한다(확인 필요: 사업별 기준이 다를 수 있음)."""
    whole = int(months)
    y, m = divmod(d.month - 1 + whole, 12)
    last = [31, 29 if _leap(d.year + y) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m]
    extra = math.ceil((months - whole) * 30)
    if d.day > last:
        return date(d.year + y, m + 1, last) + timedelta(days=extra)
    return date(d.year + y, m + 1, d.day) + timedelta(days=extra - 1)


def _leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
