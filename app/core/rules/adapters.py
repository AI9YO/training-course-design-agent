"""원본 한국어 키 형식 → 공통 모델 변환.

- 팀원 D F1 규정 프로필(`rules[]`: 항목·등급·판정방식·조건·근거·확신도)
- 팀원 D F3 커리큘럼(`과정[]`: 교과·이론·실습·프로젝트·집체·실시간원격·비실시간원격·교사구분)

F1 출력은 c4d 공고 추출 에이전트의 응답 형식으로도 쓴다(프롬프트를 바꾸지 않고 이식).
"""

from __future__ import annotations

from typing import Any

from app.core.models import Condition, Course, Curriculum, Evidence, HourSplit, Rule, Subject

GRADE = {"필수": "required", "조건부": "conditional", "권장": "recommended", "사람확인": "human_check"}
METHOD = {"계산": "compute", "판단": "judge", "기재": "statement", "사람확인": "human_check"}
SCOPE = {"과정별": "course", "기관": "institution", "제출": "submission"}
CONFIDENCE = {"높음": 0.9, "중간": 0.6, "낮음": 0.3}


def rule_from_f1(r: dict[str, Any]) -> Rule:
    c = r.get("조건")
    return Rule(
        id=r["id"],
        item=r.get("항목", ""),
        grade=GRADE.get(r.get("등급", ""), "human_check"),
        method=METHOD.get(r.get("판정방식", ""), "human_check"),
        condition=Condition(metric=c["측정항목"], op=c["연산"], value=c["값"], unit=c.get("단위", ""))
        if c else None,
        description=r.get("조건_서술", "") or r.get("비고", ""),
        on_violation=r.get("위반시_결과", ""),
        scope=SCOPE.get(r.get("적용범위", ""), r.get("적용범위", "course")),
        evidence=[Evidence(location=e.get("위치", ""), quote=e.get("원문", "")) for e in r.get("근거", [])],
        confidence=CONFIDENCE.get(r.get("확신도", ""), 0.5),
        origin="notice",
    )


def rules_from_f1(profile: dict[str, Any]) -> list[Rule]:
    return [rule_from_f1(r) for r in profile.get("rules", [])]


def curriculum_from_f3(data: dict[str, Any]) -> Curriculum:
    courses = []
    for c in data.get("과정", []):
        subjects = [
            Subject(
                id=f"s{i + 1}",
                name=s.get("교과명", ""),
                hours=HourSplit(
                    theory=s.get("이론", 0), practice=s.get("실습", 0), project=s.get("프로젝트", 0),
                    onsite=s.get("집체", 0), remote_live=s.get("실시간원격", 0),
                    remote_async=s.get("비실시간원격", 0),
                ),
                instructor_type=s.get("교사구분", ""),
                objectives=s.get("학습목표", []),
                assessment=s.get("평가방법", ""),
            )
            for i, s in enumerate(c.get("교과", []))
        ]
        courses.append(Course(
            name=c.get("과정명", ""), job_code=c.get("job_code"),
            start_date=c.get("start_date"), end_date=c.get("end_date"),
            days_per_week=c.get("days_per_week"), daily_hours=c.get("daily_hours"),
            class_size=c.get("class_size"), subjects=subjects,
        ))
    return Curriculum(title=data.get("제목", ""), courses=courses)
