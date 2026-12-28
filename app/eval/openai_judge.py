"""평가 judge를 OpenAI(GPT)로 부르기 (오프라인 평가 전용, 생성 파이프라인은 쓰지 않는다).

키는 환경 변수 OPENAI_API_KEY에서만 읽는다. 코드·저장소·로그에 키를 쓰지 않는다.
  로컬: 저장소 밖 파일(예: ~/.config/uca/openai.env, 권한 600)에 두고 실행 전에 불러온다.
모델: UCA_JUDGE_OPENAI_MODEL (기본 gpt-5.5), 추론 강도: UCA_JUDGE_OPENAI_EFFORT (기본 high).
"""

from __future__ import annotations

import os
import time

from pydantic import BaseModel

DEFAULT_MODEL = "gpt-5.5"


def model_name() -> str:
    return os.environ.get("UCA_JUDGE_OPENAI_MODEL") or DEFAULT_MODEL


def judge(system: str, user: str, schema: type[BaseModel], model: str | None = None,
          effort: str | None = None) -> tuple[BaseModel, dict]:
    """구조화 출력으로 한 번 판정한다 → (판정, 사용량). 키가 없으면 RuntimeError."""
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY 환경 변수가 없어요 (저장소 밖 파일에서 불러오세요)")
    from openai import OpenAI

    model = model or model_name()
    effort = effort or os.environ.get("UCA_JUDGE_OPENAI_EFFORT") or "high"
    start = time.monotonic()
    import openai

    from app.llm.base import LLMError

    try:
        resp = OpenAI(max_retries=3).responses.parse(
            model=model, instructions=system, input=user, text_format=schema, reasoning={"effort": effort})
    except openai.RateLimitError as e:
        if "credit" in str(e) or "quota" in str(e):
            raise LLMError("OpenAI 크레딧이 없어요. platform.openai.com 결제 페이지에서 충전한 뒤 다시 요청하거나 judge를 opus로 바꿔 주세요") from e
        raise LLMError("OpenAI 호출 한도에 걸렸어요. 잠시 뒤 다시 요청해 주세요") from e
    except openai.AuthenticationError as e:
        raise LLMError("OpenAI 키가 올바르지 않아요 (서버 env 파일의 OPENAI_API_KEY 확인)") from e
    if resp.output_parsed is None:
        raise RuntimeError(f"구조화 출력이 비었어요 (status={resp.status})")
    u = resp.usage
    usage = {"model": resp.model, "effort": effort, "input_tokens": u.input_tokens if u else 0,
             "output_tokens": u.output_tokens if u else 0,
             "reasoning_tokens": (u.output_tokens_details.reasoning_tokens if u and u.output_tokens_details else 0),
             "duration_s": round(time.monotonic() - start, 1)}
    return resp.output_parsed, usage
