from app.core.debate import (
    Agreement,
    apply_evidence_standard,
    check_reopen,
    detect_direction_conflicts,
    evidence_rank,
    independent_votes,
    issue_key,
    merge_duplicates,
)
from app.core.models import Evidence, Finding


def F(i, **kw):
    base = {"id": i, "source": "persona", "nature": "ambiguous", "severity": "major", "problem": "p", "suggestion": ""}
    return Finding(**{**base, **kw})


def test_evidence_rank_order():
    assert evidence_rank(F("a", source="rule", nature="objective")) == 1
    assert evidence_rank(F("b", evidence=[Evidence(location="Ⅲ", quote="q", matched=True)])) == 2
    assert evidence_rank(F("c", consistency="4명 중 3명")) == 4
    assert evidence_rank(F("d", consistency="4명 중 1명")) == 5
    assert evidence_rank(F("e", source="reviewer")) == 5


def test_asymmetric_standard_downgrades_unsupported_critical():
    fs = apply_evidence_standard([F("a", severity="critical", source="reviewer"),
                                  F("b", severity="critical", source="rule", nature="objective")])
    assert fs[0].severity == "major" and any("근거 부족" in t for t in fs[0].tags)
    assert fs[1].severity == "critical"


def test_independence_rule():
    assert independent_votes(["nonmajor#1", "nonmajor#2", "nonmajor#3", "csmajor#1"]) == 2


def test_direction_conflict_detected_per_subject():
    fs = [F("a", problem="C# 기초 진도가 빠르다", suggestion="C# 기초 실습을 8시간 늘리기"),
          F("b", problem="C# 기초가 지루하다", suggestion="C# 기초를 1주 줄이기"),
          F("c", problem="Unity가 짧다", suggestion="Unity를 늘리기")]
    d = detect_direction_conflicts(fs, ["C# 기초", "Unity"])
    assert len(d) == 1 and d[0]["subject"] == "C# 기초"
    assert fs[0].debate_id == fs[1].debate_id and fs[2].debate_id is None


def test_duplicates_are_merged_not_deleted():
    fs = merge_duplicates([F("a", problem="진도가 빠르다 (A)"), F("b", problem="진도가 빠르다 (B)")])
    assert len(fs) == 2 and fs[1].merged_into == "a"


def test_reopen_requires_stronger_evidence():
    key = issue_key("C# 기초", "C# 기초 진도가 빠르다")
    ag = [Agreement(key=key, subject="C# 기초", issue="x", conclusion="제안 반영 안 함", best_rank=4, decided_by="op", version=1)]
    weak = F("a", problem="C# 기초 진도가 빠르다", consistency="4명 중 1명")
    strong = F("b", problem="C# 기초 진도가 빠르다", source="student")
    check_reopen(ag, [weak, strong], ["C# 기초"])
    assert weak.rejected_reason and strong.rejected_reason is None
    assert any("재론 가능" in t for t in strong.tags)


def test_crosscheck_flags_claim_against_failed_rule():
    from app.core.models import ComplianceNote, Condition, Course, Curriculum, HourSplit, Rule, Subject
    from app.core.rules.crosscheck import crosscheck
    from app.core.rules.engine import check

    rule = Rule(id="R-PROJ", item="프로젝트 30%", grade="required", method="compute",
                condition=Condition(metric="project_ratio", op=">=", value=0.3))
    cur = Curriculum(courses=[Course(name="c", subjects=[
        Subject(name="팀 프로젝트", hours=HourSplit(project=10, onsite=10),
                compliance_notes=[ComplianceNote(rule_id="R-PROJ", claim="프로젝트 비율 충족")]),
        Subject(name="이론", hours=HourSplit(theory=90, onsite=90))])])
    fs = crosscheck(cur, check([rule], cur), [rule])
    assert len(fs) == 1 and fs[0].source == "crosscheck" and "근거-결과 불일치" in fs[0].tags


def test_thread_validity_and_consensus():
    from app.core.debate import add_comment, close, consensus, new_thread

    pool = ["C# 기초: 3~5주차, 이론 40 · 실습 80 · 프로젝트 0시간", "C# 기초 진도가 빠르다"]
    th = new_thread({"id": "d", "subject": "C# 기초", "trigger": "direction"},
                    [{"id": "a", "name": "A", "side": "up"}, {"id": "b", "name": "B", "side": "down"}])
    add_comment(th, "A", "a", "up", {"kind": "claim", "text": "늘려야", "evidence": []}, pool)
    bad = add_comment(th, "B", "b", "down", {"kind": "objection", "text": "아니다", "evidence": []}, pool)
    fake = add_comment(th, "B", "b", "down", {"kind": "rebuttal", "text": "x", "evidence": ["지어낸 문장"]}, pool)
    assert not bad["valid"] and not fake["valid"] and "근거 자료에 없는" in fake["blinded"]
    th["round"] = 2
    p = add_comment(th, "A", "a", "up", {"kind": "proposal", "text": "절충", "proposal": "4시간 전환", "evidence": [pool[0]]}, pool)
    add_comment(th, "A", "a", "up", {"kind": "consent", "text": "자기 동의"}, pool)
    assert consensus(th, ["a", "b"]) is None                       # 제안자 자기 동의는 세지 않음
    add_comment(th, "B", "b", "down", {"kind": "consent", "refs": [p["no"]], "text": "좋다"}, pool)
    assert consensus(th, ["a", "b"]) is None                       # 같은 라운드 — 최소 한 라운드 유지 전
    th["round"] = 3
    assert consensus(th, ["a", "b"])["no"] == p["no"]
    assert close(th, consensus(th, ["a", "b"]))["status"] == "agreed"



def test_counter_proposal_in_objection_reaches_agreement():
    """대안을 objection으로 낸 경우: 나머지 전원이 그 댓글을 짚어 동의하면 그 대안으로 합의한다 (실제 토론에서 나온 모양)."""
    from app.core.debate import add_comment, close, consensus, new_thread

    pool = ["딥러닝 기초가 사전과정에 없음", "사전과정 30시간에 딥러닝 기초 4시간을 넣을 것"]
    people = [{"id": "a", "name": "A", "side": "up"}, {"id": "b", "name": "B", "side": "up"}, {"id": "v", "name": "V", "side": "down"}]
    th = new_thread({"id": "d", "subject": "모방학습", "trigger": "direction"}, people)
    add_comment(th, "A", "a", "up", {"kind": "claim", "text": "딥러닝 기초를 늘리자", "evidence": [pool[0]]}, pool)
    add_comment(th, "V", "v", "down", {"kind": "proposal", "text": "보충반으로", "proposal": "용어 1~2시간"}, pool)
    th["round"] = 2
    o = add_comment(th, "A", "a", "up", {"kind": "objection", "refs": [2], "text": "사전과정에 4시간을 넣자", "evidence": [pool[1]]}, pool)
    add_comment(th, "B", "b", "up", {"kind": "consent", "refs": [o["no"]], "text": "동의"}, pool)
    add_comment(th, "V", "v", "down", {"kind": "consent", "refs": [o["no"]], "text": "동의"}, pool)
    assert consensus(th, ["a", "b", "v"]) is None                  # 같은 라운드 — 최소 한 라운드 유지 전
    th["round"] = 3
    agreed = consensus(th, ["a", "b", "v"])
    assert agreed["no"] == o["no"] and agreed["proposal"] == "사전과정에 4시간을 넣자"
    assert close(th, agreed)["status"] == "agreed"


def test_counter_proposal_needs_explicit_consent_from_everyone_else():
    from app.core.debate import add_comment, consensus, new_thread

    pool = ["근거 문장"]
    th = new_thread({"id": "d", "subject": "s", "trigger": "direction"},
                    [{"id": "a", "name": "A", "side": "up"}, {"id": "v", "name": "V", "side": "down"}])
    o = add_comment(th, "A", "a", "up", {"kind": "objection", "text": "대안", "evidence": pool}, pool)
    add_comment(th, "V", "v", "down", {"kind": "consent", "refs": [], "text": "대충 동의"}, pool)
    th["round"] = 2
    assert o["valid"] and consensus(th, ["a", "v"]) is None        # 어느 댓글에 동의하는지 짚지 않으면 세지 않음


def test_detail_gate_and_fixes():
    from app.core.detail_gate import fit_units, gate, schedule_from_units
    from app.core.models import Course, Curriculum, HourSplit, Subject

    cur = Curriculum(courses=[Course(name="c", subjects=[Subject(name="A", hours=HourSplit(theory=20, practice=20, onsite=40))])])
    d = {"goals": ["g1", "g2"], "kcs": [{"id": "KC01", "name": "k", "goal_ids": [1]}, {"id": "KC02", "name": "k2", "goal_ids": [1]}],
         "units": {"A": {"units": [{"title": "u", "hours": 30, "kind": "이론", "activities": [], "kc_ids": ["KC01", "KC9"]}],
                         "deviation": "10시간 부족"}}}
    g = gate(cur, d)
    assert g["deviation"] and g["uncovered_kcs"] == ["KC02"] and g["goals_without_kc"] == [2] and g["unknown_kcs"]
    fitted = fit_units(cur, d)
    assert sum(u["hours"] for u in fitted["units"]["A"]["units"]) == 40
    sched = schedule_from_units(cur, d)
    assert sched.courses[0].subjects[0].hours.theory == 30 and sched.courses[0].subjects[0].hours.total == 30



def test_observed_level_uses_practice_and_stuck():
    from app.core.learning import compare, grade

    mat = {"quiz": [{"answer_index": 0}] * 5}
    easy = {"quiz_answers": [0] * 5, "practice_done": False, "stuck": [{"where": "x", "reason": "y"}] * 3, "extra_hours": 8}
    assert grade(easy, mat)["observed"] == "low"                 # 퀴즈 만점이어도 실습 미완료·막힘 3 → 하
    ok = {"quiz_answers": [0] * 5, "practice_done": True, "stuck": [], "extra_hours": 0}
    assert grade(ok, mat)["observed"] == "high"
    rows = [{"persona": "a", "subject": "s", "predicted": "mid", "observed": "low", "stuck": 3, "fidelity": None},
            {"persona": "b", "subject": "s", "predicted": "low", "observed": "low", "stuck": 3, "fidelity": None}]
    c = compare(rows)
    assert c["hit_rate"] == 0.5 and [u["persona"] for u in c["unexpected_stuck"]] == ["a"]



def test_prefill_verify_rejects_invented_quotes_and_coerces():
    from app.core.prefill import verify

    docs = [{"id": "d1", "filename": "공고", "text": "훈련 인원: 회차당 30명 이내\n프로젝트 시간은 총 훈련시간의 100분의 30 이상"}]
    found = [
        {"field": "class_size", "value": "30명", "quote": "훈련 인원: 회차당 30명 이내", "source": "공고"},
        {"field": "min_project_ratio", "value": "30", "quote": "프로젝트 시간은 총 훈련시간의 100분의 30 이상", "source": "다른 이름"},
        {"field": "daily_hours", "value": "8", "quote": "1일 8시간", "source": "공고"},          # 원문에 없음
        {"field": "days_per_week", "value": "열", "quote": "훈련 인원: 회차당 30명 이내", "source": "공고"},   # 숫자 아님
    ]
    out = verify(found, docs, [])
    assert out["class_size"]["value"] == 30 and out["min_project_ratio"]["value"] == 0.3
    assert out["min_project_ratio"]["source"] == "공고"                # 이름이 달라도 원문을 찾아 고침
    assert "daily_hours" not in out and out["days_per_week"]["value"] is None
