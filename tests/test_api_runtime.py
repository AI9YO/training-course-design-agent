"""학생·현업 에이전트의 API 방식 세션(ApiSession): 가짜 Anthropic 클라이언트로 도구 반복이 끝까지 도는지 확인한다.

가짜 클라이언트는 시연 정책(policies.py)이 부르는 도구 순서를 그대로 tool_use로 돌려준다 —
같은 편성표·같은 도구라 결과가 같고, 마지막에 도구 없이 끝낸다.
"""

from __future__ import annotations

import asyncio
import copy

import pytest
from anthropic.types import Message

from app.agents.agentic import policies as pol
from app.agents.agentic import runtime as rt
from app.agents.agentic.generator import GeneratorToolbox
from app.agents.agentic.learner import LearnerToolbox
from app.agents.agentic.practitioner import PractitionerToolbox
from app.agents.agentic.tracing import Tracer
from app.core import agent_checks as ac
from app.core.models import PersonaSpec
from app.demo import demo_conditions
from app.llm import CallContext, ClaudeCLIProvider, Ledger, MockProvider
from app.llm.ledger import BudgetExceeded


def _curriculum():
    gen = GeneratorToolbox(demo_conditions(), [])
    pol.generator_policy(gen)("생성", lambda tool, /, **a: gen.call(tool, {k: v for k, v in a.items() if k != "why"}))
    assert gen.finished
    return gen.cur


def _script(make_toolbox, policy_of) -> list[tuple[str, dict]]:
    """정책이 부르는 도구 순서를 따로 만든 도구 묶음에서 미리 뽑는다 (why 포함)."""
    tb = make_toolbox()
    calls: list[tuple[str, dict]] = []

    def act(tool, /, **args):
        calls.append((tool, copy.deepcopy(args)))
        return tb.call(tool, {k: v for k, v in args.items() if k != "why"})

    policy_of(tb)("시작", act)
    return calls


def _msg(n: int, content: list[dict], stop: str, usage=None) -> Message:
    return Message.model_validate({"id": f"m{n}", "type": "message", "role": "assistant", "model": "x", "content": content,
                                   "stop_reason": stop, "stop_sequence": None,
                                   "usage": usage or {"input_tokens": 100, "output_tokens": 20,
                                                      "cache_read_input_tokens": 50, "cache_creation_input_tokens": 10}})


class FakeClient:
    """messages.create(**kw) → 정해 둔 도구 호출을 하나씩, 다 쓰면 도구 없이 끝낸다."""

    def __init__(self, calls: list[tuple[str, dict]], text_first: bool = False):
        self.calls, self.requests, self.closed = list(calls), [], False
        self.text_first = text_first
        self.messages = self

    async def create(self, **kw):
        self.requests.append(copy.deepcopy(kw))
        n = len(self.requests)
        if self.text_first and n == 1:                     # 도구 없이 끝내면 재촉(NUDGE)을 받아야 한다
            return _msg(n, [{"type": "text", "text": "생각만 했어요"}], "end_turn")
        if self.calls:
            name, args = self.calls.pop(0)
            return _msg(n, [{"type": "text", "text": f"{name} 부름"},
                            {"type": "tool_use", "id": f"t{n}", "name": name, "input": args}], "tool_use")
        return _msg(n, [{"type": "text", "text": "끝"}], "end_turn")

    async def close(self):
        self.closed = True


def _session(toolbox, client, provider, tier, max_turns=200, ctx=None):
    rec = rt.Recorder(toolbox.agent, Tracer())
    s = rt.ApiSession(toolbox, rec, provider, ctx or CallContext(project="p", step="agent:test"), "시스템 프롬프트", tier, max_turns)
    s.client_factory = lambda: client
    return s, rec


async def _run(session, message):
    async with session as s:
        await s.send(message)


def test_learner_runs_to_finish_in_api_mode():
    cur, c = _curriculum(), demo_conditions()
    p = PersonaSpec(id="n", name="비전공자", profile="코딩 처음", knows=[], doesnt_know=["프로그래밍"])
    calls = _script(lambda: LearnerToolbox(cur, c, p), pol.student_policy)
    tb, client, ledger = LearnerToolbox(cur, c, p), FakeClient(calls), Ledger()
    s, rec = _session(tb, client, MockProvider(ledger=ledger), "quick")
    asyncio.run(_run(s, "수강을 시작하세요."))
    assert tb.finished and s.stop_reason == ""
    assert [st["tool"] for st in rec.steps if st["kind"] == "tool"] == [n for n, _ in calls]
    assert client.closed
    req = client.requests[0]
    assert req["model"] == "claude-haiku-5-5"                                    # quick = 학생 모델
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"}           # system 캐시
    assert req["tools"][-1]["cache_control"] == {"type": "ephemeral"}           # 도구 마지막 항목 캐시
    assert all("cache_control" not in t for t in req["tools"][:-1])
    assert req["tools"][0]["input_schema"]["required"][0] == "why"              # 기존 도구 정의 그대로
    # 도구 결과가 tool_use id에 맞춰 돌아가고, 앞 응답(content)은 바꾸지 않고 대화에 남는다
    second = client.requests[1]["messages"]
    assert second[1]["role"] == "assistant" and second[1]["content"][1]["type"] == "tool_use"
    assert second[2]["content"][0]["tool_use_id"] == "t1"
    total = ledger.spent("p")
    assert total > 0 and ledger.calls("p")[0]["provider"] == "anthropic_api"   # usage로 비용 기록


def test_practitioner_runs_to_finish_in_api_mode():
    cur, c = _curriculum(), demo_conditions()
    report = ac.run_all(cur, c, [])
    calls = _script(lambda: PractitionerToolbox(cur, c, report), pol.practitioner_policy)
    tb, client = PractitionerToolbox(cur, c, report), FakeClient(calls)
    s, _ = _session(tb, client, MockProvider(ledger=Ledger()), "default")
    asyncio.run(_run(s, "검토를 시작하세요."))
    assert tb.finished and s.stop_reason == ""
    assert client.requests[0]["model"] == "claude-sonnet-5-5"                   # default = 현업 모델
    assert tb.result()["finished"]


def test_nudge_max_turns_and_budget():
    cur, c = _curriculum(), demo_conditions()
    p = PersonaSpec(id="n", name="n", profile="p")
    calls = _script(lambda: LearnerToolbox(cur, c, p), pol.student_policy)
    # 도구 없이 끝내면 재촉해서 이어 간다 (MAX_NUDGES)
    tb, client = LearnerToolbox(cur, c, p), FakeClient(calls, text_first=True)
    s, _ = _session(tb, client, MockProvider(), "quick")
    asyncio.run(_run(s, "시작"))
    assert tb.finished and client.requests[1]["messages"][-1] == {"role": "user", "content": rt.NUDGE}
    # 단계 상한
    tb, client = LearnerToolbox(cur, c, p), FakeClient(calls)
    s, _ = _session(tb, client, MockProvider(), "quick", max_turns=3)
    asyncio.run(_run(s, "시작"))
    assert s.stop_reason == "최대 3단계" and not tb.finished
    # 실행 예산을 넘으면 '예산 상한'으로 멈추고 BudgetExceeded
    ledger = Ledger(run_limit=0.00001)
    tb, client = LearnerToolbox(cur, c, p), FakeClient(calls)
    s, _ = _session(tb, client, MockProvider(ledger=ledger), "quick", ctx=CallContext(project="p", step="s", run_id="r"))
    with pytest.raises(BudgetExceeded):
        asyncio.run(_run(s, "시작"))
    assert s.stop_reason == "예산 상한" and len(client.requests) == 1


def test_tool_exception_aborts_session():
    """도구 실행 중 예외(취소·예산 초과)는 abort에 담고 세션을 멈춘 뒤 다시 던진다."""
    cur, c = _curriculum(), demo_conditions()
    p = PersonaSpec(id="n", name="n", profile="p")
    calls = _script(lambda: LearnerToolbox(cur, c, p), pol.student_policy)
    tb, client = LearnerToolbox(cur, c, p), FakeClient(calls)
    s, rec = _session(tb, client, MockProvider(), "quick")

    tools_seen = []

    def cancel(step):
        tools_seen.append(step["tool"])
        if len(tools_seen) == 2:                       # 두 번째 도구 실행 때 취소
            raise RuntimeError("취소됨")

    rec.on_step = cancel
    with pytest.raises(RuntimeError, match="취소됨"):
        asyncio.run(_run(s, "시작"))
    assert len(client.requests) == 2 and isinstance(s.abort, RuntimeError)


def test_open_session_picks_runtime(monkeypatch):
    """학생·현업(api=True)은 api 모드이고 키가 있을 때만 ApiSession. 생성 에이전트는 그대로 cli."""
    from app import config

    cur, c = _curriculum(), demo_conditions()
    tb = LearnerToolbox(cur, c, PersonaSpec(id="n", name="n", profile="p"))
    cli, rec, ctx = ClaudeCLIProvider(), rt.Recorder("a", Tracer()), CallContext()
    kw = {"system": "s", "tier": "quick", "max_turns": 5, "policy": None}
    monkeypatch.setattr(config, "AGENT_RUNTIME", "api")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert isinstance(rt.open_session(cli, tb, rec, ctx, api=True, **kw), rt.ApiSession)
    assert isinstance(rt.open_session(cli, tb, rec, ctx, **kw), rt.ClaudeSession)           # 생성·검증 (api 아님)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert isinstance(rt.open_session(cli, tb, rec, ctx, api=True, **kw), rt.ClaudeSession)  # 키 없으면 cli
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(config, "AGENT_RUNTIME", "cli")
    assert isinstance(rt.open_session(cli, tb, rec, ctx, api=True, **kw), rt.ClaudeSession)
    with pytest.raises(RuntimeError):                                                         # mock 공급자는 정책 필요
        rt.open_session(MockProvider(), tb, rec, ctx, api=True, **kw)


def test_pipeline_uses_separate_semaphore_for_api(monkeypatch):
    from app import config
    from app.agents.agentic.pipeline import AgentInputs, Pipeline

    monkeypatch.setattr(config, "API_CONCURRENCY", 8)
    pipe = Pipeline(MockProvider(), AgentInputs(conditions=demo_conditions(), rules=[], roster=[], threshold=3.0),
                    lambda s: CallContext(), lambda m: None)
    api = rt.ApiSession.__new__(rt.ApiSession)
    assert pipe._sem_for(api) is pipe.api_sem and pipe.api_sem._value == 8
    assert pipe._sem_for(object()) is pipe.sem
