"""에이전트 파이프라인: 생성 에이전트 도구 · 코드 검증 · 학생 점수 재계산 · 반려 1회 · 수정 모드 · 가져오기.

AI를 부르지 않는다. 시연 정책(policies.DEMO)이 정해진 순서로 도구를 부른다.
"""

import time

from app.agents.agentic import policies as pol
from app.agents.agentic.generator import GeneratorToolbox
from app.agents.agentic.pipeline import Policies
from app.agents.agentic.tracing import Tracer
from app.core import agent_checks as ac
from app.core.models import PersonaSpec
from app.core.verdict import aggregate_learner, learner_weights
from app.demo import _instruct, _intent, demo_conditions
from app.llm import Ledger, MockProvider
from app.services.workflow import Workflow, base_roster
from app.store.db import Store


def wait(store, job, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        j = store.job(job["id"])
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.02)
    raise AssertionError("timeout")


def setup(tmp_path, policies=pol.DEMO):
    store = Store(tmp_path / "t.db")
    ledger = Ledger(tmp_path / "t.db")
    prov = MockProvider({"instruct": _instruct, "intent": _intent}, ledger=ledger)
    wf = Workflow(store, lambda mode: prov, pipeline="agent", policies=policies)
    p = store.create_project(mode="demo", title="t", preset_id="kdt_8")
    wf.use_preset_only(p["id"])
    for r in wf.store.project(p["id"])["data"]["rules"]:
        if r.get("merge_flag") == "missing_suspect":
            wf.decide_rule(p["id"], r["id"], "apply", "op")
    wf.confirm_rules(p["id"], "op")
    wf.set_conditions(p["id"], demo_conditions(), base_roster("game_dev"), runs=1, threshold=3.1)
    return wf, p["id"]


def rules_of_demo(tmp_path):
    wf, pid = setup(tmp_path)
    from app.services.workflow import rules_of
    return rules_of(wf.store.project(pid))


# ── 생성 → 검증 → 판정 (전 구간) ──

def test_agent_generation_end_to_end(tmp_path):
    wf, pid = setup(tmp_path)
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert v.pipeline == "agent" and v.status == "validated"
    subs = [s for c in v.curriculum.courses for s in c.subjects]
    assert v.curriculum.plan and v.curriculum.skill_targets and v.curriculum.proficiency_methods
    assert all(len(s.quiz) >= 3 for s in subs if s.track != "capstone")
    assert sum(s.hours.total for s in subs) == demo_conditions().total_hours
    assert v.agent_checks["pass"], v.agent_checks
    # 학생 4명이 모두 수강 일지를 쓰고, 검증 에이전트가 지적을 남겼다
    assert {p.persona_id for p in v.persona_results} == {"nonmajor", "beginner", "csmajor", "career_change"}
    assert all(len(jr["journal"]) == len(subs) for jr in v.journals)
    assert v.review and v.review.issues
    # 도구 호출마다 이유(why)가 남는다
    tools = [s for s in v.agent_trace if s["kind"] == "tool"]
    assert {"생성 에이전트", "검증 에이전트"} <= {s["agent"] for s in tools}
    assert all(s["why"] for s in tools)
    assert v.verdict is not None and v.verdict.learners.reasons
    assert "가중 평균" in v.verdict.learners.reasons[0]


def test_operator_revision_uses_generator_revise_mode(tmp_path):
    wf, pid = setup(tmp_path)
    wait(wf.store, wf.start_generation(pid))
    j = wait(wf.store, wf.start_revision(pid, 1, [], "C# 진도를 비전공자에게 맞춰 보충 실습을 넣어 주세요", "op"))
    assert j["status"] == "done", j
    v1, v2 = wf.store.version(pid, 1), wf.store.version(pid, 2)
    assert v2.origin == "revised" and v2.parent == 1
    assert any(pol.SUPPLEMENT in s.topics for c in v2.curriculum.courses for s in c.subjects)
    assert any(s["tool"] == "get_persona_feedback" for s in v2.agent_trace if s["kind"] == "tool")
    assert v2.verdict.avg > v1.verdict.avg     # 보충 뒤 비전공 학생 점수가 오른다(시연 정책)


def test_rejection_sends_back_to_generator_once(tmp_path):
    """학생 3명 이상이 같은 교과를 '하'로 보면 자동 반려 → 생성 에이전트가 고친 뒤 다시 검증."""
    def strict_student(tb):
        def run(message, act):
            act("get_my_profile", why="프로필")
            fixed = any(pol.SUPPLEMENT in s["topics"] for s in tb.view)
            hard = tb.order[2]
            for sid in tb.order:
                s = act("view_subject", why="수강", subject_id=sid)
                low = sid == hard and not fixed and tb.p.id != "csmajor"
                args = {"subject_id": sid, "understanding": "하" if low else "중", "workload": "적정"}
                if s["quiz_questions"]:
                    act("view_quiz", why="퀴즈", subject_id=sid)
                    args["quiz_fit"] = "어려움" if low else "적절"
                act("write_journal", why="일지", **args)
                if low:
                    act("report_gap", why="막힘", subject_id=sid, issue="진도가 빠름", reason="기초 없음",
                        severity="높음", suggestion="실습 8시간 추가")
            act("finish", why="끝", scores={k: 4 for k in ("difficulty", "workload", "flow", "career", "motivation")},
                completion="가능", summary="-")
        return run

    wf, pid = setup(tmp_path, Policies(generator=pol.generator_policy, student=strict_student,
                                       validator=pol.validator_policy))
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert len(v.rejections) == 1 and v.round == 2
    assert "이해도 '하'" in v.rejections[0]["reasons"][0]
    hard_id = next(iter(v.rejections[0]["must_fix"]))
    hard = next(s for c in v.curriculum.courses for s in c.subjects if s.id == hard_id)
    assert pol.SUPPLEMENT in hard.topics                      # 반드시 고칠 교과를 고쳤다
    assert len({jr["run"] for jr in v.journals}) == 1 and len(v.journals) == 4   # 마지막 검증의 일지만 남김
    assert not any("이해도 '하'" in w for w in v.verdict.warnings)


def test_import_validates_with_agents(tmp_path, regression_curriculum):
    wf, pid = setup(tmp_path)
    j = wait(wf.store, wf.start_import(pid, regression_curriculum, "x.xlsx", "op"))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert v.pipeline == "agent" and v.persona_results
    # 가져온 편성표는 퀴즈·숙련목표가 없어도 규정 축에 check_coverage를 묻지 않는다
    assert not any("코드 점검" in f.problem for f in v.findings)


# ── 생성 에이전트 도구 ──

def _gen(tmp_path):
    return GeneratorToolbox(demo_conditions(), rules_of_demo(tmp_path))


def test_allocate_hours_is_code_and_keeps_totals(tmp_path):
    g = _gen(tmp_path)
    assert not g.allocate_hours({}, "x")["ok"]
    a = g.add_subject("C# 기초", "common", ["변수를 쓴다", "함수를 만든다"], ["변수", "함수"], "실습 과제", concepts_taught=["변수"])
    b = g.add_subject("Unity 입문", "track", ["씬을 만든다", "스크립트를 붙인다"], ["씬"], "빌드")
    res = g.allocate_hours({a["id"]: 1, b["id"]: 1}, "x")
    assert not res["ok"] and "capstone" in res["error"]          # 프로젝트 최소 비율에는 capstone이 필요
    p = g.add_subject("팀 프로젝트", "capstone", ["게임을 완성한다", "발표한다"], ["협업"], "시연")
    res = g.allocate_hours({a["id"]: 2, b["id"]: 3, p["id"]: 2}, "x")
    assert res["ok"] and res["total"] == 920 and res["project_ratio"] >= 0.3
    weeks = [(s.week_start, s.week_end) for s in g.subs]
    assert weeks[0][0] == 1 and all(w[0] <= w[1] for w in weeks)
    assert g._check("check_hours")["pass"], g._check("check_hours")


def test_check_sequence_and_finish_gate(tmp_path):
    g = _gen(tmp_path)
    g.add_subject("자료구조", "common", ["트리를 구현한다", "정렬한다"], ["트리"], "과제", prerequisites=["재귀"])
    seq = g._check("check_sequence")
    assert not seq["pass"] and "재귀" in seq["issues"][0]["message"]
    res = g.finish("요약")
    assert not res["ok"] and res["fails"]
    assert not g.finished


def test_write_quiz_validates_and_spreads_answers(tmp_path):
    g = _gen(tmp_path)
    sid = g.add_subject("C# 기초", "common", ["a", "b"], ["변수"], "과제")["id"]
    g.set_skill_targets([{"id": "K1", "text": "변수", "subject_ids": [sid]}])
    bad = g.write_quiz(sid, [{"question": "q", "choices": ["a", "a", "b", "c"], "answer": 1, "skill_target_ids": ["K9"]}])
    assert not bad["ok"] and "K9" in bad["error"]
    qs = [{"question": f"q{n}", "choices": ["정답", "x", "y", "z"], "answer": 1, "skill_target_ids": ["K1"]} for n in range(4)]
    assert g.write_quiz(sid, qs)["ok"]
    quiz = g.subject(sid).quiz
    assert len({q.answer for q in quiz}) > 1 and all(q.choices[q.answer - 1] == "정답" for q in quiz)
    g.update_subject(sid, {"topics": ["변수", "배열"]}, "내용 추가")
    assert not g._check("check_coverage")["pass"]                # 내용을 바꾸면 퀴즈를 다시 써야 한다


def test_locked_subject_cannot_change(tmp_path):
    from app.core.models import Course, Curriculum, Subject
    parent = Curriculum(courses=[Course(name="c", subjects=[Subject(id="s1", name="C# 기초"), Subject(id="s2", name="Unity")])])
    g = GeneratorToolbox(demo_conditions(), rules_of_demo(tmp_path), parent=parent, locks=["C# 기초"])
    assert not g.update_subject("s1", {"topics": ["x"]}, "r")["ok"]
    assert not g.remove_subject("s1", "r")["ok"]
    assert g.update_subject("s2", {"topics": ["x"]}, "r")["ok"]


# ── 학생 점수 (코드) ──

def test_learner_score_recomputed_from_journal():
    """Content_Agent 첫 실험: 일지 대부분 '하'인데 스스로 4점 → 일지로 다시 계산하면 낮아지고 수료 불가."""
    journal = [{"title": f"t{i}", "understanding": "하" if i < 7 else "중", "blocked_reason": "어려움"} for i in range(8)]
    run = {"finished": True, "scores": dict.fromkeys(("difficulty", "workload", "flow", "career", "motivation"), 4),
           "completion": "가능", "journal": journal, "gaps": [], "fidelity": {"excluded": False}, "summary": "-"}
    r = aggregate_learner("p4", "학생 4", [run])
    assert r.avg == (4 + (7 * 1 + 3) / 8) / 2
    assert r.completion == "no" and r.levels["t0"] == "low"
    assert aggregate_learner("p4", "학생 4", [{**run, "fidelity": {"excluded": True}}]) is None


def test_learner_weights_follow_non_major_ratio():
    w = learner_weights({"a": "major", "b": "major", "c": "non_major", "d": "non_major"}, 60)
    assert round(w["c"], 2) == 0.3 and round(w["a"], 2) == 0.2


def test_fidelity_flags_impossible_understanding(tmp_path):
    from app.agents.agentic.learner import LearnerToolbox
    from app.core.models import Course, Curriculum, Subject
    cur = Curriculum(courses=[Course(name="c", subjects=[Subject(id="s1", name="자료구조", prerequisites=["재귀"])])])
    p = PersonaSpec(id="n", name="n", profile="p", knows=[], doesnt_know=["프로그래밍"])
    tb = LearnerToolbox(cur, demo_conditions(), p)
    assert tb.check_prerequisites("s1")["i_dont_know"] == ["재귀"]
    tb.write_journal("s1", "상", workload="적정")
    assert tb.fidelity()["excluded"]


def test_workload_and_understanding_range_are_computed_from_new_concepts():
    from app.agents.agentic.learner import LearnerToolbox
    from app.core.models import Course, Curriculum, HourSplit, Subject
    subs = [Subject(id="s1", name="기초", concepts_taught=["a", "b", "c"], hours=HourSplit(practice=32)),
            Subject(id="s2", name="심화", concepts_taught=["d", "e", "f", "g"], prerequisites=["x"], hours=HourSplit(practice=32)),
            Subject(id="s3", name="응용", concepts_taught=["i", "j", "k", "l"], hours=HourSplit(practice=32)),
            Subject(id="s4", name="팀 프로젝트", concepts_taught=["h"], hours=HourSplit(project=80))]
    cur = Curriculum(courses=[Course(name="c", subjects=subs)])
    p = PersonaSpec(id="n", name="n", profile="p", review_hours=2, concept_hours=3)
    tb = LearnerToolbox(cur, demo_conditions(), p)
    # 32h = 4일 → 가능 복습 8h
    r = tb.write_journal("s1", "중", ["a"])                                               # 1/3 → 적음, 상만
    assert not r["ok"] and r["calc"]["allowed_understanding"] == ["상"]
    assert tb.write_journal("s1", "상", ["a"])["workload"]["workload"] == "적음"
    r = tb.write_journal("s1", "상", ["a", "b"])["workload"]                             # 6h ≤ 8h → 적정, 상·중
    assert r["workload"] == "적정" and r["allowed_understanding"] == ["상", "중"]
    r = tb.write_journal("s2", "하", ["d", "e"])["workload"]                             # 6h + 선수 x 4h = 10h, 모르는 선수 → 중·하
    assert r["workload"] == "많음" and r["prereq_gaps"] == ["x"] and r["allowed_understanding"] == ["중", "하"]
    r = tb.write_journal("s3", "중", ["i", "j", "k"])["workload"]                        # 9h / 8h = 1.13배 → 중
    assert r["workload"] == "많음" and r["allowed_understanding"] == ["중"]
    r = tb.write_journal("s3", "중", ["i", "j", "k", "l"])                               # 12h / 8h = 1.5배 → 아직 중
    assert r["ok"] and r["workload"]["allowed_understanding"] == ["중"]
    p.concept_hours = 4                                                                   # 16h / 8h = 2배 → 하
    assert tb.write_journal("s3", "하", ["i", "j", "k", "l"])["workload"]["allowed_understanding"] == ["하"]
    r = tb.write_journal("s4", "중", ["h"])["workload"]                                  # 프로젝트형 → 중
    assert r["workload"] == "적정" and r["allowed_understanding"] == ["중"]
    assert not tb.write_journal("s1", "중", ["없는개념"])["ok"]
    assert not tb.write_journal("s1", "중")["ok"]                                        # 학습량 근거가 없으면 거부


def test_concept_hours_default_depends_on_basics():
    from app.agents.agentic.learner import concept_hours
    assert concept_hours(PersonaSpec(id="a", name="a", profile="p", knows=[], doesnt_know=["프로그래밍"])) == 4
    assert concept_hours(PersonaSpec(id="b", name="b", profile="p", knows=["파이썬"])) == 3
    assert concept_hours(PersonaSpec(id="c", name="c", profile="운영자가 추가한 학생")) == 3       # 카드가 비어 있으면 기본값
    assert concept_hours(PersonaSpec(id="d", name="d", profile="p", concept_hours=2)) == 2      # 카드 값이 우선


def test_agent_checks_week_load_and_balance(tmp_path):
    wf, pid = setup(tmp_path)
    wait(wf.store, wf.start_generation(pid))
    v = wf.store.version(pid, 1)
    res = ac.run_all(v.curriculum, demo_conditions(), rules_of_demo(tmp_path))
    assert res["results"]["check_week_load"]["weeks"] and "subjects" in res["results"]["check_balance"]


def test_tracer_is_noop_without_key(monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    t = Tracer.root("x", {})
    assert t.run is None
    t.child("y").log("z", "tool", {}, {})
    t.end({})
