"""방향 충돌 토론 참여자 고르기 (app/services/workflow.debate_participants)."""

from app.core.models import Finding
from app.services.workflow import debate_participants


def f(fid: str, who: str) -> Finding:
    return Finding(id=fid, source="persona", nature="ambiguous", severity="major", problem=f"딥러닝 기초가 없음 ({who})", suggestion="보충")


def test_same_student_on_both_sides_still_opens_debate():
    """반복 평가에서 한 학생이 늘리기·줄이기 지적을 모두 내도 양쪽에 참여자가 있어야 토론이 열린다."""
    debate = {"up": ["a", "b"], "down": ["c"]}
    findings = [f("a", "기계·전자 전공 비개발자"), f("b", "생산설비 현장 전직자"), f("c", "기계·전자 전공 비개발자")]
    roster = [{"id": "mech_elec", "name": "기계·전자 전공 비개발자", "profile": "기계공학 졸업"}]
    people, pool = debate_participants(debate, findings, roster)
    assert {p["side"] for p in people} == {"늘리기·앞당기기", "줄이기·미루기"}
    assert [p["name"] for p in people if p["side"] == "늘리기·앞당기기"] == ["기계·전자 전공 비개발자", "생산설비 현장 전직자"]
    assert [p["name"] for p in people if p["side"] == "줄이기·미루기"] == ["줄이기·미루기 검증원"]
    assert len(pool) == 6
