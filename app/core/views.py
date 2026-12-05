"""p3 검증용 입력 제한. 검증 에이전트에는 편성의 실체만 보여 준다.

이익준 실험(2026-10-26): 같은 편성에 홍보성 개요·배분 이유를 붙이자 5회 평균이 3.46 → 3.22로 움직였다.
그래서 rationale · compliance_notes · summary · 설계 의도는 검증 입력에서 뺀다.
"""

from __future__ import annotations

import json

from app.core.models import Curriculum

LEARNER_FIELDS = ("name", "week_start", "week_end", "topics", "objectives", "assessment", "prerequisites")


def learner_view(cur: Curriculum) -> str:
    rows = []
    for course in cur.courses:
        for s in course.subjects:
            d = {k: getattr(s, k) for k in LEARNER_FIELDS}
            if s.deliverable:
                d["deliverable"] = s.deliverable
            if s.project_plan:
                d["project_plan"] = s.project_plan.model_dump()
            d["hours"] = {"theory": s.hours.theory, "practice": s.hours.practice, "project": s.hours.project}
            d["remote_hours"] = s.hours.remote_live + s.hours.remote_async
            rows.append(d)
    return json.dumps({"course": [c.name for c in cur.courses], "subjects": rows}, ensure_ascii=False, indent=1)


def reviewer_view(cur: Curriculum) -> str:
    """심사위원에게는 심사 대상(편성표·목표·평가)을 보여 주되 생성기의 자기 설명(rationale)은 뺀다."""
    data = cur.model_dump(exclude={"plan": True, "courses": {"__all__": {"subjects": {"__all__": {
        "rationale", "compliance_notes", "predicted", "observed", "id", "quiz", "skill_target_ids"}}}}})
    return json.dumps(data, ensure_ascii=False, indent=1)
