"""[G] 공통 서술 블록 → c10b 제출 서류 초안. 입력에 없는 사실은 [확인 필요: …]로 남긴다(p2)."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.design import _calc_line, _prompt
from app.core.models import Conditions, Curriculum
from app.core.views import reviewer_view
from app.llm.base import CallContext, Provider

BLOCKS = {
    "overview": "과정 개요", "goals": "훈련 목표", "structure": "교과 편성 설명", "projects": "프로젝트 계획",
    "instructors": "교사 배치", "learning_mgmt": "학습 관리·평가", "employment": "취업 연계 계획",
    "differentiation": "차별성",
}
PLACEHOLDER = re.compile(r"\[확인 필요:\s*([^\]]+)\]")


class Block(BaseModel):
    key: Literal["overview", "goals", "structure", "projects", "instructors", "learning_mgmt", "employment",
                 "differentiation"]
    body: str = Field(description="마크다운 본문")


class CriteriaRow(BaseModel):
    item: str
    where: str = Field(description="다룬 블록 이름들")
    coverage: Literal["충분", "보완필요", "없음"]
    memo: str = ""


class WriterOut(BaseModel):
    blocks: list[Block]
    operator_needed: list[str] = Field(default_factory=list)
    criteria_map: list[CriteriaRow] = Field(default_factory=list)


def write_blocks(provider: Provider, cur: Curriculum, c: Conditions, notice: dict, ctx: CallContext,
                 institution: str = "") -> dict:
    user = (f"[과정 조건] {c.model_dump_json(exclude={'design_intent'})}\n[설계 의도] {c.design_intent or '(없음)'}\n"
            f"{_calc_line(cur, c)}\n\n[공고 요약] {json.dumps(notice.get('summary', {}), ensure_ascii=False)}\n"
            f"[심사채점표] {json.dumps(notice.get('criteria', []), ensure_ascii=False)}\n"
            f"[제출 서류] {json.dumps(notice.get('documents', []), ensure_ascii=False)}\n\n"
            f"[기관 정보] {institution[:12000] or '(없음 — 기관 사실은 모두 [확인 필요])'}\n\n[승인된 편성표]\n{reviewer_view(cur)}")
    r = provider.ask(_prompt("writers"), user, WriterOut, tier="default", ctx=ctx)
    blocks = {b.key: b.body for b in r.blocks}
    found = sorted({m.strip() for body in blocks.values() for m in PLACEHOLDER.findall(body)})
    needed = list(dict.fromkeys([*found, *[re.sub(r"^\[확인 필요:\s*|\]$", "", x).strip() for x in r.operator_needed]]))
    return {"blocks": {k: blocks.get(k, f"[확인 필요: {t} 블록이 생성되지 않음]") for k, t in BLOCKS.items()},
            "operator_needed": needed, "criteria_map": [x.model_dump() for x in r.criteria_map]}
