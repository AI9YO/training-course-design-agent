"""실행 전 점검 — 편성표로 고칠 수 없는 입력값(개강일·직종 코드 등)은 생성 전에 막는다."""

from app.core.models import Condition, Conditions, Rule
from app.core.preflight import condition_metrics, preflight

START = Rule(id="F1-01", item="개강일", grade="required", method="compute",
             condition=Condition(metric="start_date", op="between", value=["2027-03-01", "2027-03-31"]))
CODE = Rule(id="F1-05", item="직종 코드", grade="required", method="compute",
            condition=Condition(metric="job_code", op="in", value=["GM-01", "GM-02"]))
MONTHS = Rule(id="F1-02", item="훈련기간", grade="required", method="compute",
              condition=Condition(metric="duration_months", op="<=", value=6))


def cond(**kw) -> Conditions:
    return Conditions(**({"total_hours": 920, "months": 6, "start_date": "2027-03-02", "job_code": "GM-02", "design_intent": "x"} | kw))


def levels(c: Conditions, rules: list[Rule]) -> dict[str, str]:
    return {x["item"]: x["level"] for x in preflight(c, rules) if x["level"] != "info"}


def test_input_only_rules_block_before_generation():
    """회귀: 개강일·직종 코드가 규정 밖이어도 생성이 돌아, 모든 버전이 같은 이유로 탈락하던 문제."""
    out = levels(cond(start_date="2026-11-06", job_code="test"), [START, CODE])
    assert out == {"개강일": "fail", "직종 코드": "fail"}
    assert levels(cond(), [START, CODE, MONTHS]) == {}


def test_unverified_or_non_required_only_warns():
    assert levels(cond(job_code="X"), [CODE.model_copy(update={"verified": False})]) == {"직종 코드": "warn"}
    assert levels(cond(job_code="X"), [CODE.model_copy(update={"grade": "conditional"})]) == {"직종 코드": "warn"}


def test_excluded_and_unconfirmed_conflict_rules_are_skipped():
    assert levels(cond(job_code="X"), [CODE.model_copy(update={"decision": "exclude"})]) == {}
    assert levels(cond(job_code="X"), [CODE.model_copy(update={"merge_flag": "conflict"})]) == {}


def test_use_preset_decision_checks_preset_condition():
    r = CODE.model_copy(update={"decision": "use_preset", "conflict_with": Condition(metric="job_code", op="in", value=["X"])})
    assert levels(cond(job_code="X"), [r]) == {}


def test_missing_input_warns_but_does_not_block():
    out = preflight(cond(start_date=None, job_code=None), [START, CODE])
    assert {x["item"]: x["level"] for x in out if x["level"] != "info"} == {"개강일": "warn", "직종 코드": "warn"}


def test_duration_matches_rule_engine():
    m = condition_metrics(cond())
    assert m["end_date"] == "2027-08-09" and m["duration_months"] == 5.29
    assert levels(cond(), [MONTHS.model_copy(update={"condition": Condition(metric="duration_months", op="<=", value=5)})]) \
        == {"훈련기간": "fail"}
