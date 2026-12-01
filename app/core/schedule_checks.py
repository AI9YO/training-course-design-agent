"""편성 현실성 검사 — LLM 없음. 이식: 팀원 A check_rules (주차 연속성·시간 용량·필수 교과·총시간 일치).

규정 검사(engine)는 공고·프리셋 규정, 여기는 운영자 입력과 편성표 자체의 정합성을 본다.
"""

from __future__ import annotations

from app.core.models import Conditions, Curriculum, RuleResult
from app.core.preflight import total_weeks, weekly_hours


def _row(rid: str, item: str, ok: bool, actual: str, course: str, criterion: str) -> RuleResult:
    return RuleResult(rule_id=rid, item=item, grade="required", course=course, criterion=criterion, actual=actual,
                      status="pass" if ok else "fail", on_violation="편성표 수정 필요", origin="notice")


def check_schedule(cur: Curriculum, c: Conditions, project_floor: float) -> list[RuleResult]:
    out: list[RuleResult] = []
    weekly, weeks = weekly_hours(c), total_weeks(c)
    for course in cur.courses:
        subs = course.subjects
        total = sum(s.hours.total for s in subs)
        project = sum(s.hours.project for s in subs)
        ratio = project / total if total else 0
        last = max((s.week_end or 0 for s in subs), default=0)
        text = " ".join(s.name + " " + " ".join(s.topics) for s in subs).lower()
        missing = [x for x in c.required_subjects if x.lower() not in text]
        gaps, over, prev = [], [], 0
        for s in sorted(subs, key=lambda s: (s.week_start or 0, s.week_end or 0)):
            ws, we = s.week_start or 0, s.week_end or 0
            if we < ws:
                gaps.append(f"{s.name} 주차 역순({ws}~{we}주)")
            elif ws > prev + 1:
                gaps.append(f"{s.name} 앞에 빈 주({prev + 1}~{ws - 1}주)")
            prev = max(prev, we)
            cap = max(we - ws + 1, 0) * weekly
            if s.hours.total <= 0:
                over.append(f"{s.name} {s.hours.total:g}시간")
            elif s.hours.total > cap:
                over.append(f"{s.name} {s.hours.total:g}시간 > 가능 {cap:g}시간")
        n = course.name
        out += [
            _row("S-01", "총 훈련시간 = 입력값", total == c.total_hours, f"{total:g}시간", n, f"= {c.total_hours}"),
            _row("S-02", f"프로젝트 비율 {project_floor:.0%} 이상", ratio >= project_floor - 1e-9,
                 f"{project:g}시간 ({ratio:.1%})", n, f">= {project_floor}"),
            _row("S-03", "주차 범위", last <= weeks, f"마지막 {last}주차", n, f"<= {weeks}주"),
            _row("S-04", "필수 교과 포함", not missing, "누락: " + ", ".join(missing) if missing else "모두 포함", n,
                 ", ".join(c.required_subjects) or "없음"),
            _row("S-05", "주차 연속성 (빈 주 없음)", not gaps, ", ".join(gaps) or "1주부터 빈틈없음", n, "연속"),
            _row("S-06", f"교과 시간 ≤ 주차 범위 × 주당 {weekly:g}시간", not over, ", ".join(over) or "모두 들어감", n,
                 "용량 이내"),
        ]
    return out
