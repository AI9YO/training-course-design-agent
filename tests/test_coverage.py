"""학습자 축 = 커버 대상 전원 수료 가능 + (가중) 평균 ≥ 기준(기본 3.0) (docs/설계_커버리지_판정.md).

AI를 부르지 않는다.
"""

from app.agents.agentic.generator import GeneratorToolbox
from app.agents.agentic.pipeline import _borderline_runs
from app.core.models import CheckReport, Conditions, PersonaResult, PersonaSpec
from app.core.preflight import coverage_checks
from app.core.verdict import judge
from app.demo import demo_conditions
from app.services.workflow import base_roster, hydrate_persona, roster_of

CHECKS = CheckReport(passed=True, required_violations=0, conditional_violations=0, courses=[])


def roster(**scopes) -> list[PersonaSpec]:
    return [p.model_copy(update={"scope": scopes.get(p.id, "cover")}) for p in base_roster("game_dev")]


def result(pid: str, completion: str, avg: float = 3.0) -> PersonaResult:
    return PersonaResult(persona_id=pid, name=pid, runs=1, scores={}, avg=avg, completion=completion)


def learners(personas, r, threshold=3.0):
    return judge(CHECKS, [], personas, None, threshold, roster=r)


# ── 판정 ──

def test_all_covered_can_complete_and_average_at_threshold_passes():
    vd = learners([result("csmajor", "ok", 3.4), result("career_change", "risk", 3.0), result("beginner", "risk", 2.9)],
                  roster(nonmajor="exclude"))
    assert vd.learners.passed and vd.passed
    assert vd.coverage["uncovered"] == [] and vd.coverage["weakest"] == "타 전공 + 코딩 입문"
    assert vd.coverage["excluded"] == ["완전 비전공자"]


def test_average_below_threshold_fails_even_when_all_covered_can_complete():
    vd = learners([result("csmajor", "ok", 3.0), result("career_change", "risk", 2.6), result("beginner", "risk", 2.5)],
                  roster(nonmajor="exclude"))
    assert not vd.learners.passed and vd.learners.reasons == ["평균 2.70점 < 기준 3.0"]
    assert vd.coverage["uncovered"] == []


def test_soft_completion_from_practitioner_mode_is_a_warning():
    vd = judge(CHECKS, [], [result("csmajor", "ok", 3.4), result("beginner", "no", 3.0)], None, 3.0,
               roster=roster(nonmajor="exclude", career_change="exclude"), soft_completion=["beginner"])
    assert vd.learners.passed and any("현업 우선" in w for w in vd.warnings)


def test_covered_learner_who_cannot_complete_fails():
    vd = learners([result("csmajor", "ok"), result("beginner", "no")], roster(nonmajor="exclude", career_change="exclude"))
    assert not vd.learners.passed
    assert vd.learners.reasons == ["커버 대상 수료 불가: beginner"]


def test_support_learner_failing_is_a_warning_not_a_fail():
    vd = learners([result("csmajor", "ok"), result("beginner", "risk"), result("nonmajor", "no")],
                  roster(nonmajor="support", career_change="exclude"))
    assert vd.learners.passed
    assert vd.coverage["support"] == [{"name": "nonmajor", "completion": "no"}]
    assert any("불가피 포함" in w for w in vd.warnings)


def test_without_roster_everyone_is_covered():
    vd = judge(CHECKS, [], [result("a", "ok"), result("b", "no")], None)
    assert not vd.learners.passed and "b" in vd.learners.reasons[0]


# ── 생성 전 점검 ──

def test_coverage_preflight():
    c = Conditions(total_hours=800, months=5)
    items = lambda cs, r: {x["item"]: x["level"] for x in coverage_checks(cs, r)}
    assert items(c, roster(nonmajor="support"))["불가피 포함 대책"] == "fail"
    assert "불가피 포함 대책" not in items(c.model_copy(update={"support_plan": "주 2회 보충반"}), roster(nonmajor="support"))
    assert items(c, roster(nonmajor="exclude"))["선발 기준"] == "warn"
    none = roster(**{p.id: "exclude" for p in base_roster("game_dev")})
    assert items(c, none)["커버 대상"] == "fail"
    assert "가장 약한 대상: 타 전공 + 코딩 입문" in next(x["detail"] for x in coverage_checks(c, roster(nonmajor="exclude"))
                                                    if x["item"] == "커버 범위")


# ── 예전 명단 보정 ──

def test_old_roster_without_agent_fields_is_filled_from_domain():
    """회귀: 에이전트 칸이 없는 예전 명단이 기본값으로 채워져 전공자도 비전공자로 가중되던 버그."""
    old = {"id": "csmajor", "name": "컴퓨터공학 전공자", "profile": "…", "status": "active"}
    project = {"domain_id": "game_dev", "data": {"roster": [old]}}
    p = roster_of(project)[0]
    assert p.group == "major" and p.level == 4 and p.review_hours == 1 and "Git" in p.knows and p.scope == "cover"
    mine = hydrate_persona(PersonaSpec(id="csmajor", name="x", profile="y", review_hours=5), "game_dev")
    assert mine.review_hours == 5 and mine.group == "major"        # 운영자가 정한 값은 그대로


# ── 파이프라인 ──

def test_borderline_runs_trigger_extra_evaluation():
    def run(low, n=10, completion="위험"):
        return {"finished": True, "completion": completion,
                "journal": [{"understanding": "하" if i < low else "중"} for i in range(n)]}
    assert _borderline_runs([run(6)])                        # '하' 60% — 경계
    assert not _borderline_runs([run(2)])                    # 여유 있게 수료 가능
    assert not _borderline_runs([run(9), run(9)])            # 확실히 불가 (갈리지 않음)
    assert _borderline_runs([run(2), run(9)])                # 실행마다 판정이 갈림


def test_generator_brief_designs_for_weakest_covered_learner():
    c = demo_conditions().model_copy(update={"entry_knowledge": ["변수", "함수"]})
    gen = GeneratorToolbox(c, [], roster=roster(nonmajor="exclude"))
    cov = gen.get_brief()["coverage"]
    assert cov["design_for"]["name"] == "타 전공 + 코딩 입문"
    assert cov["excluded_by_selection"] == ["완전 비전공자"] and cov["support"] == []
    gen2 = GeneratorToolbox(c, [], roster=roster(nonmajor="support"))
    sup = gen2.get_brief()["coverage"]["support"][0]
    assert sup["name"] == "완전 비전공자" and "변수" in sup["knows"]          # 입과 준비 반영


def test_covered_learner_near_cutoff_is_sent_back_for_margin():
    """수료는 가능해도 '하'가 경계(50% 이상)면 반려해 1회차 여유를 만든다. 판정은 통과 그대로."""
    from app.agents.agentic.pipeline import AgentInputs, Pipeline, Validation
    from app.core.models import Course, Curriculum, HourSplit, Subject

    names = [f"교과{i}" for i in range(10)]
    cur = Curriculum(courses=[Course(name="c", subjects=[Subject(id=f"S{i}", name=n, hours=HourSplit(theory=8, onsite=8))
                                                         for i, n in enumerate(names)])])
    edge = PersonaResult(persona_id="beginner", name="입문", runs=1, scores={}, avg=2.8, completion="risk",
                         levels={n: ("low" if i < 6 else "mid") for i, n in enumerate(names)})
    safe = PersonaResult(persona_id="csmajor", name="전공", runs=1, scores={}, avg=3.6, completion="ok",
                         levels={n: "mid" for n in names})
    pipe = Pipeline.__new__(Pipeline)
    pipe.inp = AgentInputs(conditions=demo_conditions(), rules=[], roster=roster(nonmajor="exclude"), threshold=3.0)
    v = Validation(check_report={}, personas=[edge, safe], insufficient=[], weights={"beginner": 0.5, "csmajor": 0.5},
                   review=None, journals=[], blocking_review=[])
    _, must_fix, reasons = pipe._reject_items(cur, v)
    assert reasons[0].startswith("커버 대상 수료 경계") and "60%" in reasons[0]
    assert len(must_fix) == 3
    assert learners([edge, safe], roster(nonmajor="exclude")).learners.passed
