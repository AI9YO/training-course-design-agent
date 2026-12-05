"""유일한 실제 공급자: Claude Code 헤드리스 `claude -p` (설계서 §5.4, Q3 결정).

이식 출처: 이익준 core._parse_cli (`--json-schema` 구조화 출력).
기본은 구독 로그인(API 키를 쓰지 않음)이고, UCA_CLAUDE_AUTH=api_key면 ANTHROPIC_API_KEY로 과금한다(서버 배포용).
빈 임시 폴더에서 설정·플러그인·MCP 없이 실행해 CLAUDE.md나 훅이 프롬프트에 끼어들지 않게 한다.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time

from pydantic import BaseModel

from app import config
from app.llm.base import AgentResult, LLMError, Provider, Usage

ISOLATION = ["--setting-sources", "local", "--strict-mcp-config", "--no-session-persistence"]
# 구독 모드에서 헤드리스 호출이 API 키 과금으로 새지 않도록 자식 프로세스 환경에서 키 변수를 지운다
_STRIP_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY")


_SLOTS = threading.BoundedSemaphore(int(os.environ.get("UCA_MAX_CONCURRENCY", "4")))


class ClaudeCLIProvider(Provider):
    name = "claude_cli"

    def __init__(self, ledger=None, binary: str = "claude", effort: str = "medium", timeout_s: int = 600):
        super().__init__(ledger)
        self.binary, self.effort, self.timeout_s = binary, effort, timeout_s

    def ask_command(self, system: str, schema: type[BaseModel], model: str) -> list[str]:
        return [
            self.binary, "-p", "--output-format", "json",
            "--json-schema", json.dumps(schema.model_json_schema(), ensure_ascii=False),
            "--model", model, "--effort", self.effort, "--tools", "", "--system-prompt", system,
            *ISOLATION,
        ]

    def agent_command(self, system: str, tools: list[str], model: str) -> list[str]:
        return [
            self.binary, "-p", "--output-format", "json", "--model", model, "--effort", self.effort,
            "--tools", ",".join(tools), "--allowedTools", ",".join(tools), "--system-prompt", system,
            *ISOLATION,
        ]

    def _run(self, cmd: list[str], user: str) -> tuple[dict, float]:
        strip = () if config.CLAUDE_AUTH == "api_key" else _STRIP_ENV
        env = {k: v for k, v in os.environ.items() if k not in strip}
        start = time.monotonic()
        try:
            with _SLOTS:  # 모든 작업 합산 동시 호출 상한
                r = subprocess.run(cmd, check=False, input=user, capture_output=True, text=True, encoding="utf-8",
                                   cwd=tempfile.gettempdir(), timeout=self.timeout_s, env=env)
        except FileNotFoundError as e:
            raise LLMError("AI 엔진(Claude Code)이 이 서버에 설치돼 있지 않아요. 관리자에게 설치·로그인을 요청한 뒤 다시 시도해 주세요.") from e
        except subprocess.TimeoutExpired as e:
            raise LLMError(f"AI 응답이 {self.timeout_s // 60}분 안에 오지 않았어요. 요청이 몰렸을 수 있어요. 잠시 뒤 다시 시도해 주세요.") from e
        try:
            out = json.loads(r.stdout)
        except json.JSONDecodeError as e:
            raise LLMError(f"Claude Code 실행 실패: {(r.stderr or r.stdout)[:300]}") from e
        if out.get("is_error"):
            raise LLMError(f"Claude Code 오류: {str(out.get('result'))[:300]}")
        return out, time.monotonic() - start

    @staticmethod
    def usage_from(out: dict, model: str, elapsed: float) -> Usage:
        u = out.get("usage") or {}
        return Usage(
            model=model,
            input_tokens=int(u.get("input_tokens", 0)) + int(u.get("cache_read_input_tokens", 0))
            + int(u.get("cache_creation_input_tokens", 0)),
            output_tokens=int(u.get("output_tokens", 0)),
            cost_usd=float(out.get("total_cost_usd", 0) or 0),
            duration_s=(out["duration_ms"] / 1000) if out.get("duration_ms") else elapsed,
        )

    def _ask(self, system: str, user: str, schema: type[BaseModel], model: str) -> tuple[dict, Usage]:
        out, elapsed = self._run(self.ask_command(system, schema, model), user)
        if "structured_output" not in out:
            raise LLMError(f"AI가 정해진 형식으로 답하지 않았어요. 다시 시도해 주세요. (응답 앞부분: {str(out.get('result'))[:200]})")
        return out["structured_output"], self.usage_from(out, model, elapsed)

    def _agent(self, system: str, user: str, tools: list[str], model: str) -> AgentResult:
        out, elapsed = self._run(self.agent_command(system, tools, model), user)
        return AgentResult(text=str(out.get("result", "")), usage=self.usage_from(out, model, elapsed), raw=out)
