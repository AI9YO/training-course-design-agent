"""현업 에이전트 모드(agent_practitioner): 현업 검토 · 치명적 지적 반려 · 근거 대조 · 비전공자 비율별 우선순위.

기존 agent 모드는 test_agent_pipeline.py가 그대로 확인한다. AI를 부르지 않는다(시연 정책).
"""

from app.agents.agentic import policies as pol
from app.agents.agentic.pipeline import Policies
from app.agents.agentic.practitioner import VIEWPOINTS
from app.core.models import CheckReport, PersonaResult
from app.core.verdict import judge
from app.demo import _instruct, _intent, demo_conditions
from app.llm import Ledger, MockProvider
from app.services.workflow import Workflow, base_roster
from app.store.db import Store
from tests.test_agent_pipeline import wait


def setup(tmp_path, policies=pol.DEMO, non_major_ratio=60, pipeline="agent_practitioner"):
    store = Store(tmp_path / "t.db")
    prov = MockProvider({"instruct": _instruct, "intent": _intent}, ledger=Ledger(tmp_path / "t.db"))
    wf = Workflow(store, lambda mode: prov, pipeline=pipeline, policies=policies)
    p = store.create_project(mode="demo", title="t", preset_id="kdt_8")
    wf.use_preset_only(p["id"])
    for r in wf.store.project(p["id"])["data"]["rules"]:
        if r.get("merge_flag") == "missing_suspect":
            wf.decide_rule(p["id"], r["id"], "apply", "op")
    wf.confirm_rules(p["id"], "op")
    c = demo_conditions().model_copy(update={"non_major_ratio": non_major_ratio})
    wf.set_conditions(p["id"], c, base_roster("game_dev"), runs=1, threshold=3.1)
    return wf, p["id"]


def generate(wf, pid):
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    return wf.store.version(pid, 1)


def critical_practitioner(quote_ok=True):
    """보충 실습이 없으면 필수 기준(F1) 미충족 1건. quote_ok=False면 편성표에 없는 문구를 인용."""
    def factory(tb):
        def run(message, act):
            act("get_brief", why="직무 확인")
            subs = act("view_course", why="구성 확인")["subjects"]
            fixed = any(pol.SUPPLEMENT in s["topics"] for s in tb.view)
            target = subs[2]
            if not fixed:
                act("report_issue", why="핵심 실무 누락", criterion="F1", subject_id=target["id"],
                    problem="배포·운영 실습이 없음", suggestion="실습 8시간 추가",
                    quote=target["title"] if quote_ok else "편성표에 없는 문구입니다")
            bad = {i["kind"] for i in tb.blocking()}
            act("finish", why="끝", overall="-", verdicts={v: ("미충족" if v in bad else "통과") for v in VIEWPOINTS})
        return run
    return factory


def strict_student(tb):
    """비전공·입문 학생이 세 번째 교과를 '하'로 보고 비전공자는 수료 불가. 그 교과에 보충 실습이 생기면 풀린다."""
    def run(message, act):
        act("get_my_profile", why="프로필")
        hard = tb.order[2]
        fixed = any(pol.SUPPLEMENT in s["topics"] for s in tb.view if s["id"] == hard)
        for sid in tb.order:
            s = act("view_subject", why="수강", subject_id=sid)
            low = sid == hard and not fixed and tb.p.id != "csmajor"
            args = {"subject_id": sid, "understanding": "하" if low else "중", "workload": "적정"}
            if s["quiz_questions"]:
                act("view_quiz", why="퀴즈", subject_id=sid)
                args["quiz_fit"] = "어려움" if low else "적절"
            act("write_journal", why="일지", **args)
        act("finish", why="끝", scores={k: 4 for k in ("difficulty", "workload", "flow", "career", "motivation")},
            completion="불가" if tb.p.id == "nonmajor" and not fixed else "가능", summary="-")
    return run


def test_practitioner_mode_end_to_end(tmp_path):
    v = generate(*setup(tmp_path))
    assert v.pipeline == "agent_practitioner" and v.status == "validated"
    assert v.practitioner and v.practitioner["verdicts"] and v.practitioner["issues"]
    assert any(f.source == "practitioner" for f in v.findings)
    assert "현업 에이전트" in {s["agent"] for s in v.agent_trace if s["kind"] == "tool"}
    assert len(v.rejections) == 1                              # 필수 기준(F1) 미충족 → 반려 1회
    assert any("현업 필수 기준 미충족" in r and "F1" in r for r in v.rejections[0]["reasons"])


def test_agent_mode_has_no_practitioner(tmp_path):
    v = generate(*setup(tmp_path, pipeline="agent"))
    assert v.pipeline == "agent" and v.practitioner is None
    assert "현업 에이전트" not in {s["agent"] for s in v.agent_trace}


def test_practitioner_critical_rejects_once(tmp_path):
    v = generate(*setup(tmp_path, Policies(generator=pol.generator_policy, student=pol.student_policy,
                                           validator=pol.validator_policy, practitioner=critical_practitioner())))
    assert len(v.rejections) == 1
    assert any("현업 필수 기준 미충족" in r for r in v.rejections[0]["reasons"])
    assert v.practitioner["verdicts"]["빠진 실무 흐름"] == "통과"   # 고친 뒤 다시 검토한 결과


def test_unmatched_quote_is_not_a_rejection_reason(tmp_path):
    """근거 문구가 편성표에 없으면 필수 기준 지적이어도 반려 사유가 아니다 (운영자 참고로만 남음)."""
    v = generate(*setup(tmp_path, Policies(generator=pol.generator_policy, student=pol.student_policy,
                                           validator=pol.validator_policy,
                                           practitioner=critical_practitioner(quote_ok=False))))
    assert v.rejections == []
    assert v.practitioner["issues"][0]["severity"] == "minor" and v.practitioner["rejects"] is False


def test_low_non_major_ratio_does_not_reject_on_students(tmp_path):
    """비전공자 60%(< 80%): 학생 사유로는 반려하지 않고 경고로 남기며, 비전공자 수료 불가는 불합격이 아니다."""
    v = generate(*setup(tmp_path, Policies(generator=pol.generator_policy, student=strict_student,
                                           validator=pol.validator_policy, practitioner=pol.practitioner_policy)))
    assert not any("수료 불가" in r or "이해도" in r for x in v.rejections for r in x["reasons"])
    assert any("현업 우선이라 반려하지 않음" in n for n in v.operator_review)
    assert v.verdict.learners.passed
    assert any("수료 불가" in w and "현업 우선" in w for w in v.verdict.warnings)


def test_high_non_major_ratio_rejects_on_students(tmp_path):
    """비전공자 85%(≥ 80%): 학생 사유로 반려한다 (기존 규칙)."""
    v = generate(*setup(tmp_path, Policies(generator=pol.generator_policy, student=strict_student,
                                           validator=pol.validator_policy, practitioner=pol.practitioner_policy),
                        non_major_ratio=85))
    assert len(v.rejections) == 1 and "수료 불가" in v.rejections[0]["reasons"][0]


def test_student_reject_option_rejects_on_students_under_practitioner_priority(tmp_path):
    """비전공자 60%여도 student_reject를 켜면 학생 사유를 현업 지적과 같은 1회 라운드로 반려한다."""
    wf, pid = setup(tmp_path, Policies(generator=pol.generator_policy, student=strict_student,
                                       validator=pol.validator_policy, practitioner=pol.practitioner_policy))
    wf.store.update_project(pid, data={**wf.store.project(pid)["data"], "student_reject": True})
    v = generate(wf, pid)
    assert len(v.rejections) == 1
    reasons = v.rejections[0]["reasons"]
    assert any("수료 불가" in r for r in reasons) and any("현업 필수 기준 미충족" in r for r in reasons)
    assert not any("현업 우선이라 반려하지 않음" in n for n in v.operator_review)


def test_judge_soft_completion():
    p = PersonaResult(persona_id="nonmajor", name="비전공", avg=3.5, scores={}, completion="no", levels={}, blockers=[],
                      issues=[], spread=0, runs=1)
    empty = CheckReport(passed=True, required_violations=0, conditional_violations=0, courses=[])
    assert not judge(empty, [], [p], None).learners.passed
    soft = judge(empty, [], [p], None, soft_completion=["비전공"])
    assert soft.learners.passed and any("현업 우선" in w for w in soft.warnings)
