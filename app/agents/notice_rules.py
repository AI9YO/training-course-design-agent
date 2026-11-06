"""c4d 공고 규정 추출 에이전트.

이식 출처: 신예은 prompts/f1_notice_analysis.md (프롬프트 그대로) + F1 출력 형식.
응답은 F1 스키마로 받고, core 어댑터로 공통 Rule로 바꾼다. 근거 인용은 공고 원문과 코드로 대조한다(p1).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.models import Rule
from app.core.rules.adapters import rule_from_f1
from app.core.rules.evidence import match_evidence
from app.llm.base import CallContext, Provider

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "notice_rules.md"


class F1Condition(BaseModel):
    측정항목: str
    연산: Literal[">=", "<=", ">", "<", "==", "between", "in"]
    값: Any
    단위: str = ""


class F1Evidence(BaseModel):
    위치: str
    원문: str


class F1Rule(BaseModel):
    id: str
    항목: str
    등급: Literal["필수", "조건부", "권장", "사람확인"]
    판정방식: Literal["계산", "판단", "기재", "사람확인"]
    조건: F1Condition | None = None
    조건_서술: str = ""
    위반시_결과: str = ""
    적용범위: str = ""
    근거: list[F1Evidence] = Field(default_factory=list)
    확신도: Literal["높음", "중간", "낮음"] = "중간"
    비고: str = ""


class F1Profile(BaseModel):
    공고_요약: dict[str, Any] = Field(default_factory=dict)
    rules: list[F1Rule]
    심사기준: list[dict[str, Any]] = Field(default_factory=list)
    선정규칙: list[Any] = Field(default_factory=list)
    제출서류: list[dict[str, Any]] = Field(default_factory=list)
    운영자_질문: list[dict[str, Any]] = Field(default_factory=list)


def extract_rules(provider: Provider, notice_text: str, ctx: CallContext | None = None) -> tuple[list[Rule], F1Profile]:
    ctx = ctx or CallContext(step="notice_rules")
    profile = provider.ask(PROMPT.read_text(encoding="utf-8"), notice_text, F1Profile, tier="default", ctx=ctx)
    rules = [rule_from_f1(r.model_dump(exclude_none=True)) for r in profile.rules]
    return match_evidence(rules, notice_text), profile
