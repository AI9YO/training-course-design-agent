import json

import pytest
from pydantic import BaseModel

from app.llm import BudgetExceeded, CallContext, ClaudeCLIProvider, Ledger, LLMError, MockProvider


class Out(BaseModel):
    answer: int


def test_mock_records_to_ledger():
    led = Ledger()
    p = MockProvider({"s": {"answer": 3}}, ledger=led, cost_per_call=0.5)
    assert p.ask("sys", "u", Out, ctx=CallContext(project="p", step="s")).answer == 3
    calls = led.calls("p")
    assert len(calls) == 1 and calls[0]["model"] == "claude-sonnet-5-5" and calls[0]["cost_usd"] == 0.5


def test_schema_mismatch_is_logged_error():
    led = Ledger()
    p = MockProvider({"s": {"answer": "x"}}, ledger=led)
    with pytest.raises(LLMError):
        p.ask("sys", "u", Out, ctx=CallContext(project="p", step="s"))
    assert led.calls("p")[0]["error"].startswith("schema")


def test_budget_two_levels():
    led = Ledger(project_limit=1.0, run_limit=0.4)
    p = MockProvider({"s": {"answer": 1}}, ledger=led, cost_per_call=0.4)
    p.ask("", "", Out, ctx=CallContext(project="p", step="s", run_id="r1"))
    with pytest.raises(BudgetExceeded):                      # 실행 상한
        p.ask("", "", Out, ctx=CallContext(project="p", step="s", run_id="r1"))
    p.ask("", "", Out, ctx=CallContext(project="p", step="s", run_id="r2"))
    p.ask("", "", Out, ctx=CallContext(project="p", step="s", run_id="r3"))
    with pytest.raises(BudgetExceeded):                      # 과정 상한
        p.ask("", "", Out, ctx=CallContext(project="p", step="s", run_id="r4"))


def test_estimate_median(tmp_path):
    led = Ledger(tmp_path / "app.db")
    p = MockProvider({"s": {"answer": 1}}, ledger=led)
    for c in (0.1, 0.3, 0.2):
        p.cost_per_call = c
        p.ask("", "", Out, ctx=CallContext(project="p", step="s"))
    assert led.estimate(step="s") == 0.2


def test_tiers_map_to_models():
    p = MockProvider({"s": {"answer": 1}})
    p.ask("", "", Out, tier="quick", ctx=CallContext(step="s"))
    p.ask("", "", Out, tier="complex", ctx=CallContext(step="s"))
    assert [c["model"] for c in p.calls] == ["claude-haiku-5-5", "claude-opus-5-5"]


def test_cli_command_is_isolated_and_keyless():
    cmd = ClaudeCLIProvider().ask_command("sys", Out, "claude-sonnet-5-5")
    assert cmd[:4] == ["claude", "-p", "--output-format", "json"]
    assert json.loads(cmd[cmd.index("--json-schema") + 1])["properties"]["answer"]["type"] == "integer"
    for flag in ("--strict-mcp-config", "--no-session-persistence", "--setting-sources"):
        assert flag in cmd
    assert cmd[cmd.index("--tools") + 1] == ""


def test_cli_parses_headless_output(monkeypatch):
    seen = {}

    class R:
        stdout = json.dumps({"is_error": False, "structured_output": {"answer": 7}, "total_cost_usd": 0.012,
                             "duration_ms": 2500, "usage": {"input_tokens": 100, "cache_read_input_tokens": 50,
                                                            "output_tokens": 20}})
        stderr = ""

    def fake_run(cmd, **kw):
        seen["env"] = kw["env"]
        return R()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "should-not-pass")
    monkeypatch.setattr("subprocess.run", fake_run)
    led = Ledger()
    assert ClaudeCLIProvider(ledger=led).ask("s", "u", Out, ctx=CallContext(project="p", step="x")).answer == 7
    assert "ANTHROPIC_API_KEY" not in seen["env"]
    row = led.calls("p")[0]
    assert (row["input_tokens"], row["output_tokens"], row["cost_usd"], row["duration_s"]) == (150, 20, 0.012, 2.5)


def test_cli_error_surfaces(monkeypatch):
    class R:
        stdout = json.dumps({"is_error": True, "result": "로그인 필요"})
        stderr = ""

    monkeypatch.setattr("subprocess.run", lambda cmd, **kw: R())
    with pytest.raises(LLMError, match="로그인 필요"):
        ClaudeCLIProvider().ask("s", "u", Out)
