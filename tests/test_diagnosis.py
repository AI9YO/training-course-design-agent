"""1회차 실패 진단과 2회차 경로 (app/core/diagnosis.py · Workflow.start_second_attempt). AI를 부르지 않는다."""

import pytest

from app.agents.agentic import policies as pol
from app.agents.agentic.pipeline import Policies
from app.core.diagnosis import conditions_key, diagnose
from app.core.models import CheckReport, Course, Curriculum, HourSplit, PersonaResult, Subject, Version
from app.core.verdict import judge
from app.demo import demo_conditions
from app.services.workflow import FlowError, base_roster
from tests.test_agent_pipeline import setup, wait

NAMES = [f"교과{i}" for i in range(10)]
CHECKS = CheckReport(passed=True, required_violations=0, conditional_violations=0, courses=[])


def cur() -> Curriculum:
    return Curriculum(courses=[Course(name="c", subjects=[
        Subject(id=f"S{i}", name=n, prerequisites=["상속"] if i else [], hours=HourSplit(theory=8, onsite=8))
        for i, n in enumerate(NAMES)])])


def version(low: int, completion="no", journals=()) -> Version:
    r = [p.model_copy(update={"scope": "exclude" if p.id == "nonmajor" else "cover"}) for p in base_roster("game_dev")]
    beginner = PersonaResult(persona_id="beginner", name="타 전공 + 코딩 입문", runs=1, scores={"workload": 2}, avg=2.0,
                             completion=completion, levels={n: ("low" if i < low else "mid") for i, n in enumerate(NAMES)},
                             issues=[{"subject": NAMES[0], "problem": "진도가 빠름", "suggestion": "실습 8시간 추가", "severity": "major"}])
    ok = [PersonaResult(persona_id=x, name=x, runs=1, scores={}, avg=3.5, completion="risk") for x in ("csmajor", "career_change")]
    v = Version(project_id="p", no=1, curriculum=cur(), persona_results=[beginner, *ok], journals=list(journals))
    v.verdict = judge(CHECKS, [], v.persona_results, None, roster=r)
    return v, r


def test_concentrated_failure_is_a_targeted_revision():
    v, r = version(low=3)
    d = diagnose(v, r, demo_conditions())
    assert d["passed"] is False and d["next"] == "revise"
    c = d["causes"][0]
    assert c["kind"] == "subjects" and c["targets"] == ["S0", "S1", "S2"] and "진도가 빠름" in c["feedback"][0]


def test_widespread_failure_needs_condition_change_with_concrete_options():
    v, r = version(low=9)
    d = diagnose(v, r, demo_conditions())
    assert d["next"] == "conditions"
    c = d["causes"][0]
    assert c["kind"] == "capacity"
    pre = next(o for o in c["options"] if o["change"] == "entry_knowledge")
    assert pre["add"] == ["상속"]                         # 막힌 교과의 모르는 선수 지식 → 사전과정 후보


def test_split_completion_across_runs_is_revalidated():
    runs = [{"persona_id": "beginner", "finished": True, "completion": c, "journal": []} for c in ("불가", "위험")]
    v, r = version(low=3, journals=runs)
    assert diagnose(v, r, demo_conditions())["next"] == "revalidate"


def test_passed_version_has_no_second_attempt():
    v, r = version(low=0, completion="risk")
    assert diagnose(v, r, demo_conditions()) == {"passed": True, "causes": [], "next": None,
                                                 "conditions_key": conditions_key(demo_conditions())}


def test_conditions_key_ignores_design_intent():
    c = demo_conditions()
    assert conditions_key(c) == conditions_key(c.model_copy(update={"design_intent": "다른 의도"}))
    assert conditions_key(c) != conditions_key(c.model_copy(update={"entry_knowledge": ["상속"]}))


# ── 2회차 실행 경로 ──

def _failing_student(tb):
    """모든 교과 '하' → 수준·분량 문제(capacity). 입과 준비에 '상속'이 있으면 전부 '중'."""
    def run(message, act):
        act("get_my_profile", why="프로필")
        ready = "상속" in tb.c.entry_knowledge
        for sid in tb.order:
            s = act("view_subject", why="수강", subject_id=sid)
            args = {"subject_id": sid, "understanding": "중" if ready else "하", "workload": "적정"}
            if s["quiz_questions"]:
                act("view_quiz", why="퀴즈", subject_id=sid)
                args["quiz_fit"] = "적절"
            act("write_journal", why="일지", **args)
        act("finish", why="끝", scores={k: 3 if ready else 2 for k in ("difficulty", "workload", "flow", "career", "motivation")},
            completion="위험" if ready else "불가", summary="-")
    return run


def test_capacity_failure_blocks_second_attempt_until_conditions_change(tmp_path):
    wf, pid = setup(tmp_path, Policies(generator=pol.generator_policy, student=_failing_student,
                                       validator=pol.validator_policy))
    assert wait(wf.store, wf.start_generation(pid))["status"] == "done"
    v1 = wf.store.version(pid, 1)
    assert v1.verdict and not v1.verdict.passed and v1.diagnosis["next"] == "conditions"
    with pytest.raises(FlowError, match="3단계 조건을 먼저 바꿔"):
        wf.start_second_attempt(pid, 1, "op")
    p = wf.store.project(pid)
    c = demo_conditions().model_copy(update={"entry_knowledge": ["상속"], "selection": "사전과정 이수"})
    wf.set_conditions(pid, c, [x for x in base_roster("game_dev")], runs=1, threshold=3.1)
    assert p["data"]["conditions"] != wf.store.project(pid)["data"]["conditions"]
    j = wait(wf.store, wf.start_second_attempt(pid, 1, "op"))
    assert j["status"] == "done", j
    v2 = wf.store.version(pid, 2)
    assert v2.verdict.learners.passed, v2.verdict.learners.reasons


def test_revise_route_passes_must_fix_to_generator(tmp_path):
    wf, pid = setup(tmp_path)
    wait(wf.store, wf.start_generation(pid))
    v = wf.store.version(pid, 1)
    target = v.curriculum.courses[0].subjects[2]
    v.diagnosis = {"passed": False, "next": "revise", "conditions_key": "x",
                   "causes": [{"kind": "subjects", "persona": "타 전공 + 코딩 입문", "detail": "…",
                               "targets": [target.id], "target_names": [target.name], "feedback": ["[수료 불가] 진도가 빠름 → 보충"]}]}
    wf.store.save_version(v)
    j = wait(wf.store, wf.start_second_attempt(pid, 1, "op"))
    assert j["status"] == "done", j
    v2 = wf.store.version(pid, 2)
    assert v2.parent == 1 and v2.origin == "revised"
    fixed = next(s for c in v2.curriculum.courses for s in c.subjects if s.id == target.id)
    assert pol.SUPPLEMENT in fixed.topics                    # 시연 정책은 반드시 고칠 교과에 보충을 넣는다


def test_prerequisites_taught_earlier_in_course_are_not_pre_course_candidates():
    """앞 교과에서 가르치는 개념은 사전과정 후보가 아니다 (막혔다면 분량 문제)."""
    v, r = version(low=9)
    v.curriculum.courses[0].subjects[0].concepts_taught = ["상속"]
    for i, s in enumerate(v.curriculum.courses[0].subjects):
        s.week_start = s.week_end = i + 1
    c = diagnose(v, r, demo_conditions())["causes"][0]
    assert next(o for o in c["options"] if o["change"] == "entry_knowledge")["add"] == []
