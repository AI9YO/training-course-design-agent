"""③ 과정 조건 자동 채우기: 서류에서 칸 값을 찾는다(AI). 인용 대조·형 변환은 core/prefill.py(코드)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.agents.design import _prompt
from app.llm.base import CallContext, Provider

FieldName = Literal["course_name", "target_job", "total_hours", "months", "days_per_week", "daily_hours", "start_date",
                    "class_size", "job_code", "min_project_ratio", "target", "non_major_ratio", "purpose", "track",
                    "required_subjects", "design_intent"]


class FoundField(BaseModel):
    field: FieldName
    value: str = Field(default="", description="서류가 값 하나를 정해 줄 때만. 범위·한도만 있으면 빈 문자열")
    constraint: str = Field(default="", description="범위·하한·상한 조건 (예: 800~1,000시간)")
    quote: str = Field(description="근거 문장을 서류에서 그대로")
    source: str = Field(description="서류 이름")


class PrefillOut(BaseModel):
    fields: list[FoundField]


def find_fields(provider: Provider, docs: list[dict], tracks: list[str], ctx: CallContext) -> list[dict]:
    body = "\n\n".join(f"===== 서류: {d['filename']} =====\n{d['text'][:60000]}" for d in docs)
    user = f"[트랙 선택지] {', '.join(tracks) or '(없음)'}\n\n[서류]\n{body}"
    return [f.model_dump() for f in provider.ask(_prompt("prefill"), user, PrefillOut, tier="default", ctx=ctx).fields]
