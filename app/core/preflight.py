"""c1a 실행 전 점검 — LLM 없음. 이식: 이익준 total_weeks/max_weeks + joupark intake.preflight."""

from __future__ import annotations

import math
from datetime import date, timedelta

from app.core.models import Conditions, PersonaSpec, Rule
from app.core.rules.engine import compare, effective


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


# 운영규정 제14조 2항: 첨단산업 디지털 핵심 실무인재 양성훈련(KDT 정식) 과정의 훈련기간은 3개월 이상 1년 이하.
# 단기 심화 과정(kdt_short, 제15조의2)은 기준이 달라 빼고, 심의위원회 선정 과정은 예외가 있어 막지 않고 경고만 한다.
PERIOD_PRESETS = ("kdt_regular", "kdt_8")
PERIOD_MIN_WEEKS = 13          # 3개월


def preflight(c: Conditions, rules: list[Rule], preset_id: str | None = None) -> list[dict]:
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
    if preset_id in PERIOD_PRESETS and weeks < PERIOD_MIN_WEEKS:
        need_daily = math.floor(c.total_hours / (PERIOD_MIN_WEEKS * c.days_per_week))
        need_total = PERIOD_MIN_WEEKS * math.ceil(weekly_hours(c))
        fix = []
        if need_daily >= 1:
            fix.append(f"1일 훈련시간을 {need_daily:g}시간 이하로 낮추거나(→ {math.ceil(c.total_hours / (need_daily * c.days_per_week))}주)")
        fix.append(f"총 훈련시간을 {need_total:g}시간 이상으로 늘리세요")
        add("warn", "훈련기간 3개월 미만",
            f"편성이 {weeks}주예요(주당 {weekly_hours(c):g}시간). 운영규정 제14조 2항은 훈련기간 3개월({PERIOD_MIN_WEEKS}주) "
            f"이상을 요구해요. {' '.join(fix)}. 과정심사 심의위원회 선정 과정이면 예외가 인정될 수 있어요.")
    if c.daily_hours > 8:
        add("warn", "1일 훈련시간", f"{c.daily_hours:g}시간 — 내일배움카드 운영규정 1일 8시간 상한과 충돌할 수 있어요.")
    values = condition_metrics(c)
    for r in rules:
        if (r.method != "compute" or not r.condition or r.decision == "exclude"
                or r.merge_flag == "conflict" and not r.confirmed_by):
            continue
        cond = effective(r).condition
        if cond.metric not in values or cond.metric == "project_ratio" and cond.op not in (">=", ">"):
            continue
        blocking = r.grade == "required" and r.verified
        val = values[cond.metric]
        if val is None:
            # 편성표가 아니라 입력값으로 정해지는 항목 — 비워 두면 최종 규정 검사에서 확인할 수 없다
            if blocking and cond.metric in INPUT_ONLY:
                add("warn", r.item, f"입력이 비어 있어 규정 {cond.metric} {cond.op} {cond.value}를 확인할 수 없어요 ({r.id}). "
                                    "생성은 되지만 최종 판정에서 '확인 불가'로 남아요.")
            continue
        try:
            ok = compare(val, cond.op, cond.value)
        except (ValueError, TypeError):
            ok = None
        if ok is False:
            label = "프로젝트 비율 하한" if cond.metric == "project_ratio" else r.item
            hint = " 편성표를 아무리 고쳐도 바뀌지 않는 입력값이라 생성 전에 고쳐야 해요." if cond.metric in INPUT_ONLY else ""
            add("fail" if blocking else "warn", label,
                f"입력 {val} — 규정 {cond.metric} {cond.op} {cond.value} ({r.id}).{hint}")
    if not c.required_subjects:
        add("info", "필수 교과", "지정 없음 — 생성기가 자유롭게 구성해요.")
    if not c.design_intent.strip():
        add("warn", "설계 의도", "비어 있어요. 강사 의도가 있으면 생성 품질이 좋아져요(검증에는 쓰지 않음).")
    return out


# 편성표(교과·시간)와 무관하게 3단계 입력값만으로 정해지는 측정 항목.
# 생성·반려 루프는 교과만 고치므로 여기서 어긋나면 어떤 버전도 규정 판정을 통과할 수 없다.
INPUT_ONLY = ("start_date", "end_date", "duration_months", "job_code")


def condition_metrics(c: Conditions) -> dict:
    """입력 조건만으로 알 수 있는 측정 항목 값 (규정 엔진 compute_metrics와 같은 키·계산)."""
    m = {"total_hours": c.total_hours, "daily_hours": c.daily_hours, "days_per_week": c.days_per_week,
         "class_size": c.class_size, "project_ratio": c.min_project_ratio,
         "job_code": c.job_code or None, "start_date": c.start_date or None, "end_date": None, "duration_months": None}
    if c.start_date:
        try:
            end = end_date(c)
            m["end_date"] = end
            m["duration_months"] = round(((date.fromisoformat(end) - date.fromisoformat(c.start_date)).days + 1) / 30.44, 2)
        except ValueError:
            pass
    return m


def project_ratio_floor(c: Conditions, rules: list[Rule]) -> float:
    """운영자 입력 하한과 규정 하한 중 큰 값 (이익준 min_project_ratio)."""
    floors = [c.min_project_ratio] + [
        float(r.condition.value) for r in rules
        if r.method == "compute" and r.condition and r.condition.metric == "project_ratio"
        and r.condition.op in (">=", ">") and r.merge_flag != "missing_suspect"
        and isinstance(r.condition.value, (int, float))
    ]
    return max(floors)


def coverage_checks(c: Conditions, roster: list[PersonaSpec]) -> list[dict]:
    """커버 범위 점검 (docs/설계_커버리지_판정.md §2). fail이 있으면 생성하지 않는다."""
    active = [p for p in roster if p.status == "active"]
    by = {s: [p.name for p in active if p.scope == s] for s in ("cover", "support", "exclude")}
    out = []
    if active and not by["cover"]:
        out.append({"level": "fail", "item": "커버 대상",
                    "detail": "수료시켜야 할 페르소나(커버)가 없어요. 명단에서 한 명 이상을 '커버'로 두세요."})
    if by["support"] and not c.support_plan.strip():
        out.append({"level": "fail", "item": "불가피 포함 대책",
                    "detail": f"불가피하게 포함한 페르소나({', '.join(by['support'])})가 있는데 학습 관리·중도이탈 방지 계획이 비었어요. "
                              "최소한의 대책을 적어야 생성할 수 있어요."})
    if by["exclude"] and not c.selection.strip():
        out.append({"level": "warn", "item": "선발 기준",
                    "detail": f"선발에서 제외할 페르소나({', '.join(by['exclude'])})가 있는데 모집·선발 계획이 비었어요. "
                              "어떻게 거를지(진단평가·사전과정 등)를 적어 두세요."})
    if by["cover"]:
        weakest = min((p for p in active if p.scope == "cover"), key=lambda p: p.level)
        out.append({"level": "info", "item": "커버 범위",
                    "detail": f"수료시킬 대상 {len(by['cover'])}명, 가장 약한 대상: {weakest.name}(준비도 {weakest.level})"
                              + (f" · 불가피 포함 {len(by['support'])}명" if by["support"] else "")
                              + (f" · 선발 제외 {len(by['exclude'])}명" if by["exclude"] else "")})
    return out
