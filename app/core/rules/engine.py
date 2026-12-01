"""c4a 규칙 엔진 — LLM 없음 (p1).

이식 출처: 팀원 D engine/rule_check.py (compute_metrics · integrity_issues · check · to_feedback).
바뀐 점: 한국어 키 → 공통 모델(영문 키), 결과 상태를 통일 코드값(fail/warn/unverified/info/pass)으로,
미검증 프리셋 규정(verified=False)의 위반은 필수 위반으로 세지 않고 `warn`으로 낮춘다(Q4).
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any

from app.core.models import CheckReport, Course, CourseCheck, Curriculum, Rule, RuleResult

METRICS = (
    "total_hours", "project_ratio", "practice_ratio", "remote_realtime_ratio", "nonrealtime_hours",
    "industry_instructor_ratio", "days_per_week", "daily_hours", "class_size", "job_code",
    "start_date", "end_date", "duration_months",
)
INDUSTRY_TYPES = ("현직자", "기업인증")


def _d(s: Any) -> date:
    return date.fromisoformat(str(s)[:10])


def compute_metrics(course: Course) -> dict[str, Any]:
    """과정 하나의 측정 항목 값을 계산한다."""
    subs = course.subjects
    theory = sum(s.hours.theory for s in subs)
    practice = sum(s.hours.practice for s in subs)
    project = sum(s.hours.project for s in subs)
    total = theory + practice + project
    remote_rt = sum(s.hours.remote_live for s in subs)
    nonrt = sum(s.hours.remote_async for s in subs)
    industry = sum(s.hours.total for s in subs if s.instructor_type in INDUSTRY_TYPES)

    def ratio(x: float) -> float:
        return x / total if total else 0

    m: dict[str, Any] = {
        "total_hours": total,
        "project_ratio": ratio(project),
        "practice_ratio": ratio(practice + project),
        "remote_realtime_ratio": ratio(remote_rt),
        "nonrealtime_hours": nonrt,
        "industry_instructor_ratio": ratio(industry),
        "days_per_week": course.days_per_week,
        "daily_hours": course.daily_hours,
        "class_size": course.class_size,
        "job_code": course.job_code,
        "start_date": course.start_date,
        "end_date": course.end_date,
    }
    if course.start_date and course.end_date:
        days = (_d(course.end_date) - _d(course.start_date)).days + 1
        m["duration_months"] = round(days / 30.44, 2)
        m["_capacity_hours"] = math.floor(
            days / 7 * (course.days_per_week or 0) * (course.daily_hours or 0)
        )
    return m


def integrity_issues(course: Course, metrics: dict[str, Any]) -> list[str]:
    """규정과 별개로, 편성표 숫자가 서로 맞는지 확인한다."""
    issues = []
    for s in course.subjects:
        if s.hours.total != s.hours.delivery_total:
            issues.append(
                f"교과 '{s.name}': 이론+실습+프로젝트({s.hours.total:g}) ≠ 집체+원격({s.hours.delivery_total:g})"
            )
    cap = metrics.get("_capacity_hours")
    if cap is not None and metrics["total_hours"] > cap:
        issues.append(
            f"총 {metrics['total_hours']:g}시간은 기간·주당일수·1일시간으로 가능한 최대 {cap}시간을 넘음"
        )
    return issues


def compare(actual: Any, op: str, value: Any) -> bool | None:
    """None = 값이 없거나 규칙 값 모양이 잘못돼 검사 불가(템플릿 오류로 전체 검사가 멈추지 않게)."""
    if actual is None:
        return None
    try:
        return _compare(actual, op, value)
    except (TypeError, ValueError, KeyError):
        return None


def _compare(actual: Any, op: str, value: Any) -> bool | None:
    if op == "in":
        return actual in value
    if op == "between":
        lo, hi = value
        if isinstance(actual, str):
            return _d(lo) <= _d(actual) <= _d(hi)
        return lo <= actual <= hi
    if isinstance(actual, str) and len(actual) >= 8 and actual[4] == "-":
        actual, value = _d(actual), _d(value)
    return {
        ">=": actual >= value, "<=": actual <= value, ">": actual > value,
        "<": actual < value, "==": actual == value,
    }[op]


def _status(rule: Rule, ok: bool | None) -> str:
    if ok is None:
        return "unverified"
    if ok:
        return "pass"
    if not rule.verified:
        return "warn"
    return {"required": "fail", "conditional": "warn", "recommended": "info", "human_check": "warn"}[rule.grade]


def _round(v: Any) -> Any:
    return round(v, 3) if isinstance(v, float) else v


def effective(r: Rule) -> Rule:
    """c4e에서 운영자가 '프리셋 값 사용'을 고른 충돌 규정은 프리셋 조건으로 검사한다."""
    if r.decision == "use_preset" and r.conflict_with:
        return r.model_copy(update={"condition": r.conflict_with})
    return r


def check(rules: list[Rule], curriculum: Curriculum) -> CheckReport:
    computable = [effective(r) for r in rules if r.method == "compute" and r.condition and r.decision != "exclude"]
    courses: list[CourseCheck] = []
    req = cond = 0
    for course in curriculum.courses:
        metrics = compute_metrics(course)
        rows = []
        for r in computable:
            c = r.condition
            actual = metrics.get(c.metric)
            st = _status(r, compare(actual, c.op, c.value))
            rows.append(RuleResult(
                rule_id=r.id, item=r.item, grade=r.grade, course=course.name,
                criterion=f"{c.metric} {c.op} {c.value}", actual=_round(actual), status=st,
                on_violation=r.on_violation, origin=r.origin,
            ))
        issues = integrity_issues(course, metrics)
        course_req = len(issues) + sum(1 for x in rows if x.status == "fail")
        req += course_req
        cond += sum(1 for x in rows if x.status == "warn" and x.grade == "conditional")
        courses.append(CourseCheck(
            course=course.name, passed=course_req == 0,
            metrics={k: _round(v) for k, v in metrics.items() if not k.startswith("_")},
            results=rows, integrity_issues=issues,
        ))
    report = CheckReport(passed=req == 0, required_violations=req, conditional_violations=cond, courses=courses)
    report.instructions = to_feedback(report)
    return report


def to_feedback(report: CheckReport) -> list[str]:
    """생성 에이전트에 돌려줄 수정 지시 문장."""
    lines = []
    for c in report.courses:
        for r in c.results:
            if r.status in ("fail", "warn"):
                lines.append(
                    f"[{c.course}] {r.item}({r.grade}): 기준 {r.criterion}, 현재 {r.actual} → {r.on_violation}"
                )
            elif r.status == "unverified":
                lines.append(f"[{c.course}] {r.item}: 값이 없어 검사 불가. 해당 값을 채울 것")
        lines += [f"[{c.course}] 숫자 불일치: {i}" for i in c.integrity_issues]
    return lines
