"""LangSmith 실행 기록 (선택). 에이전트가 어떤 도구를 왜 골랐는지 트리로 본다.

켜는 법: 서버를 띄우기 전에 셸에서
    export LANGSMITH_TRACING=true
    export LANGSMITH_API_KEY=<키>
    export LANGSMITH_PROJECT=curriculum-agent   # 선택
키가 없거나 langsmith가 없으면 아무것도 보내지 않고 그대로 동작한다. 기록 실패가 작업을 멈추게 하지 않는다.
주의: 켜면 편성표·도구 입출력이 LangSmith(외부 서비스)로 전송된다.
"""

from __future__ import annotations

import contextlib
import os
from typing import Any

try:  # pragma: no cover - 설치 여부에 따라
    from langsmith.run_trees import RunTree
except ImportError:  # pragma: no cover
    RunTree = None  # type: ignore[assignment]

MAX_TEXT = 4000


def enabled() -> bool:
    return (RunTree is not None and os.environ.get("LANGSMITH_TRACING", "").lower() == "true"
            and bool(os.environ.get("LANGSMITH_API_KEY")))


def _clip(v: Any) -> Any:
    if isinstance(v, str):
        return v if len(v) <= MAX_TEXT else v[:MAX_TEXT] + "…"
    if isinstance(v, dict):
        return {k: _clip(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_clip(x) for x in v[:200]]
    return v


class Tracer:
    """RunTree 감싸개. 꺼져 있으면 모든 메서드가 아무것도 하지 않는다."""

    def __init__(self, run: Any = None):
        self.run = run

    @classmethod
    def root(cls, name: str, inputs: dict, metadata: dict | None = None, tags: list[str] | None = None) -> Tracer:
        if not enabled():
            return cls()
        try:
            run = RunTree(name=name, run_type="chain", inputs=_clip(inputs), tags=tags or [],
                          extra={"metadata": metadata or {}},
                          project_name=os.environ.get("LANGSMITH_PROJECT", "curriculum-agent"))
            run.post()
            return cls(run)
        except Exception:  # noqa: BLE001 — 기록 실패는 무시
            return cls()

    def child(self, name: str, run_type: str = "chain", inputs: dict | None = None,
              metadata: dict | None = None) -> Tracer:
        if self.run is None:
            return Tracer()
        try:
            c = self.run.create_child(name=name, run_type=run_type, inputs=_clip(inputs or {}),
                                      extra={"metadata": metadata or {}})
            c.post()
            return Tracer(c)
        except Exception:  # noqa: BLE001
            return Tracer()

    def end(self, outputs: dict | None = None, error: str | None = None) -> None:
        if self.run is None:
            return
        with contextlib.suppress(Exception):
            self.run.end(outputs=_clip(outputs or {}), error=error)
            self.run.patch()

    def usage(self, model: str, input_tokens: int, output_tokens: int, cost_usd: float, duration_s: float,
              error: str | None = None) -> None:
        """AI 호출 한 번의 토큰·비용. LangSmith가 위쪽 단계까지 비용을 합산해 보여 준다."""
        c = self.child("토큰·비용", "llm", {}, {"ls_model_name": model, "ls_provider": "anthropic",
                                              "duration_s": round(duration_s, 2)})
        if c.run is None:
            return
        with contextlib.suppress(Exception):
            c.run.set(usage_metadata={"input_tokens": input_tokens, "output_tokens": output_tokens,
                                      "total_tokens": input_tokens + output_tokens, "total_cost": cost_usd})
        c.end({"model": model}, error=error)

    def log(self, name: str, run_type: str, inputs: dict, outputs: dict, metadata: dict | None = None) -> None:
        """바로 끝나는 자식 기록 하나 (도구 호출·AI 판단)."""
        c = self.child(name, run_type, inputs, metadata)
        c.end(outputs)
