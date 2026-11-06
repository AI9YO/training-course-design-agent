"""§4.3 d3 다중 라운드 토론의 AI 호출: 참여자 발언 · 사회자. 진행·집계·종결은 core/debate.py(코드)."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.design import _prompt
from app.llm.base import CallContext, Provider


class Turn(BaseModel):
    kind: Literal["claim", "rebuttal", "proposal", "consent", "objection", "withdraw"]
    refs: list[int] = Field(default_factory=list)
    text: str
    evidence: list[str] = Field(default_factory=list, description="[근거 자료]에서 그대로 인용")
    proposal: str = Field(default="", description="kind가 proposal일 때 실행 가능한 수정 지시")


class Flag(BaseModel):
    comment_no: int
    kind: Literal["logical_fallacy", "burden_shift", "off_topic", "no_evidence"]
    note: str


class ModeratorOut(BaseModel):
    flags: list[Flag] = Field(default_factory=list)
    mediation_needed: bool = False
    mediation_issue: str = ""


def _thread_text(comments: list[dict]) -> str:
    lines = []
    for c in comments:
        head = f"#{c['no']} {c['author']} · {c['kind']}" + (f" (→ {', '.join('#' + str(r) for r in c['refs'])})" if c["refs"] else "")
        body = c["text"] + (f"\n   합의안: {c['proposal']}" if c.get("proposal") else "")
        if c.get("evidence"):
            body += "\n   근거: " + " / ".join(c["evidence"])
        if not c.get("valid", True):
            body += "\n   [무효 처리됨]"
        lines.append(f"{head}\n   {body}")
    return "\n".join(lines) or "(아직 댓글 없음)"


def speak(provider: Provider, who: dict, issue: dict, evidence: list[str], comments: list[dict], rnd: int,
          ctx: CallContext) -> Turn:
    user = (f"[참여자] {who['name']}: {who['profile']}\n[내 입장] {who['side']}\n"
            f"[쟁점] 교과 '{issue['subject']}' — 늘리기·앞당기기 제안 vs 줄이기·미루기 제안\n"
            f"[근거 자료]\n" + "\n".join(f"- {e}" for e in evidence) +
            f"\n\n[스레드] (라운드 {rnd})\n{_thread_text(comments)}")
    return provider.ask(_prompt("debate_turn"), user, Turn, tier="quick", ctx=ctx)


def moderate(provider: Provider, issue: dict, evidence: list[str], comments: list[dict], ctx: CallContext) -> ModeratorOut:
    user = (f"[쟁점] 교과 '{issue['subject']}'\n[근거 자료]\n" + "\n".join(f"- {e}" for e in evidence) +
            f"\n\n[이번 라운드까지 스레드]\n{_thread_text(comments)}")
    return provider.ask(_prompt("moderator"), user, ModeratorOut, tier="quick", ctx=ctx)


def dump(t: BaseModel) -> dict:
    return json.loads(t.model_dump_json())
