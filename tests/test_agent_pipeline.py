"""에이전트 파이프라인: 생성 에이전트 도구 · 코드 검증 · 학생 점수 재계산 · 반려 1회 · 수정 모드 · 가져오기.

AI를 부르지 않는다. 시연 정책(policies.DEMO)이 정해진 순서로 도구를 부른다.
"""

import time

from app import config
from app.agents.agentic import policies as pol
from app.agents.agentic.generator import GeneratorToolbox
from app.agents.agentic.pipeline import Policies, draft_snapshot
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
    wf.set_conditions(p["id"], demo_conditions(), base_roster("game_dev"), runs=1, threshold=3.0)
    return wf, p["id"]


def rules_of_demo(tmp_path):
    wf, pid = setup(tmp_path)
    from app.services.workflow import rules_of
    return rules_of(wf.store.project(pid))


# ── 생성 → 검증 → 판정 (전 구간) ──

def test_agent_generation_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "VALIDATOR_AGENT", True)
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
    # 평가 지표용 반려 당시 초안: 고친 교과만 지문이 바뀐다
    before = {d["id"]: d["sig"] for d in v.rejections[0]["draft"]}
    after = {d["id"]: d["sig"] for d in draft_snapshot(v.curriculum)}
    assert before[hard_id] != after[hard_id]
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


def test_imported_schedule_marks_generator_only_fields_as_no_info(regression_curriculum):
    """가져온 편성표: 계획·숙련목표·퀴즈·보충 방법이 비어도 FAIL이 아니라 N/A, 검증 에이전트의 '정보 없음'은 치명적이 될 수 없다."""
    from app.agents.agentic.validator import ValidatorToolbox

    cur, c = regression_curriculum, demo_conditions()
    gen_only = set(ac.GENERATOR_ONLY)
    native = ac.run_all(cur, c, [])["results"]["check_coverage"]["issues"]
    imported = ac.run_all(cur, c, [], imported=True)["results"]["check_coverage"]["issues"]
    assert any(i["level"] == "FAIL" and i["code"] in gen_only for i in native)
    assert not any(i["level"] == "FAIL" and i["code"] in gen_only for i in imported)
    assert any(i["level"] == "N/A" for i in imported)

    tb = ValidatorToolbox(cur, c, [], [], ac.run_all(cur, c, [], imported=True), imported=True)
    crit = tb.get_criteria()
    assert "숙련목표" in crit["not_in_source"] and "criteria_note" in crit
    tb.report_issue("정보 없음", "평가 방법이 없음", "치명적", "평가 방법 기재", "x")
    assert tb.issues[-1]["severity"] != "critical" and not tb.blocking()
    assert "not_in_source" not in ValidatorToolbox(cur, c, [], [], {"results": {}}).get_criteria()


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
    assert not g.set_skill_targets([{"id": "K1", "text": "변수", "subject_ids": [sid]}])["ok"]   # keywords 필수
    g.set_skill_targets([{"id": "K1", "text": "변수", "subject_ids": [sid], "keywords": ["변수", "자료형"]}])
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
    from app.agents.agentic import tracing
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert tracing.status() == "꺼짐 (LANGSMITH_API_KEY 없음)"          # 앱 시작 로그에 꺼진 이유가 나온다


# ── 반려 기준을 판정과 맞춤 ──

def _scored_student(before: int, after: int, who=("nonmajor", "beginner", "career_change")):
    """보충(SUPPLEMENT) 전후로 who(비전공 학생) 점수가 before → after. 전공자는 늘 4점·이해도 '상'."""
    def make(tb):
        def run(message, act):
            act("get_my_profile", why="프로필")
            fixed = any(pol.SUPPLEMENT in s["topics"] for s in tb.view)
            score = ((after if fixed else before) if tb.p.id in who else 4)
            level = "하" if score <= 2 else "중" if score == 3 else "상"
            for sid in tb.order:
                s = act("view_subject", why="수강", subject_id=sid)
                args = {"subject_id": sid, "understanding": level, "workload": "적정"}
                if s["quiz_questions"]:
                    act("view_quiz", why="퀴즈", subject_id=sid)
                    args["quiz_fit"] = "적절"
                act("write_journal", why="일지", **args)
                if level == "하" and sid == tb.order[2]:
                    act("report_gap", why="막힘", subject_id=sid, issue="진도가 빠름", reason="기초 없음",
                        severity="중간", suggestion="실습 8시간 추가")
            act("finish", why="끝", scores={k: score for k in ("difficulty", "workload", "flow", "career", "motivation")},
                completion="가능", summary="-")
        return run
    return make


def test_rejection_when_covered_learner_cannot_complete(tmp_path):
    """커버 대상이 수료 불가면 반려 → 고친 뒤 커버 대상 전원 수료 가능이면 합격 (판정과 같은 기준)."""
    wf, pid = setup(tmp_path, Policies(generator=pol.generator_policy, student=_scored_student(2, 4),
                                       validator=pol.validator_policy))
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert len(v.rejections) == 1 and v.rejections[0]["reasons"][0].startswith("커버 대상 수료 불가")
    assert v.rejections[0]["must_fix"]
    assert v.verdict.learners.passed, v.verdict.learners.reasons
    assert v.verdict.coverage["uncovered"] == [] and len(v.verdict.coverage["covered"]) >= 3   # 전부 "상"인 완전 비전공자는 충실도에서 빠질 수 있음
    assert not any("더 나은 편성표" in n for n in v.operator_review)


def test_worse_revision_after_rejection_is_not_kept(tmp_path):
    """반려 뒤 수정본이 더 나쁘면 더 나은(반려 전) 편성표·검증 결과를 쓴다."""
    wf, pid = setup(tmp_path, Policies(generator=pol.generator_policy, student=_scored_student(2, 1),
                                       validator=pol.validator_policy))
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert len(v.rejections) == 1                                   # 최대 1회 (agent-pipeline 기준)
    assert not any(pol.SUPPLEMENT in s.topics for c in v.curriculum.courses for s in c.subjects)
    assert v.verdict.avg == 2.7 and any("더 나은 편성표" in n for n in v.operator_review)
    assert not v.verdict.learners.passed


def test_must_fix_prefers_subjects_most_weighted_learners_find_hard():
    """회귀(K-뉴딜 실측): 전공자 1명(가중치 0.4)이 '하'로 본 교과가 비전공자 3명(합 0.6)이 '하'로 본 교과보다 먼저 뽑히던 문제.
    (지금은 수료 불가 커버 대상들이 '하'로 본 교과를 고른다)"""
    from app.agents.agentic.pipeline import AgentInputs, Pipeline, Validation
    from app.core.models import Course, Curriculum, HourSplit, PersonaResult, Subject

    names = ["A", "B", "C", "D", "E"]
    cur = Curriculum(courses=[Course(name="c", subjects=[Subject(id=f"S{i}", name=n, hours=HourSplit(theory=8, onsite=8))
                                                         for i, n in enumerate(names)])])

    def person(pid, avg, low):
        return PersonaResult(persona_id=pid, name=pid, runs=1, scores={}, avg=avg, completion="no",
                             levels={n: ("low" if n in low else "mid") for n in names})

    personas = [person("cs", 3.0, {"A", "B", "C"}), person("n1", 2.0, {"D", "E"}),
                person("n2", 2.0, {"D", "E"}), person("n3", 2.0, {"E"})]
    weights = learner_weights({"cs": "major", "n1": "non_major", "n2": "non_major", "n3": "non_major"}, 60)
    pipe = Pipeline.__new__(Pipeline)
    pipe.inp = AgentInputs(conditions=demo_conditions(), rules=[], roster=[], threshold=3.0)
    v = Validation(check_report={}, personas=personas, insufficient=[], weights=weights, review=None,
                   journals=[], blocking_review=[])
    _, must_fix, reasons = pipe._reject_items(cur, v)
    assert reasons[0].startswith("커버 대상 수료 불가")
    assert next(iter(must_fix)) == "S4"                 # E: 비전공자 3명(합 0.6)이 전공자 1명 교과(0.4)보다 먼저
    assert len(must_fix) == 3                          # 최대 3개


# ── 모집·관리 운영 계획 ──

def test_entry_knowledge_moves_into_learner_profile(tmp_path):
    """입과 준비(사전과정)로 모두가 갖추는 지식은 학생의 '아는 것'이 되고, 선수 지식 확인·충실도도 그 기준을 쓴다."""
    from app.agents.agentic.learner import LearnerToolbox
    from app.core.models import Course, Curriculum, HourSplit, Subject

    nonmajor = next(p for p in base_roster("game_dev") if p.id == "nonmajor")
    cur = Curriculum(courses=[Course(name="c", subjects=[
        Subject(id="S1", name="C# 기초", prerequisites=["변수", "함수"], hours=HourSplit(theory=8, onsite=8))])])
    plain = LearnerToolbox(cur, demo_conditions(), nonmajor)
    assert plain.prereq_facts("S1")["i_dont_know"] == ["변수", "함수"]

    c = demo_conditions().model_copy(update={"entry_knowledge": ["변수", "함수 기초"], "selection": "사전과정 20시간 이수",
                                             "support_plan": "주 2회 보충반"})
    tb = LearnerToolbox(cur, c, nonmajor)
    assert tb.prereq_facts("S1")["i_dont_know"] == []
    prof = tb.get_my_profile()
    assert "변수" in prof["knows"] and "변수" not in prof["doesnt_know"]
    assert prof["how_i_got_in"]["selection"] == "사전과정 20시간 이수"
    assert tb.view_course()["learning_support"] == "주 2회 보충반"
    assert nonmajor.knows == []                                   # 원본 페르소나는 그대로


def test_validator_sees_operation_plan_and_can_cite_it():
    from app.agents.agentic.validator import ValidatorToolbox
    from app.core.models import Course, Curriculum, HourSplit, Subject

    cur = Curriculum(courses=[Course(name="c", subjects=[Subject(id="S1", name="C# 기초", hours=HourSplit(theory=8, onsite=8))])])
    crit = [{"item": "참여자 모집 및 선발, 관리 체계", "points": 15}]
    report = {"results": {}}
    bare = ValidatorToolbox(cur, demo_conditions(), [], crit, report)
    assert "없음" in bare.get_criteria()["operation_plan"]

    c = demo_conditions().model_copy(update={"selection": "기초 진단평가 후 수준별 분반", "support_plan": "튜터 1명당 8명 배정"})
    tb = ValidatorToolbox(cur, c, [], crit, report)
    assert tb.get_criteria()["operation_plan"]["support_plan"] == "튜터 1명당 8명 배정"
    r = tb.score_item("C1", 12, "튜터 1명당 8명 배정", "관리 체계 구체적")
    assert r["ok"] and r["quote_matched"]


def test_check_sequence_counts_entry_knowledge():
    from app.core.models import Conditions, Course, Curriculum, HourSplit, Subject

    cur = Curriculum(courses=[Course(name="c", subjects=[
        Subject(id="S1", name="C# 기초", prerequisites=["변수"], hours=HourSplit(theory=8, onsite=8))])])
    c = Conditions(total_hours=8, months=1)
    assert not ac.check_sequence(cur)["pass"]
    assert ac.run_all(cur, c.model_copy(update={"entry_knowledge": ["변수"]}), [])["results"]["check_sequence"]["pass"]


def test_validator_agent_off_skips_review(tmp_path, monkeypatch):
    """검증 에이전트를 끄면 review 없이 학생·코드 점검만으로 판정까지 간다."""
    monkeypatch.setattr(config, "VALIDATOR_AGENT", False)
    wf, pid = setup(tmp_path)
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert v.status == "validated"
    assert v.review is None
    assert v.persona_results and v.verdict


class _FakeRun:
    """LangSmith RunTree 대역: 보낸 기록을 트리로 모은다."""

    def __init__(self, name, run_type="chain", inputs=None, **kw):
        self.name, self.run_type, self.children, self.ended, self.usage = name, run_type, [], False, None
        self.error, self.id, self.trace_id, self.feedback = None, name, "trace", {}
        self.client = self

    def create_feedback(self, run_id, key, score=None, trace_id=None, **kw):
        self.feedback[key] = score

    def post(self):
        pass

    def patch(self):
        pass

    def create_child(self, name, run_type="chain", inputs=None, **kw):
        c = _FakeRun(name, run_type)
        self.children.append(c)
        return c

    def set(self, usage_metadata=None, **kw):
        self.usage = usage_metadata

    def end(self, outputs=None, error=None):
        self.ended, self.error = True, error


def test_langsmith_trace_tree(tmp_path, monkeypatch):
    """작업 하나 = 트레이스 하나: ① 생성 → ③ 검토 1회차 → ④ 반려 → ① 수정 → ③ 2회차 → ⑤ 마무리. 모든 기록이 닫힌다."""
    from app.agents.agentic import tracing

    roots = []

    class Root(_FakeRun):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            roots.append(self)

    monkeypatch.setattr(tracing, "RunTree", Root)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "test")
    wf, pid = setup(tmp_path, Policies(generator=pol.generator_policy, student=_scored_student(2, 4),
                                       validator=pol.validator_policy))
    assert wait(wf.store, wf.start_generation(pid))["status"] == "done"
    assert len(roots) == 1 and roots[0].name.startswith("생성 작업")
    top = [c.name for c in roots[0].children]
    assert top[:5] == ["① 생성 에이전트", "③ 검토 1회차", "④ 반려 1회", "① 생성 에이전트 · 반려 뒤 수정", "③ 검토 2회차"]
    assert "⑤ 판정 (코드)" in top and "⑤ 수정 지시 정리" in top
    review = roots[0].children[1]
    assert any(c.name.startswith("학생 에이전트") for c in review.children)

    def walk(r):
        yield r
        for c in r.children:
            yield from walk(c)

    runs = list(walk(roots[0]))
    assert all(r.ended for r in runs), [r.name for r in runs if not r.ended]
    assert any(r.usage and "total_cost" in r.usage for r in runs)          # 에이전트 비용이 LangSmith로 감
    root = _FakeRun("r")
    tracing.Tracer(root).log("write_journal", "tool", {}, {"ok": False}, error="퀴즈를 먼저 보세요")
    assert root.children[0].error == "퀴즈를 먼저 보세요"                   # 실패한 도구는 LangSmith에 오류로 표시
    for _ in range(100):                                                    # 점수는 작업이 끝난 뒤 붙는다
        if roots[0].feedback:
            break
        time.sleep(0.02)
    fb = roots[0].feedback
    assert fb["성공"] in (0.0, 1.0) and fb["반려"] == 1.0 and fb["완전성"] == 1.0
    assert "학생 형식 오류율" in fb and "생성 반복률" in fb and fb["비용($)"] >= 0
    assert not wf.traces                                                    # 보낸 뒤 지움


# ── 판정 미통과면 1회 고친다 (2026-12-11) ──
def _cur3():
    from app.core.models import Course, Curriculum, HourSplit, Subject

    return Curriculum(courses=[Course(name="c", subjects=[
        Subject(id="S1", name="파이썬", topics=["문법"], concepts_taught=["파이썬"], hours=HourSplit(theory=8, onsite=8)),
        Subject(id="S2", name="머신러닝", prerequisites=["파이썬"], concepts_taught=["머신러닝"], hours=HourSplit(theory=8, onsite=8)),
        Subject(id="S3", name="배포", prerequisites=["Docker"], hours=HourSplit(theory=8, onsite=8))])])


def test_learner_axis_fail_rejects_even_when_practitioner_first():
    """판정 미통과면 1회 고친다: 현업 우선(비전공자 비율 낮음)이어도 학생 가중 평균이 기준 미만이면 반려."""
    from app.agents.agentic.pipeline import AgentInputs, Pipeline, Validation
    from app.core.models import PersonaResult

    cur = _cur3()
    c = demo_conditions().model_copy(update={"non_major_ratio": 30})
    persona = PersonaResult(persona_id="n1", name="n1", runs=1, scores={}, avg=2.5, completion="risk",
                            levels={"파이썬": "low", "머신러닝": "mid", "배포": "low"}, issues=[])
    pipe = Pipeline.__new__(Pipeline)
    pipe.inp = AgentInputs(conditions=c, rules=[], roster=[], threshold=3.1, practitioner=True)
    v = Validation(check_report={}, personas=[persona], insufficient=[], weights={"n1": 1.0}, review=None,
                   journals=[], blocking_review=[])
    _, must_fix, reasons = pipe._reject_items(cur, v)
    assert reasons[0].startswith("학습자 축 미달") and set(must_fix) == {"S1", "S3"}
    v.personas = [persona.model_copy(update={"avg": 3.5})]
    assert pipe._reject_items(cur, v)[2] == []                 # 기준 이상이면 현업 우선 그대로 (학생 사유 반려 없음)


def test_outside_edit_after_rejection_needs_reason(tmp_path):
    """반려 뒤 '반드시 고칠 교과'가 아닌 교과를 고치려면 이유(15자 이상)를 적어야 하고, 따로 모아 운영자에게 보인다."""
    gen = _gen(tmp_path)
    gen.add_subject("파이썬", "common", ["코드를 작성한다", "디버깅한다"], ["문법", "함수"], "실습")
    gen.add_subject("배포", "track", ["API를 배포한다", "로그를 본다"], ["FastAPI", "Docker"], "실습")
    gen.reject([], {"S01": "학생 이해도 '하'"})
    assert gen.update_subject("S01", {"topics": ["문법", "함수", "예외"]}, "학생 지적 반영")["ok"]
    r = gen.update_subject("S02", {"topics": ["FastAPI"]}, "조정")
    assert not r["ok"] and "반드시 고칠 교과" in r["error"]
    assert gen.update_subject("S02", {"topics": ["FastAPI"]}, "S01에 예외 처리를 넣느라 S02 범위를 줄임")["ok"]
    assert [e["subject_id"] for e in gen.outside_edits] == ["S02"]


def test_trend_items_need_decisions_and_reflection_is_checked(tmp_path):
    """채용 시장 항목마다 반영 여부를 정해야 교과를 쓸 수 있고, '반영'은 그 교과에 실제로 있어야 finish를 통과한다."""
    gen = GeneratorToolbox(demo_conditions(), rules_of_demo(tmp_path),
                           market={"available": True, "decision_items": ["Agent System", "CUDA"]})
    r = gen.add_subject("파이썬", "common", ["코드를 작성한다", "디버깅한다"], ["문법", "함수"], "실습")
    assert not r["ok"] and "decide_trends" in r["error"]
    r = gen.set_plan("설계", ["목표"])                                   # 계획도 결정 뒤에만
    assert not r["ok"] and "decide_trends" in r["error"]
    assert not gen.decide_trends([{"item": "CUDA", "decision": "빼기", "reason": "신입 과정에 과함"}])["ok"]
    assert gen.decide_trends([{"item": "CUDA", "decision": "반영 안 함", "reason": "350시간 신입 과정에 과함"}])["remaining"] == ["Agent System"]
    gen.decide_trends([{"item": "Agent System", "decision": "반영", "reason": "공고 우대사항 상위", "subject_ids": ["S01"],
                        "written_as": "에이전트"}])
    assert gen.add_subject("파이썬", "common", ["코드를 작성한다", "디버깅한다"], ["문법", "함수"], "실습")["ok"]
    issues = gen.report()["results"]["check_trends"]["issues"]
    assert [i["code"] for i in issues] == ["trend_reflect"]           # S01에 '에이전트'가 아직 없음
    gen.update_subject("S01", {"topics": ["문법", "함수", "에이전트 도구 호출"]}, "동향 반영")
    assert gen.report()["results"]["check_trends"]["pass"]
    assert [d["item"] for d in gen.cur.plan.trend_decisions] == ["CUDA", "Agent System"]
    gen.set_plan("설계", ["목표"])
    assert len(gen.cur.plan.trend_decisions) == 2                       # set_plan을 다시 불러도 결정은 남는다
