"""Claude 인증 방식: 구독 모드는 API 키를 지우고, api_key 모드는 그대로 넘긴다."""

import os
import subprocess
from pathlib import Path

WRAPPER = Path(__file__).resolve().parents[1] / "app" / "llm" / "claude_noenv.sh"


def _run(auth: str | None) -> str:
    env = {"PATH": os.environ["PATH"], "ANTHROPIC_API_KEY": "sk-test", "UCA_CLAUDE_BIN": "sh"}
    if auth:
        env["UCA_CLAUDE_AUTH"] = auth
    r = subprocess.run(["sh", str(WRAPPER), "-c", 'echo "key=${ANTHROPIC_API_KEY:-}"'],
                       capture_output=True, text=True, env=env, check=True)
    return r.stdout.strip()


def test_wrapper_strips_key_by_default():
    assert _run(None) == "key="
    assert _run("subscription") == "key="


def test_wrapper_keeps_key_in_api_key_mode():
    assert _run("api_key") == "key=sk-test"


def test_cli_provider_env(monkeypatch):
    from app import config
    from app.llm import claude_cli

    captured = {}

    def fake_run(cmd, **kw):
        captured["env"] = kw["env"]
        return subprocess.CompletedProcess(cmd, 0, stdout='{"result": "ok"}', stderr="")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setattr(claude_cli.subprocess, "run", fake_run)
    p = claude_cli.ClaudeCLIProvider()
    monkeypatch.setattr(config, "CLAUDE_AUTH", "subscription")
    p._run(["claude"], "hi")
    assert "ANTHROPIC_API_KEY" not in captured["env"]
    monkeypatch.setattr(config, "CLAUDE_AUTH", "api_key")
    p._run(["claude"], "hi")
    assert captured["env"]["ANTHROPIC_API_KEY"] == "sk-test"
