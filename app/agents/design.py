"""Phase 1 설계 루프의 AI 호출 단위: c5a 편성표 생성 · c6a/c6d 페르소나 평가 · c7f 심사 · c8a 수정 지시.

모든 응답 스키마는 영문 키(구조화 출력 제약), 값은 한국어. 결과는 core 공통 모델로 바꿔 돌려준다.
검증 쪽(페르소나·심사)에는 p3 보기(learner_view·reviewer_view)만 넘기고 설계 의도는 넘기지 않는다.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.core.models import (
    CRITERIA,
    ComplianceNote,
    Conditions,
    Course,
    Curriculum,
    HourSplit,
    PersonaSpec,
    ReviewItem,
    ReviewResult,
    Rule,
    Subject,
)
from app.core.preflight import end_date, project_ratio_floor, total_weeks, weekly_hours
from app.core.rules.crosscheck import judge_claims
from app.core.views import learner_view, reviewer_view
from app.llm.base import CallContext, Provider

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
SEVERITY = {"치명적": "critical", "개선권장": "major", "사소함": "minor"}
LEVEL = {"상": "high", "중": "mid", "하": "low"}
COMPLETION = {"가능": "ok", "위험": "risk", "불가": "no"}


def _prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


# ── c5a 편성표 생성 ──

class GenNote(BaseModel):
    rule_id: str
    claim: str
    article: str = Field(default="", description="근거로 쓴 [운영 규정 조문]의 머리(예: 제14조(…))를 그대로. 없으면 빈 문자열")


class GenSubject(BaseModel):
    name: str = Field(description="교과명")
    track: Literal["common", "track", "capstone"] = Field(description="common=기초·공통, track=직무 심화, capstone=프로젝트")
    week_start: int = Field(description="시작 주차(1부터)")
    week_end: int = Field(description="끝 주차(시작 이상)")
    theory: int = Field(description="이론 시간")
    practice: int = Field(description="실습 시간")
    project: int = Field(description="프로젝트 시간(팀 프로젝트·기업 과제만)")
    remote_live: int = Field(default=0, description="실시간 원격 시간(규정이 허용할 때만)")
    remote_async: int = Field(default=0, description="비실시간 원격 시간(규정이 허용할 때만)")
    instructor_type: Literal["현직자", "기업인증", "기타"]
    prerequisites: list[str] = Field(default_factory=list, description="선수 교과명")
    objectives: list[str] = Field(description="학습목표 2~4개, 행동 동사")
    assessment: str = Field(description="평가 방법")
    topics: list[str] = Field(description="핵심 학습 내용 2~4개")
    rationale: str = Field(description="이 순서·시간으로 둔 이유 한 문장")
    compliance_notes: list[GenNote] = Field(default_factory=list,
                                            description="이 교과로 지키는 규정. 규정 id와 근거 한 문장. 해당 없으면 빈 목록")


class GenSchedule(BaseModel):
    title: str = Field(description="과정명")
    summary: str = Field(description="과정 개요 2~3문장, 숫자 없이")
    subjects: list[GenSubject]
    change_summary: str = Field(default="", description="이전 버전 대비 바뀐 점 한 줄. 첫 버전이면 빈 문자열")


def to_curriculum(g: GenSchedule, c: Conditions) -> Curriculum:
    subjects = []
    for i, s in enumerate(g.subjects, 1):
        total = s.theory + s.practice + s.project
        remote = s.remote_live + s.remote_async
        subjects.append(Subject(
            id=f"s{i}", name=s.name, track=s.track, week_start=s.week_start, week_end=s.week_end,
            hours=HourSplit(theory=s.theory, practice=s.practice, project=s.project, onsite=max(total - remote, 0),
                            remote_live=s.remote_live, remote_async=s.remote_async),
            instructor_type=s.instructor_type, prerequisites=s.prerequisites, objectives=s.objectives,
            assessment=s.assessment, topics=s.topics, rationale=s.rationale,
            compliance_notes=[ComplianceNote(rule_id=n.rule_id, claim=n.claim, article=n.article) for n in s.compliance_notes],
        ))
    course = Course(name=c.course_name or g.title, job_code=c.job_code, start_date=c.start_date, end_date=end_date(c),
                    days_per_week=c.days_per_week, daily_hours=c.daily_hours, class_size=c.class_size,
                    subjects=subjects)
    return Curriculum(title=g.title, summary=g.summary, courses=[course])


def _rules_brief(rules: list[Rule]) -> list[dict]:
    out = []
    for r in rules:
        if r.merge_flag == "missing_suspect" and not r.confirmed_by:
            continue
        d = {"id": r.id, "item": r.item, "grade": r.grade}
        if r.condition:
            d["condition"] = f"{r.condition.metric} {r.condition.op} {r.condition.value}"
        elif r.description:
            d["note"] = r.description[:200]
        out.append(d)
    return out


def generate_schedule(provider: Provider, c: Conditions, rules: list[Rule], domain: dict | None,
                      notice_summary: dict | None, ctx: CallContext, previous: Curriculum | None = None,
                      feedback: list[str] = (), regulations: list[dict] | None = None) -> tuple[Curriculum, str]:
    req = {
        "과정 조건": {
            "과정명(희망)": c.course_name, "목표 직무": c.target_job, "총 훈련시간": c.total_hours,
            "훈련 기간(개월)": c.months, "주당 일수": c.days_per_week, "1일 훈련시간": c.daily_hours,
            "주당 훈련시간": weekly_hours(c), "편성 주수": total_weeks(c),
            "최소 프로젝트 비율": round(project_ratio_floor(c, rules), 3), "훈련 대상": c.target,
            "비전공자 예상 비율(%)": c.non_major_ratio, "교육 목적": c.purpose, "트랙": c.track,
            "필수 포함 교과": c.required_subjects,
        },
        "설계 의도(최우선)": c.design_intent or "(없음)",
        "공고 요약": notice_summary or {},
        "규정": _rules_brief(rules),
    }
    if regulations:
        # c4b 생성 전 조문 검색 결과(판단형 근거). 숫자 판정은 [규정]과 코드 검사가 한다
        req["운영 규정 조문"] = [f"{a['article']} ({a['source'][:40]}) {a['text'][:700]}" for a in regulations]
    if domain:
        req["분야"] = {"이름": domain.get("name"), "설명": domain.get("description")}
        track = (domain.get("tracks") or {}).get(c.track)
        if track:
            req["트랙 핵심 기술"] = track.get("core_skills")
            req["참고 과정"] = track.get("reference_courses")
    user = json.dumps(req, ensure_ascii=False, indent=1)
    if previous:
        prev = previous.model_dump(exclude={"courses": {"__all__": {"subjects": {"__all__": {"predicted", "observed"}}}}})
        user += "\n\n[이전 버전]\n" + json.dumps(prev, ensure_ascii=False)
        user += "\n\n[수정 요청]\n" + "\n".join(f"- {f}" for f in feedback)
    g = provider.ask(_prompt("schedule"), user, GenSchedule, tier="default", ctx=ctx)
    return to_curriculum(g, c), g.change_summary


# ── c6a·c6d 페르소나 평가 ──

class LevelItem(BaseModel):
    subject: str
    level: Literal["상", "중", "하"]


class ScoreItem(BaseModel):
    score: int = Field(ge=1, le=5)
    reason: str


class Scores(BaseModel):
    difficulty: ScoreItem
    workload: ScoreItem
    flow: ScoreItem
    career: ScoreItem
    motivation: ScoreItem


class IssueItem(BaseModel):
    severity: Literal["치명적", "개선권장", "사소함"]
    problem: str
    suggestion: str
    subject: str = ""
    quote: str = Field(default="", description="지적의 근거가 된 [편성표] 문구를 글자 그대로 짧게(5~60자). 없으면 빈 문자열")


def cite(quote: str, view: str) -> dict | None:
    """AI가 댄 인용이 AI에게 보여 준 편성표에 실제로 있는지 코드가 대조한다(p2·근거 한 번 클릭)."""
    q = (quote or "").strip()
    if not q:
        return None
    return {"quote": q[:120], "matched": _squash(q) in _squash(view)}


class PersonaEval(BaseModel):
    levels: list[LevelItem]
    blockers: list[str]
    completion: Literal["가능", "위험", "불가"]
    portfolio_level: str
    scores: Scores
    issues: list[IssueItem] = Field(default_factory=list)


def _calc_line(cur: Curriculum, c: Conditions) -> str:
    subs = [s for course in cur.courses for s in course.subjects]
    total = sum(s.hours.total for s in subs)
    project = sum(s.hours.project for s in subs)
    last = max((s.week_end or 0 for s in subs), default=0)
    return (f"[프로그램 계산값] 교과 시간 합계 {total:g}시간, 프로젝트 {project:g}시간"
            f"({project / total:.1%}), 1~{last}주차, 주당 {weekly_hours(c):g}시간" if total else "")


def evaluate_persona_once(provider: Provider, cur: Curriculum, p: PersonaSpec, c: Conditions,
                          ctx: CallContext) -> dict:
    user = (f"[페르소나] {p.name}: {p.profile}\n"
            f"[과정 조건] 총 {c.total_hours}시간, {c.months:g}개월, 대상: {c.target}, 목적: {c.purpose}\n"
            f"{_calc_line(cur, c)}\n\n[편성표]\n{(view := learner_view(cur))}")
    r = provider.ask(_prompt("persona_eval"), user, PersonaEval, tier="quick", ctx=ctx)
    return {
        "scores": {k: getattr(r.scores, k).score for k in CRITERIA},
        "reasons": {k: getattr(r.scores, k).reason for k in CRITERIA},
        "levels": {x.subject: LEVEL[x.level] for x in r.levels},
        "blockers": r.blockers, "completion": COMPLETION[r.completion], "portfolio_level": r.portfolio_level,
        "issues": [{"severity": SEVERITY[i.severity], "problem": i.problem, "suggestion": i.suggestion,
                    "subject": i.subject, "cite": cite(i.quote, view)} for i in r.issues],
    }


def evaluate_roster(provider: Provider, cur: Curriculum, roster: list[PersonaSpec], c: Conditions,
                    runs: int, ctx: CallContext, progress: Callable[[str], None] = lambda m: None,
                    workers: int = 4) -> dict[str, list[dict]]:
    """명단 전원 × runs회. 독립성 규칙(§4.3): 한 페르소나의 반복 평가는 합쳐서 1명으로 센다(aggregate)."""
    jobs = [(p, i) for p in roster for i in range(runs)]
    out: dict[str, list[dict]] = {p.id: [] for p in roster}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(evaluate_persona_once, provider, cur, p, c,
                          CallContext(project=ctx.project, step=f"persona:{p.id}", run_id=ctx.run_id)): p for p, _ in jobs}
        for done, f in enumerate(as_completed(futs), 1):
            out[futs[f].id].append(f.result())
            progress(f"페르소나 평가 {done}/{len(jobs)}")
    return out


# ── c7f 심사 ──

class RevItem(BaseModel):
    item: str
    points: float
    expected: float
    reason: str


class RevIssue(BaseModel):
    severity: Literal["치명적", "개선권장", "사소함"]
    target: str = ""
    problem: str
    suggestion: str
    quote: str = Field(default="", description="지적의 근거가 된 [편성표] 문구를 글자 그대로 짧게(5~60자). 없으면 빈 문자열")


class Review(BaseModel):
    summary: str
    items: list[RevItem] = Field(default_factory=list)
    issues: list[RevIssue] = Field(default_factory=list)


def review(provider: Provider, cur: Curriculum, rules: list[Rule], criteria: list[dict], c: Conditions,
           ctx: CallContext) -> ReviewResult:
    judge_rules = [{"id": r.id, "item": r.item, "grade": r.grade, "note": r.description[:200]}
                   for r in rules if r.method in ("judge", "statement")]
    claims = judge_claims(cur, rules)
    user = (f"[심사채점표]\n{json.dumps(criteria, ensure_ascii=False)}\n\n"
            f"[판단·기재형 규정]\n{json.dumps(judge_rules, ensure_ascii=False)}\n\n"
            f"[생성기가 적은 판단형 규정 충족 근거 — 맞는지 판단할 것]\n{json.dumps(claims, ensure_ascii=False)}\n\n"
            f"[운영자 설정] 대상: {c.target}, 목적: {c.purpose}, 목표 직무: {c.target_job}\n\n"
            f"[편성표]\n{(view := reviewer_view(cur))}")
    r = provider.ask(_prompt("reviewer"), user, Review, tier="default", ctx=ctx)
    items = [ReviewItem(item=i.item, points=i.points, expected=i.expected, reason=i.reason) for i in r.items]
    return ReviewResult(
        summary=r.summary, items=items,
        expected_total=sum(i.expected for i in items) if items else None,
        max_total=sum(i.points for i in items) if items else None,
        issues=[{"severity": SEVERITY[i.severity], "problem": (f"[{i.target}] " if i.target else "") + i.problem,
                 "suggestion": i.suggestion, "subject": i.target, "cite": cite(i.quote, view)} for i in r.issues],
    )


# ── c8a 수정 지시 ──

class InstructionsOut(BaseModel):
    instructions: list[str]
    conflicts: str = ""
    operator_review: list[str] = Field(default_factory=list)


def instruct(provider: Provider, cur: Curriculum, c: Conditions, verdict: dict, findings: list[dict],
             history: list[dict], ctx: CallContext) -> InstructionsOut:
    user = (f"[과정 조건] {c.model_dump_json(exclude={'design_intent'})}\n{_calc_line(cur, c)}\n\n"
            f"[판정]\n{json.dumps(verdict, ensure_ascii=False)}\n\n[지적]\n{json.dumps(findings, ensure_ascii=False)}\n\n"
            f"[현재 편성표]\n{reviewer_view(cur)}")
    if history:
        user += "\n\n[이전 회차 기록]\n" + json.dumps(history, ensure_ascii=False)
    return provider.ask(_prompt("instructor"), user, InstructionsOut, tier="default", ctx=ctx)


# ── [I] 의도 대조 ──

class BurdenItem(BaseModel):
    finding_id: str
    reason: str


class IntentOut(BaseModel):
    reflection: Literal["반영", "부분", "미반영"]
    evidence: list[str] = Field(description="의도 반영 근거가 되는 교과·주차 2~4개")
    burdens: list[BurdenItem] = Field(default_factory=list)


def intent_check(provider: Provider, cur: Curriculum, intent: str, findings: list[dict], ctx: CallContext) -> dict:
    user = (f"[설계 의도]\n{intent}\n\n[편성표]\n{reviewer_view(cur)}\n\n[블라인드 지적]\n"
            + json.dumps([{"id": f["id"], "problem": f["problem"], "suggestion": f["suggestion"]} for f in findings],
                         ensure_ascii=False))
    r = provider.ask(_prompt("intent_check"), user, IntentOut, tier="default", ctx=ctx)
    return {"reflection": {"반영": "full", "부분": "partial", "미반영": "none"}[r.reflection], "evidence": r.evidence,
            "burdens": [b.model_dump() for b in r.burdens]}


# ── [J] 조건 맞춤 페르소나 추천 ──

class SuggestedPersona(BaseModel):
    name: str = Field(description="짧은 유형 이름 (예: 고졸 QA 경력자)")
    profile: str
    reason: str
    level: int = Field(default=2, ge=1, le=5, description="준비도 1~5: 1 코딩 경험 없음, 2 입문 강의 수준, 3 인접 직무·약한 코딩, 4 전공 기초 탄탄, 5 실무 경험")


class SuggestOut(BaseModel):
    personas: list[SuggestedPersona]


def suggest_personas(provider: Provider, c: Conditions, roster: list[PersonaSpec], ctx: CallContext) -> list[dict]:
    user = (f"[과정 조건] 대상: {c.target}, 비전공자 비율 {c.non_major_ratio}%, 목적: {c.purpose}, 목표 직무: {c.target_job}, "
            f"총 {c.total_hours}시간 · {c.months:g}개월 · 1일 {c.daily_hours:g}시간\n"
            f"[기존 명단]\n" + "\n".join(f"- {p.name} (준비도 {p.level}): {p.profile}" for p in roster))
    r = provider.ask(_prompt("persona_suggest"), user, SuggestOut, tier="quick", ctx=ctx)
    return [p.model_dump() for p in r.personas[:3]]


# ── c6f 평가 명단 대상 요건 검사 ──

class EligItem(BaseModel):
    persona_id: str
    verdict: Literal["eligible", "ineligible", "unknown"]
    reason: str
    quote: str = Field(default="", description="훈련 대상 요건에서 글자 그대로 옮긴 근거(5~40자)")


class EligOut(BaseModel):
    results: list[EligItem]


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def check_eligibility(provider: Provider, requirement: str, roster: list[PersonaSpec], ctx: CallContext) -> dict[str, dict]:
    """AI가 판단하고, 근거 인용이 요건 원문에 실제로 있는지는 코드가 확인한다. 인용이 안 맞으면 판단 보류."""
    user = (f"[훈련 대상 요건]\n{requirement}\n\n[평가 명단]\n"
            + "\n".join(f"- id={p.id} | {p.name}: {p.profile}" for p in roster))
    r = provider.ask(_prompt("eligibility"), user, EligOut, tier="quick", ctx=ctx)
    ids = {p.id for p in roster}
    out: dict[str, dict] = {}
    for x in r.results:
        if x.persona_id not in ids:
            continue
        verdict, note = x.verdict, x.reason.strip()
        if verdict != "unknown" and (not x.quote.strip() or _squash(x.quote) not in _squash(requirement)):
            verdict, note = "unknown", f"근거 인용이 요건 원문과 맞지 않아 판단 보류 ({note})"
        elif x.quote.strip():
            note = f"{note} — 근거: \"{x.quote.strip()}\""
        out[x.persona_id] = {"eligible": {"eligible": True, "ineligible": False}.get(verdict), "eligibility_note": note[:300]}
    return out
