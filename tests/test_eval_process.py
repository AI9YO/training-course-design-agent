from app.eval import process as pr


def _t(n, tool, ok=True, args=None, result=None, agent="생성 에이전트"):
    return {"agent": agent, "n": n, "kind": "tool", "tool": tool, "ok": ok, "args": args or {}, "result": result or {}}


def _fail(code, where):
    return {"pass": False, "issues": [{"level": "FAIL", "code": code, "where": where}]}


def test_trace_metrics_recovery_loops_repeats():
    steps = [
        _t(1, "get_brief"), _t(2, "get_brief"),                                    # 바뀐 것 없이 재호출
        _t(3, "add_subject", ok=False, args={"name": ""}, result={"ok": False, "error": "x"}),
        _t(4, "add_subject", args={"name": "A"}),                                                     # 도구 오류 1호출 만에 회복
        _t(5, "check_hours", result=_fail("S-01", None)),
        _t(6, "finish", ok=False),                                                  # FAIL 남았는데 finish
        _t(7, "allocate_hours"),
        _t(8, "check_hours", result={"pass": True, "issues": []}),                 # S-01 3호출 만에 해결
        _t(9, "check_coverage", result=_fail("skill_quiz", "K7")),
        _t(10, "check_coverage", result=_fail("skill_quiz", "K7")),                # 그 사이 수정 없음 → 되풀이
        _t(11, "write_quiz"),
        _t(12, "check_coverage", result=_fail("skill_quiz", "K7")),                # 같은 FAIL 3번 = 루프, 끝까지 미해결
        _t(13, "finish", ok=False), _t(14, "finish", args={"unresolved": "못 고침"}),
        _t(1, "finish", agent="학생 에이전트 · 비전공자"),                         # 다른 에이전트는 무시
    ]
    m = pr.trace_metrics(steps)
    assert m["tool_calls"] == 14 and m["tool_errors"] == 1 and m["premature_finish"] == 2 and m["forced_finish"] == 1
    assert m["repeated_calls"] == 2 and m["finished"]
    assert m["recovered"] == 2 and m["recovery_calls_mean"] == 2 and m["recovery_calls_max"] == 3
    assert m["unresolved"] == ["check_coverage skill_quiz K7"] and m["repeated_failures"] == [{"failure": "check_coverage skill_quiz K7", "times": 3}]
    assert not m["loop"] and m["rule_rejections"] == 1 and m["format_errors"] == 0 and m["recovery_rate"] == 1.0


def test_not_finished_and_clean_unresolved_note():
    m = pr.trace_metrics([_t(1, "get_brief")], ["생성 에이전트가 완료하지 못함(최대 90단계) — 그때까지의 편성표로 검증했어요."])
    assert not m["finished"] and m["stop_reason"] == "최대 90단계"
    # FAIL 없이 끝내며 unresolved에 운영자 메모만 적은 것은 강제 완료가 아니다
    assert pr.trace_metrics([_t(1, "finish", args={"unresolved": "공고 확인 필요"})])["forced_finish"] == 0


def test_cost_and_summary():
    calls = [{"step": "agent:generator", "model": "claude-haiku-5-5", "cost_usd": 0.1, "input_tokens": 10, "output_tokens": 5,
              "duration_s": 3.0, "error": None},
             {"step": "agent:practitioner", "model": "claude-sonnet-5-5", "cost_usd": 0.2, "input_tokens": 1, "output_tokens": 1,
              "duration_s": 1.0, "error": None}]
    c = pr.cost_metrics(calls)
    assert c["model"] == "claude-haiku-5-5" and c["gen_cost_usd"] == 0.1 and c["total_cost_usd"] == 0.3
    base = {**pr.trace_metrics([_t(1, "finish")]), **c, "rejections": 0, "passed": True}
    s = pr.summarize([base, {**base, "finished": False}])["claude-haiku-5-5"]
    assert s["generations"] == 2 and s["completion_rate"] == 0.5 and s["cost_per_completed_usd"] == 0.2


def test_process_api(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version

    assert client.post("/api/eval/process", json={"targets": [{"project_id": "x", "version": 1}]}).status_code == 404
    monkeypatch.setattr(config, "EVAL_API", True)
    pid = client.post("/api/projects", json={"title": "과정 지표", "preset_id": "knewdeal"}).json()["id"]
    deps.store.save_version(Version(project_id=pid, no=1, curriculum=Curriculum(courses=[]),
                                    agent_trace=[_t(1, "get_brief"), _t(2, "finish")]))
    r = client.post("/api/eval/process", json={"targets": [{"project_id": pid, "version": 1}]})
    assert r.status_code == 200, r.text
    row = r.json()["results"][0]
    assert row["finished"] and row["tool_calls"] == 2 and row["has_cost_record"] is False
    assert r.json()["by_model"]["(비용 기록 없음)"]["completion_rate"] == 1.0
    assert client.post("/api/eval/process", json={"targets": [{"project_id": pid, "version": 9}]}).status_code == 404
