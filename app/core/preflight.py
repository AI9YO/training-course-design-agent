"""c1a 실행 전 점검 — LLM 없음. 이식: 이익준 total_weeks/max_weeks + joupark intake.preflight."""

from __future__ import annotations

import math
from datetime import date, timedelta

from app.core.models import Conditions, Rule
from app.core.rules.engine import compare


def weekly_hours(c: Conditions) -> float:
    return c.days_per_week * c.daily_hours


def total_weeks(c: Conditions) -> int:
    """총 훈련시간을 주당 시간으로 나눈 편성 주수."""
    return math.ceil(c.total_hours / weekly_hours(c))


def max_weeks(c: Conditions) -> int:
    """훈련 기간(개월)에 들어가는 최대 주 수 (한 달 ≈ 4.35주)."""
    return math.ceil(c.months * 4.35)


def end_date(c: Conditions) -> str | None:
    if not c.start_date:
        return None
    # 마지막 훈련 주의 달력 끝날. 규정 엔진은 (기간 일수 / 7 × 주당 일수 × 1일 시간)으로 용량을 잰다.
    return (date.fromisoformat(c.start_date) + timedelta(weeks=total_weeks(c), days=-1)).isoformat()


def preflight(c: Conditions, rules: list[Rule]) -> list[dict]:
    """[{level: fail|warn|info, item, detail}] — fail이 있으면 생성하지 않는다."""
    out = []

    def add(level, item, detail):
        out.append({"level": level, "item": item, "detail": detail})

    weeks, cap = total_weeks(c), max_weeks(c)
    if weeks > cap:
        add("fail", "기간 안에 소화 불가",
            f"주당 {weekly_hours(c):g}시간이면 {weeks}주가 필요한데 {c.months:g}개월에는 최대 {cap}주예요. "
            "총 시간을 줄이거나 1일 시간·기간을 늘리세요.")
    else:
        add("info", "편성 주수", f"{weeks}주 (주당 {weekly_hours(c):g}시간, 기간 안 최대 {cap}주)")
    if c.daily_hours > 8:
        add("warn", "1일 훈련시간", f"{c.daily_hours:g}시간 — 내일배움카드 운영규정 1일 8시간 상한과 충돌할 수 있어요.")
    for r in rules:
        if r.method != "compute" or not r.condition or r.merge_flag == "conflict" and not r.confirmed_by:
            continue
        cond = r.condition
        val = {"total_hours": c.total_hours, "daily_hours": c.daily_hours, "days_per_week": c.days_per_week,
               "class_size": c.class_size, "project_ratio": c.min_project_ratio}.get(cond.metric)
        if val is None or cond.metric == "project_ratio" and cond.op not in (">=", ">"):
            continue
        ok = compare(val, cond.op, cond.value)
        if ok is False:
            level = "fail" if r.grade == "required" and r.verified else "warn"
            label = "프로젝트 비율 하한" if cond.metric == "project_ratio" else r.item
            add(level, label, f"입력 {val} — 규정 {cond.metric} {cond.op} {cond.value} ({r.id})")
    if not c.required_subjects:
        add("info", "필수 교과", "지정 없음 — 생성기가 자유롭게 구성해요.")
    if not c.design_intent.strip():
        add("warn", "설계 의도", "비어 있어요. 강사 의도가 있으면 생성 품질이 좋아져요(검증에는 쓰지 않음).")
    return out


def project_ratio_floor(c: Conditions, rules: list[Rule]) -> float:
    """운영자 입력 하한과 규정 하한 중 큰 값 (이익준 min_project_ratio)."""
    floors = [c.min_project_ratio] + [
        float(r.condition.value) for r in rules
        if r.method == "compute" and r.condition and r.condition.metric == "project_ratio"
        and r.condition.op in (">=", ">") and r.merge_flag != "missing_suspect"
        and isinstance(r.condition.value, (int, float))
    ]
    return max(floors)
