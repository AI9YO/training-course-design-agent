"""c9a 교과 학습 자료·퀴즈 + c9b 퀴즈 교차 검사(선택, 기본 꺼짐).

교차 검사는 정답을 숨긴 문항만 다른 호출에 풀게 하고, 대조는 코드가 한다(p1).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.design import _prompt
from app.core.models import Conditions, Subject
from app.llm.base import CallContext, Provider


class Section(BaseModel):
    title: str
    body: str


class QuizItem(BaseModel):
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    answer_index: int = Field(ge=0, le=3)
    explanation: str


class Practice(BaseModel):
    goal: str
    steps: list[str]
    done_when: str


class Material(BaseModel):
    summary: str
    sections: list[Section]
    practice: Practice
    quiz: list[QuizItem]


class Answer(BaseModel):
    index: int = Field(ge=0, le=3)
    ambiguous: bool = False
    note: str = ""


class QuizAnswers(BaseModel):
    answers: list[Answer]


def make_material(provider: Provider, s: Subject, c: Conditions, ctx: CallContext) -> dict:
    user = (f"[교과] {s.name} ({s.week_start}~{s.week_end}주차, 이론 {s.hours.theory:g} · 실습 {s.hours.practice:g} · "
            f"프로젝트 {s.hours.project:g}시간)\n[학습목표] " + " / ".join(s.objectives) +
            f"\n[핵심 내용] {', '.join(s.topics)}\n[평가] {s.assessment}\n[선수 교과] {', '.join(s.prerequisites) or '없음'}\n"
            f"[훈련 대상] {c.target} (비전공자 약 {c.non_major_ratio}%)")
    return provider.ask(_prompt("materials"), user, Material, tier="default", ctx=ctx).model_dump()


def cross_check_quiz(provider: Provider, material: dict, ctx: CallContext) -> list[dict]:
    blind = "\n".join(f"{i}. {q['question']}\n" + "\n".join(f"   {j}) {o}" for j, o in enumerate(q["options"]))
                      for i, q in enumerate(material["quiz"]))
    r = provider.ask(_prompt("quiz_check"), blind, QuizAnswers, tier="quick", ctx=ctx)
    out = []
    for i, q in enumerate(material["quiz"]):
        a = r.answers[i] if i < len(r.answers) else None
        ok = a is not None and a.index == q["answer_index"] and not a.ambiguous
        out.append({"no": i + 1, "ok": ok, "expected": q["answer_index"], "got": a.index if a else None,
                    "ambiguous": bool(a and a.ambiguous), "note": a.note if a else "응답 없음"})
    return out
