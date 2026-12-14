"""Anthropic API 토큰 단가 (USD / 1M 토큰): API 방식 에이전트의 비용을 응답 usage로 계산한다.

출처: Anthropic 모델 가격표 (2026-11 기준). 캐시 쓰기는 입력 단가의 1.25배(5분 캐시), 캐시 읽기는 모델별 단가.
Haiku 5.5는 프롬프트 100K 토큰 이하 단가다. 표에 없는 모델은 0으로 계산하고 호출한 쪽이 알 수 있게 None을 돌려준다.
"""

from __future__ import annotations

# 모델: (입력, 출력, 캐시 읽기)
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
}
CACHE_WRITE = 1.25


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0) -> float | None:
    p = PRICES.get(model)
    if p is None:
        return None
    inp, out, read = p
    return (input_tokens * inp + output_tokens * out + cache_read * read + cache_write * inp * CACHE_WRITE) / 1_000_000
