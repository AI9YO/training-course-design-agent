"""고정 응답 공급자 (시연·테스트). 단계(step)별로 응답 JSON을 미리 넣어 둔다."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.llm.base import AgentResult, CallContext, LLMError, Provider, T, Tier, Usage


class MockProvider(Provider):
    name = "mock"

    def __init__(self, responses: dict[str, Any | Path] | None = None, ledger=None, cost_per_call: float = 0.0):
        super().__init__(ledger)
        self.responses = dict(responses or {})
        self.cost_per_call = cost_per_call
        self.calls: list[dict] = []
        self._local = threading.local()
        self._lock = threading.Lock()

    @property
    def _step(self) -> str:
        return getattr(self._local, "step", "-")

    @_step.setter
    def _step(self, v: str) -> None:
        self._local.step = v

    def ask(self, system: str, user: str, schema: type[T], tier: Tier = "default",
            ctx: CallContext | None = None) -> T:
        self._step = (ctx or CallContext()).step
        return super().ask(system, user, schema, tier, ctx)

    def _response(self, system: str = "", user: str = "") -> Any:
        """단계 이름이 정확히 없으면 ':' 앞 접두어로 찾는다(persona:nonmajor → persona). 함수면 호출한다."""
        key = self._step if self._step in self.responses else self._step.split(":")[0]
        if key not in self.responses:
            raise LLMError(f"mock 응답 없음: 단계 '{self._step}'")
        r = self.responses[key]
        if callable(r):
            return r(self._step, system, user)
        return json.loads(Path(r).read_text(encoding="utf-8")) if isinstance(r, Path) else r

    def _ask(self, system: str, user: str, schema: type[BaseModel], model: str) -> tuple[dict, Usage]:
        with self._lock:
            self.calls.append({"step": self._step, "model": model, "system": system, "user": user})
        return self._response(system, user), Usage(model=model, cost_usd=self.cost_per_call)

    def _agent(self, system: str, user: str, tools: list[str], model: str) -> AgentResult:
        self.calls.append({"step": self._step, "model": model, "tools": tools})
        return AgentResult(text=str(self._response()), usage=Usage(model=model, cost_usd=self.cost_per_call))
