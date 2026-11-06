"""c5b 4단계 상세 설계 (빠른 시작 → 상세화 경로). 편성은 고정, 목표·KC·단원·자료 목록을 덧붙인다.

코드 관문(core/detail_gate.py)이 단원 시간 합 · KC 배정 · 목표 연결을 검사하고 `편성 이탈`을 판정한다.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.design import _prompt
from app.core.models import Conditions, Curriculum, Subject
from app.core.views import reviewer_view
from app.llm.base import CallContext, Provider


class KC(BaseModel):
    id: str
    name: str
    goal_ids: list[int] = Field(default_factory=list)


class SubjectKCs(BaseModel):
    subject: str
    kc_ids: list[str]


class GoalsOut(BaseModel):
    goals: list[str]
    kcs: list[KC]
    subject_kcs: list[SubjectKCs]


class Unit(BaseModel):
    title: str
    hours: int = Field(ge=1)
    kind: Literal["이론", "실습", "프로젝트"]
    activities: list[str]
    kc_ids: list[str] = Field(default_factory=list)
    materials: list[str] = Field(default_factory=list)
    assessment: str = ""


class UnitsOut(BaseModel):
    units: list[Unit]
    deviation: str = Field(default="", description="교과 시간 안에 못 맞출 때만: 편성 이탈 이유와 필요한 시간")


def goals_stage(provider: Provider, cur: Curriculum, c: Conditions, ctx: CallContext) -> dict:
    user = (f"[과정 조건] 목표 직무: {c.target_job}, 대상: {c.target}, 목적: {c.purpose}\n"
            f"[설계 의도] {c.design_intent or '(없음)'}\n\n[편성표 — 바꾸지 말 것]\n{reviewer_view(cur)}")
    return provider.ask(_prompt("detail_goals"), user, GoalsOut, tier="complex", ctx=ctx).model_dump()


def units_stage(provider: Provider, s: Subject, kcs: list[dict], c: Conditions, ctx: CallContext) -> dict:
    user = (f"[교과] {s.name} ({s.week_start}~{s.week_end}주차)\n[교과 시간] {s.hours.total:g}시간 "
            f"(이론 {s.hours.theory:g} · 실습 {s.hours.practice:g} · 프로젝트 {s.hours.project:g})\n"
            f"[학습목표] {' / '.join(s.objectives)}\n[평가] {s.assessment}\n"
            f"[이 교과 KC] {json.dumps(kcs, ensure_ascii=False)}\n[훈련 대상] {c.target}")
    return provider.ask(_prompt("detail_units"), user, UnitsOut, tier="default", ctx=ctx).model_dump()


def detail_all(provider: Provider, cur: Curriculum, c: Conditions, project: str, run_id: str,
               progress: Callable[[str], None], workers: int = 4) -> dict:
    progress("1단계: 훈련 목표와 지식 요소(KC) 정리 중")
    g = goals_stage(provider, cur, c, CallContext(project=project, step="detail_goals", run_id=run_id))
    kc_by = {k["id"]: k for k in g["kcs"]}
    assign = {x["subject"]: x["kc_ids"] for x in g["subject_kcs"]}
    subjects = [s for course in cur.courses for s in course.subjects]
    units: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(units_stage, provider, s, [kc_by[k] for k in assign.get(s.name, []) if k in kc_by], c,
                          CallContext(project=project, step=f"detail_units:{s.id}", run_id=run_id)): s for s in subjects}
        for n, f in enumerate(as_completed(futs), 1):
            units[futs[f].name] = f.result()
            progress(f"3·4단계: 교과 단원·자료 목록 {n}/{len(subjects)}")
    return {"goals": g["goals"], "kcs": g["kcs"], "subject_kcs": assign, "units": units}
