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


NA_INTENT = {"applicable": False, "score": None, "reason": "설계 의도에 구체적인 업무 없음"}


def _judgement(cur: dict, comp=3, goals=3, src_intent=None, fu_intent=None) -> mm.Judgement:
    names = [s["name"] for s in mm.subjects(cur)]
    roles = [{"name": n, "role": "기초" if i == 0 else ("프로젝트" if s["track"] == "capstone" else "핵심")}
             for i, (n, s) in enumerate(zip(names, mm.subjects(cur), strict=True))]
    return mm.Judgement.model_validate({"subject_composition": {"score": comp, "reason": "r"},
                                        "learning_goals": {"score": goals, "reason": "r"},
                                        "source_intent": src_intent or NA_INTENT, "followup_intent": fu_intent or NA_INTENT,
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


def test_intent_reflection_pass_rule():
    cur = _cur()
    inp = {"total_hours": sum(mm.hours_of(s) for s in mm.subjects(cur))}
    ok = {"applicable": True, "requested_tasks": ["수요 예측"], "score": 3, "reason": "r"}
    low = {**ok, "score": 2}
    # 의도에 구체적인 업무가 없으면 의도 반영은 통과 판정에서 빠진다
    run = mm.score_run(_judgement(cur), ["total_hours_exact"], inp, inp, cur, cur)
    assert run["pass"] and run["src_intent"] is None and run["fu_intent"] is None
    assert mm.score_run(_judgement(cur, fu_intent=ok), ["total_hours_exact"], inp, inp, cur, cur)["pass"]
    assert not mm.score_run(_judgement(cur, fu_intent=low), ["total_hours_exact"], inp, inp, cur, cur)["pass"]
    # 해당되는데 점수가 없으면 실패
    assert not mm.score_run(_judgement(cur, src_intent={**ok, "score": None}), ["total_hours_exact"], inp, inp, cur, cur)["pass"]
    st = mm.stability([{"comp": 3, "goals": 3, "fu_intent": 4, "src_intent": None, "pass": True},
                       {"comp": 3, "goals": 3, "fu_intent": 2, "src_intent": None, "pass": False}])
    assert st["fu_intent_range"] == 2 and st["src_intent_n"] == 0 and not st["meets_note_criteria"]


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


def test_regulation_rules_cover_all_48():
    from app.eval import regulation as rg

    rules, _s, _r = rg.load()
    assert len(rules["rules"]) == 48 and {r["group"] for r in rules["rules"]} == {"metric", "info", "docs", "excluded"}
    kdt = rg.applicable(rules, "KDT")
    assert [r["id"] for r in rg.metric_rules(kdt)] == ["H-01", "H-11", "H-14", "H-17", "H-20", "H-21", "C-02", "C-05", "C-12"]
    assert "H-19" in [r["id"] for r in rg.applicable(rules, "KDT", academy_type="선도기업")]
    assert "C-03" in [r["id"] for r in rg.applicable(rules, "KDT", training_mode="원격")]
    assert "H-04" in [r["id"] for r in rg.applicable(rules, "기업 맞춤형 국기", training_mode="혼합")]
    assert "H-04" not in [r["id"] for r in rg.applicable(rules, "KDT", training_mode="혼합")]
    assert "H-16" not in [r["id"] for r in kdt]
    assert [r["id"] for r in rg.judge_rules(kdt)] == ["H-01", "H-11", "H-17", "H-21", "C-05", "C-14"]   # C-12는 H-11 판정을 씀


def _facts(**kw):
    base = {"total_hours": 920, "capstone_hours": 280, "project_ratio": 280 / 920, "weeks": 23, "months": 6.0,
            "months_source": "과정 조건", "daily_hours": 8, "days_per_week": 5, "capstones": 1, "capstones_with_deliverables": 1,
            "capstone_topics": 3, "subjects_missing_goal_or_assessment": [], "proficiency_methods": 2,
            "instructor_type_filled": 0, "expert_instructor_ratio": 0.0, "selection": True, "support_plan": True}
    return base | kw


def test_regulation_code_checks():
    from app.eval import regulation as rg

    f = _facts()
    assert rg.check("H-14", f)["verdict"] == "충족"
    assert rg.check("H-14", _facts(total_hours=340))["verdict"] == "확인 필요"
    assert rg.check("H-14", _facts(daily_hours=13))["verdict"] == "미충족"
    assert rg.check("H-20", f)["verdict"] == "충족" and rg.check("H-08", f)["verdict"] == "충족"
    assert rg.check("H-20", _facts(project_ratio=0.25))["verdict"] == "미충족"
    assert rg.check("H-23", f)["verdict"] == "미충족"
    assert rg.check("H-23", _facts(total_hours=350, project_ratio=0.72))["verdict"] == "확인 필요"
    assert rg.check("C-02", _facts(daily_hours=10), "KDT")["verdict"] == "충족"
    assert rg.check("C-02", _facts(daily_hours=10), "일반")["verdict"] == "미충족"       # 일반 과정은 8시간
    assert rg.check("H-19", f)["verdict"] == "확인 필요"                                 # 강사 유형 칸이 비어 있음
    assert rg.check("H-19", _facts(instructor_type_filled=5, expert_instructor_ratio=0.9))["verdict"] == "충족"
    assert rg.check("H-11", _facts(proficiency_methods=0))["verdict"] == "미충족"
    assert rg.check("C-14", _facts(support_plan=False))["verdict"] == "미충족"
    assert rg.check("H-12", _facts(capstones_with_deliverables=0))["verdict"] == "미충족"
    assert rg.check("C-17", f, training_mode="원격")["verdict"] == "미충족"
    assert rg.check("C-20", f)["verdict"] == "충족" and rg.check("C-16", f)["verdict"] == "미충족"
    real = rg.facts(_cur(), {"months": 3.0, "selection": "코딩 테스트", "support_plan": "6개월 취업 지원"})
    assert real["total_hours"] > 0 and real["months"] == 3.0 and real["selection"] and real["support_plan"]
    text = rg.render(_cur(), {"support_plan": "6개월 취업 지원", "target": "청년"})
    assert "과정명:" in text and "평가 방법" in text and "취업 지원 계획: 6개월" in text and "훈련 대상: 청년" in text


def test_regulation_evaluate_and_metrics():
    from app.eval import regulation as rg

    rules, _s, _r = rg.load()
    use = rg.applicable(rules, "KDT")
    ok = [{"rule_id": r["id"], "verdict": "충족", "evidence": [], "reason": "r"} for r in rg.judge_rules(use)]
    rows = rg.evaluate(use, _facts(), ok, "KDT", "집체")
    by = {r["rule_id"]: r for r in rows}
    assert by["C-12"]["verdict"] == "충족" and by["C-12"]["같은 판정"] == "H-11"
    assert by["H-13"]["verdict"] == "확인 필요" and by["H-13"]["group"] == "docs"
    assert by["H-09"]["verdict"] == "평가 대상 아님"
    a = rg.generation_summary(rows)
    assert a["pass"] and a["no_violation"] and a["metric_rules"] == 9                     # 서류 규정은 수치 밖
    held = rg.generation_summary(rg.evaluate(use, _facts(), [dict(x, verdict="근거 부족") if x["rule_id"] == "H-17" else x
                                                              for x in ok], "KDT", "집체"))
    assert held["no_violation"] and not held["pass"] and held["held"] == ["H-17"]
    bad_rows = rg.evaluate(use, _facts(proficiency_methods=0), ok, "KDT", "집체")       # 코드 미충족 → judge 충족이어도 미충족
    bad = rg.generation_summary(bad_rows)
    assert not bad["no_violation"] and set(bad["violations"]) == {"H-11", "C-12"}
    m = rg.metrics([{"summary": x, "rules": r} for x, r in ((a, rows), (held, rows), (bad, bad_rows))])
    assert m["evaluated"] == 3 and m["no_violation_rate"] == 66.7 and m["full_pass_rate"] == 33.3
    assert m["per_rule"]["H-11"]["위반"] == 1 and "C-14" in m["info_rules"] and "H-13" not in m["per_rule"]
    runs = [[{"rule_id": "H-17", "verdict": "충족"}], [{"rule_id": "H-17", "verdict": "근거 부족"}]]
    assert rg.majority(runs)[0]["verdict"] == "근거 부족"


def test_regulation_api(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version
    from app.eval import regulation as rg

    monkeypatch.setattr(config, "EVAL_API", True)
    pid = client.post("/api/projects", json={"title": "규정", "preset_id": "knewdeal"}).json()["id"]
    for no in (1, 2):
        deps.store.save_version(Version(project_id=pid, no=no, curriculum=Curriculum.model_validate(_cur())))
    seen = []

    def fake_judge(provider, system, user, tier, ctx, schema=None):
        assert schema is rg.RegulationJudgement and '"id": "C-12"' not in user
        seen.append(user)
        return rg.RegulationJudgement.model_validate({"items": [
            {"rule_id": "C-05", "verdict": "충족", "reason": "r"}, {"rule_id": "H-17", "verdict": "근거 부족", "reason": "r"}]})

    monkeypatch.setattr(mm, "judge", fake_judge)
    assert client.post("/api/eval/regulation", json={"project_id": pid, "version": 1, "course_type": "nope"}).status_code == 422
    assert client.post("/api/eval/regulation", json={"course_type": "KDT"}).status_code == 422
    r = client.post("/api/eval/regulation", json={"targets": [{"project_id": pid, "version": 1}, {"project_id": pid, "version": 2}],
                                                  "course_type": "KDT"})
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    res = j["result"]
    assert len(seen) == 2 and res["metrics"]["evaluated"] == 2 and len(res["results"]) == 2
    by = {x["rule_id"]: x for x in res["results"][0]["rules"]}
    assert by["H-17"]["verdict"] == "근거 부족" and by["H-21"]["verdict"] is None and by["H-13"]["group"] == "docs"
    assert "H-02" in res["not_applicable"]                                              # 기업 맞춤형 규정


def test_model_selection_api_content_process_metamorphic(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version
    from app.eval import model_selection as ms
    from app.eval import openai_judge as oj

    monkeypatch.setattr(config, "EVAL_API", True)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    pid = client.post("/api/projects", json={"title": "모델 선정", "preset_id": "knewdeal"}).json()["id"]
    cur = _cur()
    for no in (1, 2):
        deps.store.save_version(Version(project_id=pid, no=no, curriculum=Curriculum.model_validate(cur)))
    body = {"targets": [{"project_id": pid, "version": 1}, {"project_id": pid, "version": 2}],
            "metamorphic": [{"project_id": pid, "source_version": 1, "followup_version": 2, "relations": ["same_input"]}],
            "judge_reps": 3, "judge": "gpt"}
    assert client.post("/api/eval/model_selection", json=body).status_code == 503      # 키 없으면 바로 알려 준다
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    subjects = [s["name"] for s in ms._subjects(cur) if s.get("track") != "capstone"]
    verdicts = iter(["충족", "충족", "근거 부족", "미충족", "미충족", "미충족"])

    def fake_oj(system, user, schema):
        links = [ms.SubjectLink(subject=s, linked=i > 0, evidence=[], reason="") for i, s in enumerate(subjects)]
        return ms.ModelSelectionJudgement(subject_links=links, untaught_in_project=["Kafka"],
                                          self_directed=ms.SelfDirected(verdict=next(verdicts), reason="")), \
            {"input_tokens": 10, "output_tokens": 5}

    def fake_oj_all(system, user, schema):
        return (_judgement(cur), {"input_tokens": 1, "output_tokens": 1}) if schema is mm.Judgement else fake_oj(system, user, schema)

    monkeypatch.setattr(oj, "judge", fake_oj_all)                       # 내용·메타몰픽 judge 모두 GPT
    r = client.post("/api/eval/model_selection", json=body)
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    res = j["result"]
    c = res["by_model"]["content"]["(비용 기록 없음)"]
    assert c["generations"] == 2 and c["self_directed"] == {"충족": 1, "미충족": 1, "근거 부족": 0}
    assert c["self_directed_rate"] == 0.5 and c["all_linked_rate"] == 0.0 and c["untaught_count_mean"] == 1
    assert res["content"][0]["unlinked"] == [subjects[0]] and res["content"][0]["agreement"] == 2 / 3
    assert res["by_model"]["process"]["(비용 기록 없음)"]["generations"] == 2
    assert res["by_model"]["metamorphic"]["(비용 기록 없음)"]["pairs"] == 1 and res["judge_usage"]["calls"] == 7


def test_model_selection_short_form_reads_intent_from_trace(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version
    from app.eval import model_selection as ms
    from app.eval import openai_judge as oj

    monkeypatch.setattr(config, "EVAL_API", True)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    pid = client.post("/api/projects", json={"title": "짧은 형식", "preset_id": "knewdeal"}).json()["id"]
    cur = _cur()
    intents = {1: "제조 데이터 분석", 2: "제조 데이터 분석", 3: "물류 경로 최적화", 4: "가" * 299 + "…"}
    for no, it in intents.items():
        trace = [{"agent": "생성 에이전트", "n": 1, "kind": "tool", "tool": "get_brief", "ok": True, "args": {},
                  "result": {"design_intent": it}}]
        deps.store.save_version(Version(project_id=pid, no=no, curriculum=Curriculum.model_validate(cur), agent_trace=trace))
    users = []

    def fake(system, user, schema):
        users.append(user)
        if schema is mm.Judgement:
            return _judgement(cur), {"input_tokens": 1, "output_tokens": 1}
        return ms.ModelSelectionJudgement(subject_links=[], self_directed=ms.SelfDirected(verdict="충족", reason="")), \
            {"input_tokens": 1, "output_tokens": 1}

    monkeypatch.setattr(oj, "judge", fake)
    post = lambda **kw: client.post("/api/eval/model_selection", json={"project_id": pid, "judge": "gpt", **kw})
    assert post(intent_pairs=[[1, 4]]).status_code == 422                  # 잘린 의도
    assert post(intent_pairs=[[1, 2]]).status_code == 422                  # 같은 의도
    first = post(intent_pairs=[[1, 4]], intents={"source": "a", "followup": "b"})   # 직접 넣은 의도
    assert first.status_code == 202, first.text
    for _ in range(100):
        if client.get(f"/api/jobs/{first.json()['id']}").json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    users.clear()
    r = post(versions=[1, 2], intent_pairs=[[1, 3]], relation="intent_replacement")
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    res = j["result"]
    assert [c["version"] for c in res["content"]] == [f"{pid} v1", f"{pid} v2", f"{pid} v3"]
    assert len(res["metamorphic"]) == 1 and "'제조 데이터 분석' → '물류 경로 최적화'" in users[-1]


def test_model_selection_default_judge_is_sonnet(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version
    from app.eval import model_selection as ms

    monkeypatch.setattr(config, "EVAL_API", True)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)                   # Claude judge는 OpenAI 키가 필요 없다
    pid = client.post("/api/projects", json={"title": "sonnet judge", "preset_id": "knewdeal"}).json()["id"]
    cur = _cur()
    for no in (1, 2):
        deps.store.save_version(Version(project_id=pid, no=no, curriculum=Curriculum.model_validate(cur)))
    tiers = []

    def fake(provider, system, user, tier, ctx, schema=mm.Judgement):
        tiers.append((tier, schema.__name__))
        if schema is mm.Judgement:
            return _judgement(cur)
        return ms.ModelSelectionJudgement(subject_links=[], self_directed=ms.SelfDirected(verdict="근거 부족", reason=""))

    monkeypatch.setattr(mm, "judge", fake)
    r = client.post("/api/eval/model_selection", json={
        "project_id": pid, "versions": [1, 2], "intent_pairs": [[1, 2]], "intents": {"source": "a", "followup": "b"}})
    assert r.status_code == 202, r.text
    for _ in range(100):
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "done", j
    assert tiers == [("default", "ModelSelectionJudgement")] * 2 + [("default", "Judgement")]
    assert j["result"]["judge"]["content"].startswith("claude-sonnet")
    assert j["result"]["by_model"]["content"]["(비용 기록 없음)"]["self_directed"]["근거 부족"] == 2
