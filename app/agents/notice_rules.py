"""c4d 공고 규정 추출 에이전트.

이식 출처: 팀원 D prompts/f1_notice_analysis.md (본문 그대로) + F1 출력 형식.

구조화 출력 스키마의 속성 키는 영문만 허용된다(`^[a-zA-Z0-9_.-]{1,64}$`). 그래서 응답 스키마는 영문 키,
값(등급·판정방식 등)은 원본 그대로 한국어로 받는다. 프롬프트 끝에 한국어 키 → 영문 키 대응표를 덧붙인다.
원본 F1 출력(한국어 키)은 f1_ko_to_en()으로 같은 형식으로 바꾼다(시연용 고정 응답·회귀 자료).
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

# 원본 F1 한국어 키 → 응답 스키마 영문 키
KEY_MAP: dict[str, str] = {
    "공고_요약": "summary", "공고명": "title", "발주기관": "agency", "훈련대상": "target", "신청단위": "unit",
    "접수기간": "period", "심사절차": "procedure",
    "항목": "item", "등급": "grade", "판정방식": "method", "조건": "condition", "측정항목": "metric", "연산": "op",
    "값": "value", "단위": "unit", "조건_서술": "condition_text", "위반시_결과": "on_violation",
    "적용범위": "scope", "근거": "evidence", "위치": "location", "원문": "quote", "확신도": "confidence",
    "비고": "note",
    "심사기준": "criteria", "영역": "area", "배점": "points",
    "선정규칙": "selection_rules",
    "제출서류": "documents", "서류": "document", "형식요건": "format", "에이전트_작성범위": "agent_scope",
    "운영자_질문": "operator_questions", "질문": "question", "관련_규정": "related_rules", "이유": "reason",
}
EN_TO_KO = {v: k for k, v in KEY_MAP.items() if k not in ("단위",)} | {"unit": "단위"}

OUTPUT_KEYS_NOTE = """

## 출력 키 (반드시 지킬 것)

위 '출력 형식'의 구조와 값은 그대로 두되, JSON 키는 아래 영문 키로 쓴다. 값(등급·판정방식·적용범위·확신도 등)은 한국어 그대로 쓴다.

""" + "\n".join(f"- {ko} → {en}" for ko, en in KEY_MAP.items()) + "\n- `rules`, `id`는 그대로\n"


class NoticeCondition(BaseModel):
    metric: str
    op: Literal[">=", "<=", ">", "<", "==", "between", "in"]
    value: int | float | str | list[int] | list[float] | list[str]
    unit: str = ""


class NoticeEvidence(BaseModel):
    location: str
    quote: str


class NoticeRule(BaseModel):
    id: str
    item: str
    grade: Literal["필수", "조건부", "권장", "사람확인"]
    method: Literal["계산", "판단", "기재", "사람확인"]
    condition: NoticeCondition | None = None
    condition_text: str = ""
    on_violation: str = ""
    scope: str = ""
    evidence: list[NoticeEvidence] = Field(default_factory=list)
    confidence: Literal["높음", "중간", "낮음"] = "중간"
    note: str = ""


class NoticeSummary(BaseModel):
    title: str = ""
    agency: str = ""
    target: str = ""
    unit: str = ""
    period: str = ""
    procedure: list[str] = Field(default_factory=list)


class Criterion(BaseModel):
    area: str = ""
    item: str = ""
    points: float = 0


class SubmissionDoc(BaseModel):
    document: str
    unit: str = ""
    format: str = ""
    agent_scope: str = ""


class OperatorQuestion(BaseModel):
    question: str
    related_rules: list[str] = Field(default_factory=list)
    reason: str = ""


class NoticeProfile(BaseModel):
    summary: NoticeSummary = Field(default_factory=NoticeSummary)
    rules: list[NoticeRule]
    criteria: list[Criterion] = Field(default_factory=list)
    selection_rules: list[str] = Field(default_factory=list)
    documents: list[SubmissionDoc] = Field(default_factory=list)
    operator_questions: list[OperatorQuestion] = Field(default_factory=list)


def f1_ko_to_en(obj: Any) -> Any:
    """원본 F1 출력(한국어 키)을 응답 스키마 형식(영문 키)으로 바꾼다. 값은 건드리지 않는다."""
    if isinstance(obj, dict):
        return {KEY_MAP.get(k, k): f1_ko_to_en(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [f1_ko_to_en(v) for v in obj]
    return obj


def _to_f1_rule(r: NoticeRule) -> dict[str, Any]:
    d = r.model_dump()
    c = d.pop("condition")
    out = {EN_TO_KO.get(k, k): v for k, v in d.items()}
    out["근거"] = [{"위치": e["location"], "원문": e["quote"]} for e in d["evidence"]]
    out["조건"] = {"측정항목": c["metric"], "연산": c["op"], "값": c["value"], "단위": c["unit"]} if c else None
    return out


def extract_rules(provider: Provider, notice_text: str,
                  ctx: CallContext | None = None) -> tuple[list[Rule], NoticeProfile]:
    ctx = ctx or CallContext(step="notice_rules")
    system = PROMPT.read_text(encoding="utf-8") + OUTPUT_KEYS_NOTE
    profile = provider.ask(system, notice_text, NoticeProfile, tier="default", ctx=ctx)
    rules = [rule_from_f1(_to_f1_rule(r)) for r in profile.rules]
    return match_evidence(rules, notice_text), profile
