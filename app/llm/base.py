"""LLM 공급자 인터페이스 (설계서 §5.4).

구현체는 claude_cli(Claude Code 헤드리스, 유일한 실제 공급자)와 mock 둘뿐이다.
앱은 API 키를 읽거나 저장하지 않는다.
"""

from __future__ import annotations

import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal, TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.ledger import Ledger

Tier = Literal["quick", "default", "complex", "generator"]
T = TypeVar("T", bound=BaseModel)

# 등급별 모델. 서버에서는 환경 변수로 바꿔 시험한다 (Claude 모델만 가능: 에이전트가 Claude Code 위에서 돈다).
MODELS: dict[str, str] = {
    "quick": os.environ.get("UCA_MODEL_QUICK") or "claude-haiku-5-5",        # 학생 에이전트
    "default": os.environ.get("UCA_MODEL_DEFAULT") or "claude-sonnet-5-5",   # 생성·현업·마무리
    "complex": os.environ.get("UCA_MODEL_COMPLEX") or "claude-opus-5-5",
}
# 생성 에이전트 전용 (모델별 비교용, 2026-12-26). 비우면 default를 쓴다 — 현업·검증·마무리는 default 그대로
MODELS["generator"] = os.environ.get("UCA_MODEL_GENERATOR") or MODELS["default"]


class LLMError(RuntimeError):
    """화면에 그대로 보여 줄 수 있는 오류 문장."""


@dataclass
class Usage:
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0          # 헤드리스 결과의 환산 비용 (구독 사용이라 실제 청구액 아님)
    duration_s: float = 0.0


@dataclass
class AgentResult:
    text: str
    usage: Usage
    raw: dict = field(default_factory=dict)


@dataclass
class CallContext:
    project: str = "-"
    step: str = "-"
    run_id: str | None = None


class Provider(ABC):
    name: str = "base"

    def __init__(self, ledger: Ledger | None = None):
        self.ledger = ledger

    def ask(self, system: str, user: str, schema: type[T], tier: Tier = "default",
            ctx: CallContext | None = None) -> T:
        """구조화 출력, 도구 없음. 결과는 pydantic으로 다시 검증한다."""
        ctx = ctx or CallContext()
        model = MODELS[tier]
        if self.ledger:
            self.ledger.ensure_budget(ctx.project, ctx.run_id)
        start = time.monotonic()
        try:
            data, usage = self._ask(system, user, schema, model)
            result = schema.model_validate(data)
        except ValidationError as e:
            self._record(ctx, Usage(model=model, duration_s=time.monotonic() - start),
                         f"schema: {e.error_count()} errors")
            raise LLMError(f"AI 응답 형식이 맞지 않아요({e.error_count()}개 항목). 다시 시도해 주세요.") from e
        except LLMError as e:
            self._record(ctx, Usage(model=model, duration_s=time.monotonic() - start), str(e)[:300])
            raise
        self._record(ctx, usage, None)
        return result

    def agent(self, system: str, user: str, tools: list[str], tier: Tier = "default",
              ctx: CallContext | None = None) -> AgentResult:
        """도구 사용 호출 (c5b, c6b — Phase 2·3)."""
        ctx = ctx or CallContext()
        if self.ledger:
            self.ledger.ensure_budget(ctx.project, ctx.run_id)
        res = self._agent(system, user, tools, MODELS[tier])
        self._record(ctx, res.usage, None)
        return res

    def _record(self, ctx: CallContext, usage: Usage, error: str | None) -> None:
        if self.ledger:
            self.ledger.record(project=ctx.project, step=ctx.step, run_id=ctx.run_id, provider=self.name,
                               usage=usage, error=error)

    @abstractmethod
    def _ask(self, system: str, user: str, schema: type[BaseModel], model: str) -> tuple[dict, Usage]: ...

    @abstractmethod
    def _agent(self, system: str, user: str, tools: list[str], model: str) -> AgentResult: ...
