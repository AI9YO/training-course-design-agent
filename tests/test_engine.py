"""규칙 엔진 회귀: 팀원 D rule_check.py 원본 결과와 같아야 한다 (필수 6 · 조건부 3, A 불합격 · B 합격)."""

from app.core.models import Condition, Course, Curriculum, HourSplit, Rule, Subject
from app.core.rules.engine import check, compare, compute_metrics


def test_regression_matches_original(notice_rules, regression_curriculum):
    rep = check(notice_rules, regression_curriculum)
    assert rep.required_violations == 6
    assert rep.conditional_violations == 3
    a, b = rep.courses
    assert not a.passed and b.passed
    assert {r.rule_id for r in a.results if r.status == "fail"} == {"F1-08", "F1-10", "F1-12", "F1-16", "F1-19", "F1-20"}
    assert {r.rule_id for r in a.results if r.status == "warn"} == {"F1-13", "F1-15"}
    assert [r.rule_id for r in b.results if r.status != "pass"] == ["F1-13"]
    assert a.integrity_issues == [] and b.integrity_issues == []
    assert len(rep.instructions) == 9


def test_metrics_values(regression_curriculum):
    m = compute_metrics(regression_curriculum.courses[0])
    assert m["total_hours"] == 1040
    assert round(m["project_ratio"], 2) == 0.25
    assert m["duration_months"] == 6.14


def test_integrity_issues_detected():
    c = Course(name="x", start_date="2027-03-01", end_date="2027-03-07", days_per_week=5, daily_hours=8,
               subjects=[Subject(name="s", hours=HourSplit(theory=50, onsite=40))])
    rep = check([], Curriculum(courses=[c]))
    issues = rep.courses[0].integrity_issues
    assert len(issues) == 2 and not rep.passed


def test_missing_value_is_unverified():
    r = Rule(id="r", item="정원", grade="required", method="compute",
             condition=Condition(metric="class_size", op="<=", value=30))
    rep = check([r], Curriculum(courses=[Course(name="x")]))
    assert rep.courses[0].results[0].status == "unverified"
    assert rep.passed


def test_unverified_preset_violation_is_warn_not_fail():
    r = Rule(id="p", item="총 350", grade="required", method="compute", verified=False, origin="preset",
             condition=Condition(metric="total_hours", op=">=", value=350))
    c = Course(name="x", subjects=[Subject(name="s", hours=HourSplit(theory=10, onsite=10))])
    rep = check([r], Curriculum(courses=[c]))
    assert rep.courses[0].results[0].status == "warn" and rep.passed


def test_compare_dates_and_sets():
    assert compare("2027-03-08", "between", ["2027-03-01", "2027-03-31"]) is True
    assert compare("2027-12-31", "<=", "2027-12-31") is True
    assert compare("GM-05", "in", ["GM-01"]) is False


def test_end_date_gives_exact_capacity():
    """회귀: 종료일을 3일 일찍 잡아 920시간 과정이 908시간 용량으로 계산되던 버그."""
    from app.core.models import Conditions
    from app.core.preflight import end_date, total_weeks

    c = Conditions(total_hours=920, months=6, start_date="2027-03-02")
    cur = Curriculum(courses=[Course(name="x", start_date=c.start_date, end_date=end_date(c), days_per_week=5,
                                     daily_hours=8, subjects=[Subject(name="s", hours=HourSplit(theory=920, onsite=920))])])
    assert total_weeks(c) == 23
    assert compute_metrics(cur.courses[0])["_capacity_hours"] == 920


def test_preflight_warns_kdt_period_under_3_months():
    """운영규정 제14조 2항: KDT 정식 과정은 훈련기간 3개월(13주) 이상. 막지 않고 고칠 값과 함께 경고한다."""
    from app.core.models import Conditions
    from app.core.preflight import preflight

    def period(c, preset):
        return [x for x in preflight(c, [], preset) if x["item"] == "훈련기간 3개월 미만"]

    short = Conditions(total_hours=350, months=6, days_per_week=5, daily_hours=8)    # 350 ÷ 40 = 9주
    [w] = period(short, "kdt_regular")
    assert w["level"] == "warn" and "9주" in w["detail"]
    assert "5시간 이하" in w["detail"] and "520시간 이상" in w["detail"]
    assert period(short, "kdt_8")
    assert not period(short, "kdt_short")      # 단기 심화 과정은 기준이 다르다
    assert not period(short, "card_general")
    assert not period(short, None)
    ok = Conditions(total_hours=350, months=6, days_per_week=5, daily_hours=5)       # 350 ÷ 25 = 14주
    assert not period(ok, "kdt_regular")
