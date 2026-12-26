"""메타몰픽 평가: 코드 검사·반복 안정성 계산과 데모 전용 평가 API(POST /api/eval/judge)."""

from __future__ import annotations

import time

import pytest

from app.agents.agentic import policies as pol
from app.agents.agentic.generator import GeneratorToolbox
from app.demo import demo_conditions
from app.eval import metamorphic as mm


def _cur() -> dict:
    gen = GeneratorToolbox(demo_conditions(), [])
    pol.generator_policy(gen)("생성", lambda tool, /, **a: gen.call(tool, {k: v for k, v in a.items() if k != "why"}))
    return gen.cur.model_dump(mode="json")


def _judgement(cur: dict, comp=3, goals=3) -> mm.Judgement:
    names = [s["name"] for s in mm.subjects(cur)]
    roles = [{"name": n, "role": "기초" if i == 0 else ("프로젝트" if s["track"] == "capstone" else "핵심")}
             for i, (n, s) in enumerate(zip(names, mm.subjects(cur), strict=True))]
    return mm.Judgement.model_validate({"subject_composition": {"score": comp, "reason": "r"},
                                        "learning_goals": {"score": goals, "reason": "r"},
                                        "subject_roles": {"source": roles, "followup": roles}})


def test_code_checks_and_stability():
    cur = _cur()
    total = sum(mm.hours_of(s) for s in mm.subjects(cur))
    inp = {"total_hours": total}
    jm = _judgement(cur)
    run = mm.score_run(jm, ["total_hours_exact", "role_share_stable", "basic_ratio_up", "project_ratio_min_0.7"], inp, inp, cur, cur)
    by = {c["check"]: c["pass"] for c in run["checks"]}
    assert by["total_hours_exact"] and by["role_share_stable"] and by["basic_ratio_up"]
    assert not by["project_ratio_min_0.7"] and not run["pass"]          # 시연 편성표는 프로젝트 70% 미만
    # 총시간 입력을 모르면(직접 지정) 총시간 검사는 건너뛴다
    assert [c["check"] for c in mm.run_checks(["total_hours_exact"], None, None, run["src_stats"], run["fu_stats"])] == []
    st = mm.stability([{"comp": 3, "goals": 4, "pass": True}, {"comp": 3, "goals": 4, "pass": True}, {"comp": 2, "goals": 4, "pass": False}])
    assert st["comp_range"] == 1 and round(st["pass_agreement"], 2) == 0.67 and not st["meets_note_criteria"]
    assert mm.stability([{"comp": 4, "goals": 3, "pass": True}] * 5)["meets_note_criteria"]


def test_judge_request_hides_hours():
    cur = _cur()
    text = mm.render(cur)
    assert "학습 목표:" in text and "시간" not in text.replace("1일 훈련시간", "")


def test_eval_api_off_by_default(client):
    assert client.get("/api/eval/scenarios").status_code == 404
    assert client.post("/api/eval/judge", json={"project_id": "x", "source_version": 1, "followup_version": 2}).status_code == 404


def test_eval_api_judges_pair_repeatedly(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version

    monkeypatch.setattr(config, "EVAL_API", True)
    assert any(s["id"] == "S4-1" for s in client.get("/api/eval/scenarios").json())
    pid = client.post("/api/projects", json={"title": "평가", "preset_id": "knewdeal"}).json()["id"]
    cur = _cur()
    for no in (1, 2):
        deps.store.save_version(Version(project_id=pid, no=no, curriculum=Curriculum.model_validate(cur)))
    seen = []

    def fake_judge(provider, system, user, tier, ctx):
        seen.append(user)
        return _judgement(cur, comp=3 if len(seen) < 3 else 2)

    monkeypatch.setattr(mm, "judge", fake_judge)
    bad = client.post("/api/eval/judge", json={"project_id": pid, "source_version": 1, "followup_version": 9, "scenario": "S4-1"})
    assert bad.status_code == 404
    assert client.post("/api/eval/judge", json={"project_id": pid, "source_version": 1, "followup_version": 2}).status_code == 422
    same = client.post("/api/eval/judge", json={"project_id": pid, "source_version": 1, "followup_version": 2,
                                                "relations": ["same_input"], "reps": 1})
    assert same.status_code == 202, same.text
    for _ in range(100):
        if client.get(f"/api/jobs/{same.json()['id']}").json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert "(변경 없음 — 같은 입력)" in seen[-1]
    seen.clear()
    r = client.post("/api/eval/judge", json={"project_id": pid, "source_version": 1, "followup_version": 2,
                                             "changed": {"non_major_ratio": [5, 80]}, "relations": ["non_major_up"], "reps": 3})
    assert r.status_code == 202, r.text
    jid = r.json()["id"]
    for _ in range(100):
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    res = j["result"]
    assert len(seen) == 3 and "비전공자 예상 비율(%): 5 → 80" in seen[0] and "[non_major_up]" in seen[0]
    assert res["stability"]["judge_n"] == 3 and res["stability"]["comp_range"] == 1
    assert len(res["runs"]) == 3 and "subject_composition" in res["runs"][0]["judgement"]


@pytest.mark.parametrize("sid", ["R0", "S1", "S3B-1", "S4-1", "S5-A"])
def test_first_run_scenarios_are_well_formed(sid):
    sc, rel, _s, req = mm.load()
    s = next(x for x in sc["scenarios"] if x["id"] == sid)
    assert all(r in rel for r in s["relations"])
    changed, _fixed = mm.field_diff(mm.build_input(sc["base"], s["source"]), mm.build_input(sc["base"], s["followup"]))
    assert (changed.startswith("(변경 없음") if sid == "R0" else "→" in changed)
    assert "{" not in mm.request_text(req, sid, "r", changed, "f", {"courses": []}, {"courses": []}).replace("{}", "")


def test_alignment_match_summary_agreement():
    from app.eval import alignment as al

    cur = _cur()
    goals = al.goals_of(cur)
    assert goals and "교과목명:" in al.render(cur) and "핵심 내용" not in al.render(cur)   # 교과목명·목표만
    items = [{"subject": s, "goal": g, "label": "일치", "reason": "r"} for s, g in goals[:-1]]   # 마지막 목표는 빠뜨림
    rows = al.match(cur, al.AlignmentJudgement.model_validate({"items": items}))
    sm = al.summary(rows)
    assert sm["missing"] == 1 and sm["counts"]["일치"] == len(goals) - 1 and sm["rates"]["일치"] == 1.0
    other = [dict(r) for r in rows]
    other[0]["label"] = "부분 일치"
    ag = al.agreement([rows, other])
    assert ag["unstable"][0]["labels"] == ["일치", "부분 일치"] and ag["same_label_rate"] == (len(rows) - 1) / len(rows)


def test_alignment_api(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version
    from app.eval import alignment as al

    assert client.post("/api/eval/alignment", json={"project_id": "x", "version": 1}).status_code == 404   # 꺼짐
    monkeypatch.setattr(config, "EVAL_API", True)
    pid = client.post("/api/projects", json={"title": "일치도", "preset_id": "knewdeal"}).json()["id"]
    cur = _cur()
    deps.store.save_version(Version(project_id=pid, no=1, curriculum=Curriculum.model_validate(cur)))

    def fake_judge(provider, system, user, tier, ctx, schema=None):
        assert schema is al.AlignmentJudgement and "교과목명과 학습 목표를 읽고" in system
        return al.AlignmentJudgement.model_validate(
            {"items": [{"subject": s, "goal": g, "label": "일치", "reason": "r"} for s, g in al.goals_of(cur)]})

    monkeypatch.setattr(mm, "judge", fake_judge)
    r = client.post("/api/eval/alignment", json={"project_id": pid, "version": 1, "reps": 2})
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    res = j["result"]
    assert res["summary"][0]["rates"]["일치"] == 1.0 and res["agreement"]["same_label_rate"] == 1.0


def test_regulation_required_pass_and_metrics():
    from app.eval import regulation as rg

    rules, _s, _r = rg.load()
    use = rg.applicable(rules, "KDT")
    code = [{"rule_id": "H-14", "verdict": "충족"}, {"rule_id": "H-20", "verdict": "충족"}]
    ok = [{"rule_id": x, "verdict": "충족"} for x in ("H-05 + C-05", "H-17", "H-21")]
    a = rg.required_pass(use, code, ok)
    assert a["pass"] and a["no_violation"]
    held = rg.required_pass(use, [{"rule_id": "H-14", "verdict": "확인 필요"}, code[1]],
                            ok[:1] + [{"rule_id": "H-17", "verdict": "근거 부족"}, ok[2]])
    assert not held["pass"] and held["no_violation"] and set(held["held"]) == {"H-14", "H-17"}   # 보류는 위반 아님
    bad = rg.required_pass(use, [code[0], {"rule_id": "H-20", "verdict": "미충족"}], ok)
    assert not bad["no_violation"] and bad["violations"] == ["H-20"]
    m = rg.metrics([{"required_pass": x} for x in (a, held, bad)])
    assert m["evaluated"] == 3 and m["no_violation_rate"] == 66.7 and m["full_pass_rate"] == 33.3
    assert m["per_rule"]["H-20"] == {"충족": 2, "보류": 0, "위반": 1} and m["per_rule"]["H-17"]["보류"] == 1
    runs = [[{"rule_id": "H-17", "verdict": "충족"}], [{"rule_id": "H-17", "verdict": "근거 부족"}]]
    assert rg.majority(runs)[0]["verdict"] == "근거 부족"                    # 동률은 보수적으로
    runs.append([{"rule_id": "H-17", "verdict": "충족"}])
    assert rg.majority(runs)[0]["verdict"] == "충족"


def test_regulation_code_checks():
    from app.eval import regulation as rg

    rules, _s, _r = rg.load()
    assert [r["id"] for r in rg.applicable(rules, "KDT")] == ["H-14", "H-20", "H-05 + C-05", "H-17", "H-21"]
    assert [r["id"] for r in rg.applicable(rules, "KDT 단기 심화")] == ["H-23", "H-05 + C-05", "H-17", "H-21"]
    assert [r["id"] for r in rg.applicable(rules, "기업 맞춤형 국기")] == ["H-08", "H-05 + C-05"]
    base = {"total_hours": 920, "capstone_hours": 280, "project_ratio": 280 / 920, "weeks": 23, "months": 5.3, "daily_hours": 8}
    assert rg.check("H-14", base)["verdict"] == "충족"
    assert rg.check("H-14", base | {"total_hours": 340})["verdict"] == "확인 필요"
    assert rg.check("H-14", base | {"daily_hours": 13})["verdict"] == "미충족"
    assert rg.check("H-20", base)["verdict"] == "충족" and rg.check("H-08", base)["verdict"] == "충족"
    assert rg.check("H-20", base | {"project_ratio": 0.25})["verdict"] == "미충족"
    assert rg.check("H-23", base)["verdict"] == "미충족"                                   # 920시간·30%
    assert rg.check("H-23", base | {"total_hours": 350, "project_ratio": 0.72})["verdict"] == "확인 필요"
    f = rg.facts(_cur())
    assert f["total_hours"] > 0 and f["weeks"] > 0 and f["daily_hours"] and f["months_source"] == "편성표 주차"
    assert rg.facts(_cur(), 3.0)["months"] == 3.0 and rg.facts(_cur(), 3.0)["months_source"] == "과정 조건"
    text = rg.render(_cur())
    assert "과정명:" in text and "평가 방법" in text and "시간" not in text.replace("1일 훈련시간", "")


def test_regulation_api(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version
    from app.eval import regulation as rg

    monkeypatch.setattr(config, "EVAL_API", True)
    pid = client.post("/api/projects", json={"title": "규정", "preset_id": "knewdeal"}).json()["id"]
    deps.store.save_version(Version(project_id=pid, no=1, curriculum=Curriculum.model_validate(_cur())))

    def fake_judge(provider, system, user, tier, ctx, schema=None):
        assert schema is rg.RegulationJudgement and "[H-17]" not in user
        assert ('"id": "H-17"' in user) == ("[과정 유형]\nKDT\n" in user)          # 기업 맞춤형에는 H-17 없음
        return rg.RegulationJudgement.model_validate({"items": [
            {"rule_id": "H-05 + C-05", "verdict": "충족", "reason": "r"}, {"rule_id": "H-17", "verdict": "근거 부족", "reason": "r"}]})

    monkeypatch.setattr(mm, "judge", fake_judge)
    assert client.post("/api/eval/regulation", json={"project_id": pid, "version": 1, "course_type": "nope"}).status_code == 422
    r = client.post("/api/eval/regulation", json={"project_id": pid, "version": 1, "course_type": "KDT"})
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    res = j["result"]
    one = res["results"][0]
    assert [c["rule_id"] for c in one["code_checks"]] == ["H-14", "H-20"]
    by = {x["rule_id"]: x["verdict"] for x in one["judge"]}
    assert by == {"H-05 + C-05": "충족", "H-17": "근거 부족", "H-21": None}                  # H-21 누락 표시
    rp = one["required_pass"]
    assert rp["pass"] is False and rp["no_violation"] is True and {"H-17", "H-21"} <= set(rp["held"])  # 근거 부족·누락 = 보류
    assert res["metrics"]["evaluated"] == 1 and res["metrics"]["no_violation_rate"] == 100.0
    # 여러 생성(targets) → 통과율
    deps.store.save_version(Version(project_id=pid, no=2, curriculum=Curriculum.model_validate(_cur())))
    r = client.post("/api/eval/regulation", json={"targets": [{"project_id": pid, "version": 1}, {"project_id": pid, "version": 2}],
                                                  "course_type": "기업 맞춤형 국기"})
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    assert j["result"]["metrics"]["evaluated"] == 2
    assert client.post("/api/eval/regulation", json={"course_type": "KDT"}).status_code == 422
