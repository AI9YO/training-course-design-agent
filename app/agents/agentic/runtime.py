"""에이전트 실행기: AI가 도구를 고르고 → 코드가 실행하고 → 결과를 돌려주는 반복.

- live: Claude Agent SDK (Claude Code 로그인 사용, API 키 없음). 도구는 프로세스 안 MCP 서버로 붙인다.
- live·api: 학생·현업 에이전트는 UCA_AGENT_RUNTIME=api(기본)이고 ANTHROPIC_API_KEY가 있으면 Anthropic API를 직접 부른다
  (ApiSession — 에이전트마다 Claude Code 프로세스를 띄우지 않아 메모리 1GB 서버에서도 병렬로 돈다).
- demo·test: 정해진 순서로 도구를 부르는 정책(policy) — AI를 부르지 않는다.
모든 도구 호출은 이유(why)와 함께 Recorder에 남고, LangSmith가 켜져 있으면 같은 내용이 트리로 기록된다.
"""

from __future__ import annotations

import contextlib
import json
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from app.agents.agentic.tracing import Tracer
from app.llm.base import MODELS, CallContext, Provider, Usage
from app.llm.claude_cli import ClaudeCLIProvider
from app.llm.ledger import BudgetExceeded

CLI_WRAPPER = Path(__file__).resolve().parents[2] / "llm" / "claude_noenv.sh"
WHY = {"type": "string", "description": "지금 이 도구를 부르는 이유 한 줄 (무엇을 보고 무엇을 하려는지)"}
NUDGE = "도구를 사용해 작업을 계속하세요. 다 됐으면 finish를 호출하세요."
MAX_NUDGES = 2
SHORT = 300

Policy = Callable[[str, Callable[..., dict]], None]


@dataclass
class Tool:
    name: str
    description: str
    properties: dict = field(default_factory=dict)
    required: list[str] = field(default_factory=list)
    fn: Callable[..., dict] | None = None

    def schema(self) -> dict:
        return {"type": "object", "properties": {"why": WHY, **self.properties}, "required": ["why", *self.required]}


class Toolbox:
    """에이전트 하나가 쓰는 도구 묶음. 하위 클래스가 tools()를 정의한다."""

    agent = "agent"

    def __init__(self) -> None:
        self.finished = False

    def tools(self) -> list[Tool]:  # pragma: no cover - 하위 클래스
        raise NotImplementedError

    def call(self, name: str, args: dict) -> dict:
        tool = next((t for t in self.tools() if t.name == name), None)
        if tool is None or tool.fn is None:
            return {"ok": False, "error": f"없는 도구: {name}"}
        try:
            return tool.fn(**args)
        except TypeError as e:
            return {"ok": False, "error": f"인자 오류: {e}"}
        except Exception as e:  # noqa: BLE001 — 도구 오류는 AI에게 돌려줘 스스로 고치게 한다
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def _short(v: Any) -> Any:
    if isinstance(v, str):
        return v if len(v) <= SHORT else v[:SHORT] + "…"
    if isinstance(v, dict):
        return {k: _short(x) for k, x in list(v.items())[:30]}
    if isinstance(v, list):
        return [_short(x) for x in v[:20]] + (["…"] if len(v) > 20 else [])
    return v


class Recorder:
    """도구 호출·AI 판단 기록. on_step은 매 단계 호출(진행 표시, 취소 확인 — 예외를 던지면 멈춘다)."""

    def __init__(self, agent: str, tracer: Tracer, on_step: Callable[[dict], None] = lambda s: None):
        self.agent, self.tracer, self.on_step = agent, tracer, on_step
        self.steps: list[dict] = []

    def act(self, toolbox: Toolbox, name: str, args: dict) -> dict:
        args = dict(args or {})
        why = str(args.pop("why", ""))
        result = toolbox.call(name, args)
        step = {"agent": self.agent, "n": len(self.steps) + 1, "kind": "tool", "tool": name, "why": why,
                "args": _short(args), "ok": result.get("ok", True) is not False, "result": _short(result)}
        self.steps.append(step)
        self.tracer.log(name, "tool", {"why": why, **args}, result, {"why": why, "agent": self.agent},
                        error=None if step["ok"] else str(result.get("error") or "도구 실패"))
        self.on_step(step)
        return result

    def think(self, text: str, tool_calls: list[dict]) -> None:
        if not text.strip() and not tool_calls:
            return
        step = {"agent": self.agent, "n": len(self.steps) + 1, "kind": "think", "text": _short(text),
                "tool_calls": [c["name"] for c in tool_calls]}
        self.steps.append(step)
        self.tracer.log("AI 판단", "llm", {}, {"text": text, "tool_calls": tool_calls}, {"agent": self.agent})

    def close(self, outputs: dict | None = None, error: str | None = None) -> None:
        """이 에이전트의 LangSmith 기록을 닫는다 (닫지 않으면 화면에 '실행 중'으로 남는다)."""
        self.tracer.end({"steps": len(self.steps), **(outputs or {})}, error=error)

    @contextlib.asynccontextmanager
    async def closing(self):
        """async with 안에서 끝나면(오류 포함) 기록을 닫는다."""
        try:
            yield self
        except BaseException as e:
            self.close(error=f"{type(e).__name__}: {e}")
            raise
        self.close()


class Session:
    """send()로 메시지를 보내면 에이전트가 도구를 쓰며 일하다가 멈춘다. 같은 세션에 다시 보내면 대화가 이어진다."""

    def __init__(self, toolbox: Toolbox, recorder: Recorder, provider: Provider, ctx: CallContext):
        self.toolbox, self.recorder, self.provider, self.ctx = toolbox, recorder, provider, ctx
        self.stop_reason = ""

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc) -> None:
        return None

    async def send(self, message: str) -> None:  # pragma: no cover - 하위 클래스
        raise NotImplementedError

    def _budget(self) -> None:
        if self.provider.ledger:
            self.provider.ledger.ensure_budget(self.ctx.project, self.ctx.run_id)

    def _record(self, usage: Usage, error: str | None = None) -> None:
        self.recorder.tracer.usage(usage.model, usage.input_tokens, usage.output_tokens, usage.cost_usd,
                                   usage.duration_s, error)
        if self.provider.ledger:
            self.provider.ledger.record(project=self.ctx.project, step=self.ctx.step, run_id=self.ctx.run_id,
                                        provider=self.provider.name, usage=usage, error=error)


class ScriptedSession(Session):
    """시연·테스트: policy(message, act)가 도구를 차례로 부른다. act(name, **args)."""

    def __init__(self, toolbox: Toolbox, recorder: Recorder, provider: Provider, ctx: CallContext, policy: Policy):
        super().__init__(toolbox, recorder, provider, ctx)
        self.policy = policy

    async def send(self, message: str) -> None:
        self._budget()
        self.policy(message, lambda tool, /, **args: self.recorder.act(self.toolbox, tool, args))
        self._record(Usage(model="mock", cost_usd=getattr(self.provider, "cost_per_call", 0.0)))
        if not self.toolbox.finished:
            self.stop_reason = "정책이 finish 없이 끝남"


class ClaudeSession(Session):
    """Claude Agent SDK 세션. 도구는 프로세스 안 MCP 서버로 붙이고, 내장 도구(Bash·파일 등)는 모두 끈다."""

    def __init__(self, toolbox: Toolbox, recorder: Recorder, provider: ClaudeCLIProvider, ctx: CallContext,
                 system: str, tier: str = "default", max_turns: int = 90):
        super().__init__(toolbox, recorder, provider, ctx)
        self.system, self.model, self.max_turns = system, MODELS[tier], max_turns
        self.client = None
        self.abort: BaseException | None = None

    def _wrap(self, t: Tool):
        from claude_agent_sdk import tool as sdk_tool

        async def handler(args: dict) -> dict:
            try:
                res = self.recorder.act(self.toolbox, t.name, args)
            except Exception as e:  # noqa: BLE001 — 취소·예산 초과: 기록하고 세션을 멈춘다
                self.abort = e
                if self.client is not None:
                    await self.client.interrupt()
                res = {"ok": False, "error": "작업이 중단됐어요."}
            return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, default=str)}]}

        return sdk_tool(t.name, t.description, t.schema())(handler)

    async def __aenter__(self) -> Self:
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, create_sdk_mcp_server

        server = "uca"
        tools = self.toolbox.tools()
        ledger = self.provider.ledger
        remaining = None
        if ledger and ledger.run_limit is not None and self.ctx.run_id:
            remaining = max(ledger.run_limit - ledger.spent(self.ctx.project, self.ctx.run_id), 0.01)
        opts = ClaudeAgentOptions(
            system_prompt=self.system, mcp_servers={server: create_sdk_mcp_server(server, tools=[self._wrap(t) for t in tools])},
            tools=[], allowed_tools=[f"mcp__{server}__{t.name}" for t in tools], strict_mcp_config=True,
            setting_sources=[], model=self.model, max_turns=self.max_turns, cli_path=str(CLI_WRAPPER),
            cwd=tempfile.gettempdir(), permission_mode="bypassPermissions", effort=self.provider.effort,
            max_budget_usd=remaining, env={"UCA_CLAUDE_BIN": self.provider.binary},
        )
        self.client = ClaudeSDKClient(options=opts)
        await self.client.connect()
        return self

    async def __aexit__(self, *exc) -> None:
        if self.client is not None:
            with contextlib.suppress(Exception):
                await self.client.disconnect()

    async def send(self, message: str) -> None:
        from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolUseBlock

        msg = message
        for _ in range(MAX_NUDGES + 1):
            self._budget()
            start = time.monotonic()
            await self.client.query(msg)
            async for m in self.client.receive_response():
                if isinstance(m, AssistantMessage):
                    text = "\n".join(b.text for b in m.content if isinstance(b, TextBlock))
                    calls = [{"name": b.name.split("__")[-1], "input": b.input} for b in m.content if isinstance(b, ToolUseBlock)]
                    self.recorder.think(text, calls)
                elif isinstance(m, ResultMessage):
                    u = m.usage or {}
                    self._record(Usage(
                        model=self.model,
                        input_tokens=int(u.get("input_tokens", 0)) + int(u.get("cache_read_input_tokens", 0))
                        + int(u.get("cache_creation_input_tokens", 0)),
                        output_tokens=int(u.get("output_tokens", 0)), cost_usd=float(m.total_cost_usd or 0),
                        duration_s=(m.duration_ms or 0) / 1000 or time.monotonic() - start),
                        error=None if not m.is_error else (m.subtype or "error"))
                    if m.subtype == "error_max_budget_usd":
                        self.stop_reason = "예산 상한"
                    elif m.subtype == "error_max_turns":
                        self.stop_reason = f"최대 {self.max_turns}단계"
                    elif m.is_error:
                        self.stop_reason = f"AI 오류: {m.subtype}"
            if self.abort is not None:
                raise self.abort
            if self.stop_reason == "예산 상한" and self.provider.ledger:
                ledger = self.provider.ledger
                raise BudgetExceeded("실행", ledger.spent(self.ctx.project, self.ctx.run_id), ledger.run_limit or 0)
            if self.toolbox.finished or self.stop_reason:
                return
            msg = NUDGE
        self.stop_reason = self.stop_reason or "AI가 도구를 더 부르지 않음"


class ApiSession(Session):
    """Anthropic API(AsyncAnthropic)를 직접 부르는 세션 — Claude Code 프로세스를 띄우지 않는다 (메모리 1GB 서버에서 병렬 실행용).

    ClaudeSession과 같은 약속: send()마다 도구를 쓰다 멈추고, stop_reason·recorder(think/act)·_record(Usage)·MAX_NUDGES 재촉을 그대로 따른다.
    대화(messages)는 세션 안에 쌓여 같은 세션에 다시 send하면 이어진다. 응답의 content(thinking 블록 포함)는 바꾸지 않고 되돌려 보낸다.
    """

    name = "anthropic_api"
    MAX_TOKENS = 16000
    client_factory: Callable[[], Any] | None = None     # 테스트가 가짜 클라이언트를 넣는 자리

    def __init__(self, toolbox: Toolbox, recorder: Recorder, provider: ClaudeCLIProvider, ctx: CallContext,
                 system: str, tier: str = "default", max_turns: int = 90):
        super().__init__(toolbox, recorder, provider, ctx)
        self.system, self.model, self.max_turns = system, MODELS[tier], max_turns
        self.effort = getattr(provider, "effort", "medium")
        self.client = None
        self.abort: BaseException | None = None
        self.messages: list[dict] = []
        tools = [{"name": t.name, "description": t.description, "input_schema": t.schema()} for t in toolbox.tools()]
        if tools:
            tools[-1] = {**tools[-1], "cache_control": {"type": "ephemeral"}}    # 도구 정의까지 캐시
        self.tools = tools

    async def __aenter__(self) -> Self:
        if self.client_factory is not None:
            self.client = self.client_factory()
        else:
            from anthropic import AsyncAnthropic

            from app import config

            self.client = AsyncAnthropic(max_retries=config.API_MAX_RETRIES)   # 키는 ANTHROPIC_API_KEY 환경 변수에서
        return self

    async def __aexit__(self, *exc) -> None:
        close = getattr(self.client, "close", None)
        if close is not None:
            with contextlib.suppress(Exception):
                await close()

    def _record(self, usage: Usage, error: str | None = None) -> None:
        self.recorder.tracer.usage(usage.model, usage.input_tokens, usage.output_tokens, usage.cost_usd,
                                   usage.duration_s, error)
        if self.provider.ledger:
            self.provider.ledger.record(project=self.ctx.project, step=self.ctx.step, run_id=self.ctx.run_id,
                                        provider=self.name, usage=usage, error=error)

    def _over_budget(self) -> bool:
        ledger = self.provider.ledger
        if not ledger or ledger.run_limit is None or not self.ctx.run_id:
            return False
        return ledger.spent(self.ctx.project, self.ctx.run_id) >= ledger.run_limit

    async def _turns(self) -> None:
        """도구를 부르지 않을 때까지(또는 멈출 때까지) API 호출 → 도구 실행을 반복한다."""
        from app.llm.pricing import cost_usd

        for _ in range(self.max_turns):
            start = time.monotonic()
            try:
                resp = await self.client.messages.create(
                    model=self.model, max_tokens=self.MAX_TOKENS, tools=self.tools, messages=self.messages,
                    system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                    cache_control={"type": "ephemeral"},            # 늘어나는 대화 앞부분도 캐시
                    output_config={"effort": self.effort})
            except Exception as e:  # noqa: BLE001 — 재시도(max_retries) 뒤에도 실패: 기록하고 세션을 멈춘다
                self._record(Usage(model=self.model, duration_s=time.monotonic() - start), error=f"{type(e).__name__}: {e}"[:300])
                self.stop_reason = f"AI 오류: {type(e).__name__}"
                return
            u = resp.usage
            read, write = int(u.cache_read_input_tokens or 0), int(u.cache_creation_input_tokens or 0)
            cost = cost_usd(self.model, int(u.input_tokens or 0), int(u.output_tokens or 0), read, write)
            self._record(Usage(model=self.model, input_tokens=int(u.input_tokens or 0) + read + write,
                               output_tokens=int(u.output_tokens or 0), cost_usd=cost or 0.0,
                               duration_s=time.monotonic() - start),
                         error=None if resp.stop_reason != "refusal" else "refusal")
            blocks = list(resp.content)
            text = "\n".join(b.text for b in blocks if b.type == "text")
            calls = [b for b in blocks if b.type == "tool_use"]
            self.recorder.think(text, [{"name": b.name, "input": b.input} for b in calls])
            self.messages.append({"role": "assistant",
                                  "content": [b.model_dump(mode="json", exclude_none=True) for b in blocks]})
            if resp.stop_reason == "refusal":
                self.stop_reason = "AI 오류: refusal"
                return
            if self._over_budget():
                self.stop_reason = "예산 상한"
                return
            if resp.stop_reason != "tool_use" or not calls:
                return
            results = []
            for b in calls:
                if self.abort is None:
                    try:
                        res = self.recorder.act(self.toolbox, b.name, dict(b.input or {}))
                    except Exception as e:  # noqa: BLE001 — 취소·예산 초과: 기록하고 세션을 멈춘다
                        self.abort = e
                        res = {"ok": False, "error": "작업이 중단됐어요."}
                else:
                    res = {"ok": False, "error": "작업이 중단됐어요."}
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": json.dumps(res, ensure_ascii=False, default=str)})
            self.messages.append({"role": "user", "content": results})
            if self.abort is not None:
                return
        self.stop_reason = f"최대 {self.max_turns}단계"

    async def send(self, message: str) -> None:
        msg = message
        for _ in range(MAX_NUDGES + 1):
            self._budget()
            self.messages.append({"role": "user", "content": msg})
            await self._turns()
            if self.abort is not None:
                raise self.abort
            if self.stop_reason == "예산 상한" and self.provider.ledger:
                ledger = self.provider.ledger
                raise BudgetExceeded("실행", ledger.spent(self.ctx.project, self.ctx.run_id), ledger.run_limit or 0)
            if self.toolbox.finished or self.stop_reason:
                return
            msg = NUDGE
        self.stop_reason = self.stop_reason or "AI가 도구를 더 부르지 않음"


def api_runtime() -> bool:
    """학생·현업 에이전트를 API 방식으로 돌릴지: UCA_AGENT_RUNTIME=api이고 ANTHROPIC_API_KEY가 있을 때."""
    import os

    from app import config

    return config.AGENT_RUNTIME == "api" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def open_session(provider: Provider, toolbox: Toolbox, recorder: Recorder, ctx: CallContext, *, system: str,
                 tier: str, max_turns: int, policy: Policy | None, api: bool = False) -> Session:
    """api=True인 에이전트(학생·현업)는 api_runtime()이면 ApiSession, 아니면 ClaudeSession. 시연·테스트 공급자는 정책으로."""
    if isinstance(provider, ClaudeCLIProvider):
        if api and api_runtime():
            return ApiSession(toolbox, recorder, provider, ctx, system, tier, max_turns)
        return ClaudeSession(toolbox, recorder, provider, ctx, system, tier, max_turns)
    if policy is None:
        raise RuntimeError(f"{toolbox.agent}: 시연·테스트 공급자에는 도구 호출 정책(policy)이 필요해요")
    return ScriptedSession(toolbox, recorder, provider, ctx, policy)
