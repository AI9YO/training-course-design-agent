"""상세도 검사 (제출물·마일스톤·공통 산출물·루브릭) — 설계 예시 그대로."""

from app.core import agent_checks as ac
from app.core.detail_checks import check_details, deliverable_problems, subject_words, words
from app.core.models import (
    Course,
    Curriculum,
    Milestone,
    ProjectPlan,
    RubricItem,
    SkillTarget,
    Subject,
)

ML = Subject(id="S01", name="머신러닝 모델링", track="track", topics=["회귀·분류·군집", "평가지표와 교차검증", "과적합과 튜닝"],
             objectives=["scikit-learn으로 분류 모델을 학습한다"])
ARTS = ["노트북", "모델", "보고서", "비교표"]


def test_words_strip_particles_and_generic():
    w = words("평가지표와 교차검증", "실습 과제를 수행한다")
    assert "평가지표" in w and "교차검증" in w
    assert not {"실습", "과제", "수행한다"} & set(w)


def test_deliverable_examples_from_design():
    cw = subject_words(ML)
    assert deliverable_problems("실습 과제", cw, ARTS)                                  # 짧고, 결과물·내용 없음
    assert deliverable_problems("머신러닝 실습 과제 제출", cw, ARTS)                      # 결과물 형태 없음
    assert not deliverable_problems("타이타닉 데이터로 분류 모델 3개를 만들고 평가지표로 비교한 노트북", cw, ARTS)
    p = deliverable_problems("타이타닉 생존 예측 모델과 비교표 결과물", cw, ARTS)            # 구체적이지만 교과 단어 없음 → 다시 쓰기
    assert len(p) == 1 and "교과 내용 단어" in p[0] and "분류" in p[0]


def _cur(plan: ProjectPlan | None, deliverable="타이타닉 데이터로 분류 모델 3개를 만들고 평가지표로 비교한 노트북"):
    ml = ML.model_copy(update={"deliverable": deliverable, "week_start": 1, "week_end": 2})
    cap = Subject(id="S02", name="AI 서비스 팀 프로젝트", track="capstone", week_start=3, week_end=6,
                  topics=["RAG 서비스 배포"], project_plan=plan)
    return Curriculum(courses=[Course(name="c", subjects=[ml, cap])], skill_targets=[
        SkillTarget(id="K1", text="분류 모델을 평가지표로 평가한다", subject_ids=["S01"], keywords=["분류", "평가지표"]),
        SkillTarget(id="K2", text="RAG 서비스를 Docker로 배포한다", subject_ids=["S02"], keywords=["RAG", "Docker", "배포"])])


GOOD = ProjectPlan(
    milestones=[Milestone(weeks="1", goal="문제 정의와 평가셋 확정", output="기획서와 평가셋 50건"),
                Milestone(weeks="2", goal="베이스라인 구현과 지표 측정", output="베이스라인 지표표"),
                Milestone(weeks="3~4", goal="개선·배포와 최종 발표 준비", output="배포 URL과 발표 자료")],
    deliverables=["Docker로 배포한 RAG 서비스 URL", "평가지표 개선 전후를 정리한 리포트", "분류·RAG 구현 코드 저장소와 README"],
    rubric=[RubricItem(name="배포", points=40, skill_target_ids=["K2"], good="Docker로 배포한 RAG 서비스 URL이 실제로 호출됨"),
            RubricItem(name="성능 근거", points=30, skill_target_ids=["K1"], good="평가지표 개선 전후를 표로 보이고 원인을 설명함"),
            RubricItem(name="문서", points=30, skill_target_ids=["K2"], good="README만 보고 RAG 서비스를 다시 배포할 수 있음")])


def _fails(cur):
    return [i for i in check_details(cur, ac._issue) if i["level"] == "FAIL"]


def test_good_plan_passes():
    assert _fails(_cur(GOOD)) == []


def test_missing_plan_and_deliverable_fail():
    codes = {i["code"] for i in _fails(_cur(None, deliverable=""))}
    assert {"deliverable", "project_plan"} <= codes


def test_milestone_gap_and_too_long():
    plan = GOOD.model_copy(update={"milestones": [Milestone(weeks="1", goal="기획과 평가셋 확정", output="기획서"),
                                                  Milestone(weeks="3~4", goal="개발과 배포 진행", output="배포 URL")]})
    msg = " ".join(i["message"] for i in _fails(_cur(plan)))
    assert "[2]주차 마일스톤이 없어요" in msg
    plan = GOOD.model_copy(update={"milestones": [Milestone(weeks="1~4", goal="전체 개발을 진행함", output="결과물")]})
    msg = " ".join(i["message"] for i in _fails(_cur(plan)))
    assert "2주 이하" in msg and "결과물 형태" in msg


def test_rubric_shape_and_skill_links():
    bad = GOOD.model_copy(update={"rubric": [
        RubricItem(name="아이디어 참신성", points=40, skill_target_ids=["K2"], good="다른 팀과 겹치지 않는 주제를 고름"),
        RubricItem(name="팀워크", points=30, skill_target_ids=["K2"], good="회의에 빠짐없이 참여함"),
        RubricItem(name="발표", points=30, skill_target_ids=["K2"], good="잘함")]})
    msg = " ".join(i["message"] for i in _fails(_cur(bad)))
    assert "'발표': 잘한 기준을 구체적으로" in msg
    assert "K2의 기술 단어가 없어요" in msg
    assert "K2(RAG 서비스를 Docker로 배포한다)를 평가하는 루브릭 항목이 없어요" in msg
    off = GOOD.model_copy(update={"rubric": [RubricItem(name="배포", points=80, skill_target_ids=["K2"], good="Docker로 RAG를 배포하고 호출 확인"),
                                             RubricItem(name="문서", points=30, skill_target_ids=["K2"], good="README로 RAG 서비스를 재현 가능")]})
    msg = " ".join(i["message"] for i in _fails(_cur(off)))
    assert "항목이 2개" in msg and "합계가 110점" in msg and "10~50점" in msg


def test_artifact_words_extend_per_course():
    cur = _cur(GOOD, deliverable="분류 규칙으로 동작하는 퍼즐 레벨 빌드 패키지")
    assert not any(i["code"] == "deliverable" for i in _fails(cur))  # '빌드'는 기본 목록
    cur = _cur(GOOD, deliverable="분류 규칙으로 동작하는 퍼즐 레벨 묶음 패키지")
    assert any(i["code"] == "deliverable" for i in _fails(cur))
    cur.artifact_words = ["패키지"]
    assert not any(i["code"] == "deliverable" for i in _fails(cur))


def test_imported_schedule_marks_detail_checks_no_info():
    cur = _cur(None, deliverable="")
    from app.core.models import Conditions
    c = Conditions(total_hours=240, months=2)
    issues = ac.run_all(cur, c, [], imported=True)["results"]["check_coverage"]["issues"]
    assert not any(i["level"] == "FAIL" and i["code"] in ("deliverable", "project_plan") for i in issues)
