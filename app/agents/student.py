"""c6b 학생 에이전트: 페르소나가 교과 학습 자료로 실제 학습(퀴즈 풀이·실습·막힘·추가 시간). 채점은 코드."""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.design import _prompt
from app.core.models import PersonaSpec
from app.llm.base import CallContext, Provider


class Stuck(BaseModel):
    where: str
    reason: str


class StudentRun(BaseModel):
    quiz_answers: list[int] = Field(description="문항 순서대로 0~3")
    practice_done: bool
    stuck: list[Stuck] = Field(default_factory=list)
    extra_hours: float = Field(ge=0)
    note: str = ""


def study(provider: Provider, p: PersonaSpec, subject: str, material: dict, ctx: CallContext) -> dict:
    blind = {**material, "quiz": [{"question": q["question"], "options": q["options"]} for q in material["quiz"]]}
    user = (f"[페르소나] {p.name}: {p.profile}\n[교과] {subject}\n\n[학습 자료]\n"
            f"{json.dumps(blind, ensure_ascii=False, indent=1)}")
    r = provider.ask(_prompt("student"), user, StudentRun, tier="quick", ctx=ctx)
    return r.model_dump()
