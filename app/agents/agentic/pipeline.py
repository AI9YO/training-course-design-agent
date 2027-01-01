"""4단계 생성·검증 에이전트 파이프라인 (설계안 '전체 흐름').

① 생성 에이전트가 도구로 편성표를 만들고 check_*로 스스로 점검 → finish
② 완료 관문: finish 도구 안에서 check_* FAIL이면 거부 (코드)
③ 검증 에이전트 1명 + 학생 에이전트 N명이 동시에, 블라인드 보기로 검토
④ 반려 판단(코드, 판정과 같은 기준): 수료 불가 · 3명 이상 '하'인 교과 · 근거 있는 치명적 판단형 규정 위반 → ①로 1회 돌려보냄.
   학생은 커버 대상(scope)만 본다(docs/설계_커버리지_판정.md). 반려 뒤 결과가 더 나쁘면 더 나은 편성표를 쓴다.
⑤ 마무리(의도 대조·2축 판정·수정 지시)는 workflow가 기존 코드로 한다.

현업 모드(AgentInputs.practitioner): ③에 현업 에이전트가 함께 돌고, 필수 기준 미충족(근거 확인) 관점이 있으면
생성 에이전트가 1회 고친다(현업 피드백 반영 라운드, 자동 반려와 같은 1회).
비전공자 비율이 config.STUDENT_PRIORITY_RATIO 미만이면 학생 사유(수료 불가·3명 이상 '하')는 반려하지 않고 경고로 넘긴다.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

from app import config
from app.agents.agentic.generator import GeneratorToolbox, generator_prompt
from app.agents.agentic.learner import LearnerToolbox
from app.agents.agentic.practitioner import PractitionerToolbox
from app.agents.agentic.runtime import Policy, Recorder, open_session
from app.agents.agentic.tracing import Tracer
from app.agents.agentic.validator import ValidatorToolbox
from app.agents.design import _prompt
from app.core import agent_checks as ac
from app.core.models import Conditions, Curriculum, PersonaResult, PersonaSpec, ReviewResult, Rule
from app.core.verdict import JOURNAL_NO, aggregate_learner, hard_subjects, learner_avg, learner_weights
from app.llm.base import CallContext, Provider

MAX_REJECTIONS = 1
BORDERLINE = 0.1          # 가중 평균이 기준 ±0.1 안쪽이면 학생 평가를 한 번 더
EDGE_MARGIN = 0.1         # 커버 대상의 일지 '하' 비율이 수료 불가 경계(JOURNAL_NO) ±0.1 안이면 그 학생만 한 번 더
MAX_ROUNDS = 3
MAX_MUST_FIX_LOW = 3   # 수료 불가 반려에서 학생 '하' 교과 중 '반드시 고칠 교과'로 지정하는 최대 수
GEN_MAX_TURNS = 90
STUDENT_MAX_TURNS = 60
VALIDATOR_MAX_TURNS = 40
PRACTITIONER_MAX_TURNS = 40


@dataclass
class Policies:
    """시연·테스트용 도구 호출 정책 (live에서는 쓰지 않음)."""

    generator: Callable[[GeneratorToolbox], Policy] | None = None
    student: Callable[[LearnerToolbox], Policy] | None = None
    validator: Callable[[ValidatorToolbox], Policy] | None = None
    practitioner: Callable[[PractitionerToolbox], Policy] | None = None


@dataclass
class AgentInputs:
    conditions: Conditions
    rules: list[Rule]
    roster: list[PersonaSpec]
    threshold: float
    notice_summary: dict | None = None
    criteria: list[dict] = field(default_factory=list)
    domain: dict | None = None
    articles: list[dict] = field(default_factory=list)
    announcement: str = ""
    parent: Curriculum | None = None
    feedback: list[str] = field(default_factory=list)
    locks: list[str] = field(default_factory=list)
    must_fix: dict[str, str] = field(default_factory=dict)   # 2회차 표적 수정: 교과 id → 이유 (진단에서)
    max_rejections: int | None = None                         # None = MAX_REJECTIONS
    practitioner: bool = False          # 현업 에이전트 모드 (pipeline == "agent_practitioner")
    student_reject: bool = False        # 현업 우선이어도 학생 사유로 반려 (같은 1회 라운드)
    imported: bool = False              # 가져온 편성표 검증 (생성 에이전트 전용 칸이 원래 없음)
    validator: bool = True              # 검증 에이전트 사용 (config.VALIDATOR_AGENT)
    market: dict | None = None          # 채용 시장 요약 (app/market/trend.py) — 생성 에이전트 참고용
    ncs: list[dict] = field(default_factory=list)   # NCS 능력단위 기준표 (app/core/ncs.py) — 생성 에이전트가 계획 전에 보는 레퍼런스

    @property
    def student_priority(self) -> bool:
        """비전공자 비율이 기준 이상이면 학생 의견을 우선한다. 현업 모드가 아니면 항상 학생 사유로 반려(기존 동작)."""
        if not self.practitioner:
            return True
        r = self.conditions.non_major_ratio
        return r is not None and float(r) >= config.STUDENT_PRIORITY_RATIO

    @property
    def student_rejects(self) -> bool:
        """학생 사유(수료 불가·학생 3명 이상 '하')로 반려하는가. 학생 우선이거나 student_reject가 켜졌을 때."""
        return self.student_priority or self.student_reject


@dataclass
class Validation:
    check_report: dict
    personas: list[PersonaResult]
    insufficient: list[str]
    weights: dict[str, float]
    review: ReviewResult | None
    journals: list[dict]
    blocking_review: list[dict]
    practitioner: dict | None = None                     # 현업 에이전트 결과 (현업 모드만)
    blocking_practitioner: list[dict] = field(default_factory=list)
    practitioner_feedback: list[dict] = field(default_factory=list)   # 반영 라운드로 보낼 현업 지적(치명적·개선권장)
    student_warnings: list[str] = field(default_factory=list)   # 현업 우선이라 반려하지 않은 학생 사유


@dataclass
class AgentOutcome:
    curriculum: Curriculum
    validation: Validation
    change_summary: str = ""
    trace: list[dict] = field(default_factory=list)
    rejections: list[dict] = field(default_factory=list)
    searched_articles: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)       # 운영자 검토로 넘길 문장 (멈춘 이유 등)


def draft_snapshot(cur: Curriculum) -> list[dict]:
    """반려 당시 초안 요약 (평가 지표용: 반려 사유 사실 확인, 반드시 고칠 교과가 바뀌었는지). sig = 교과 내용 지문."""
    import hashlib
    return [{"id": s.id, "name": s.name, "track": s.track, "week_start": s.week_start, "week_end": s.week_end,
             "hours": {"total": s.hours.total, "theory": s.hours.theory, "practice": s.hours.practice,
                       "project": s.hours.project},
             "sig": hashlib.sha1(s.model_dump_json().encode()).hexdigest()[:12]}
            for c in cur.courses for s in c.subjects]


class Pipeline:
    def __init__(self, provider: Provider, inp: AgentInputs, ctx: Callable[[str], CallContext],
                 progress: Callable[[str], None], policies: Policies | None = None, tracer: Tracer | None = None):
        self.provider, self.inp, self.ctx, self.progress = provider, inp, ctx, progress
        self.policies = policies or Policies()
        self.tracer = tracer or Tracer()
        self.stage = self.tracer            # LangSmith에서 지금 검토 회차 묶음 (③ 검토 1회차, 2회차 …)
        self.reviews = 0
        self.recorders: list[Recorder] = []
        self.sem = asyncio.Semaphore(max(config.MAX_CONCURRENCY, 1))
        # 학생·현업이 API 방식이면 claude -p 프로세스 상한(MAX_CONCURRENCY) 대신 따로 정한 상한을 쓴다
        self.api_sem = asyncio.Semaphore(max(config.API_CONCURRENCY, 1))

    def _sem_for(self, session) -> asyncio.Semaphore:
        """API 방식 세션은 프로세스를 띄우지 않으니 claude -p 상한과 따로 센다."""
        from app.agents.agentic.runtime import ApiSession

        return self.api_sem if isinstance(session, ApiSession) else self.sem

    def _recorder(self, agent: str, parent: Tracer, label: str | None = None) -> Recorder:
        """agent: DB 기록·평가 지표에 쓰는 이름(바꾸지 않음). label: LangSmith 화면 이름."""
        def on_step(step: dict) -> None:
            self.progress(f"{agent} · {step['tool']}")

        r = Recorder(agent, parent.child(label or agent, "chain"), on_step)
        self.recorders.append(r)
        return r

    def trace(self) -> list[dict]:
        return [s for r in self.recorders for s in r.steps]

    # ── ①~④ ──
    async def generate(self) -> AgentOutcome:
        i = self.inp
        gen = GeneratorToolbox(i.conditions, i.rules, notice_summary=i.notice_summary, criteria=i.criteria,
                               domain=i.domain, articles=i.articles, announcement=i.announcement, parent=i.parent,
                               feedback=i.feedback, locks=i.locks, must_fix=i.must_fix, market=i.market, ncs=i.ncs,
                               # 현업 모드는 원래 파이프라인대로: 가장 약한 커버 대상(design_for) 브리프를 주지 않는다
                               roster=() if i.practitioner else i.roster)
        rec = self._recorder("생성 에이전트", self.tracer, "① 생성 에이전트")
        policy = self.policies.generator(gen) if self.policies.generator else None
        notes, rejections = [], []
        async with open_session(self.provider, gen, rec, self.ctx("agent:generator"), system=generator_prompt(bool(gen.ncs)),
                                tier="generator", max_turns=GEN_MAX_TURNS, policy=policy) as s:
            self.progress("① 생성 에이전트 작업 중")
            await s.send(self._kickoff(gen))
            rec.close({"finished": gen.finished, "stop_reason": s.stop_reason})
            if not gen.finished:
                notes.append(f"생성 에이전트가 완료하지 못함({s.stop_reason}) — 그때까지의 편성표로 검증했어요.")
            v = await self.validate(gen.cur, gen.report())
            items, must_fix, reasons = self._reject_items(gen.cur, v)
            best = (self._rank(v, reasons), gen.cur.model_copy(deep=True), v)
            while len(rejections) < (i.max_rejections or MAX_REJECTIONS) and gen.finished:
                if not reasons:
                    break
                rejections.append({"round": len(rejections) + 1, "reasons": reasons, "must_fix": must_fix,
                                   "draft": draft_snapshot(gen.cur)})   # 평가용: 반려 당시 초안 요약 (생성 에이전트는 안 봄)
                self.progress("④ 반려 → 생성 에이전트가 수정 중")
                self.tracer.log(f"④ 반려 {len(rejections)}회", "chain", {"reasons": reasons, "must_fix": must_fix}, {})
                rec.tracer = self.tracer.child("① 생성 에이전트 · 반려 뒤 수정", "chain")
                gen.reject(items, must_fix)
                await s.send("검증 결과 반려됐어요(자동 반려 1회). get_persona_feedback으로 사유와 반드시 고칠 교과를 확인하고 "
                             "고친 뒤 다시 finish 하세요.\n사유:\n" + "\n".join(f"- {r}" for r in reasons) + self._priority_note())
                rec.close({"finished": gen.finished, "stop_reason": s.stop_reason})
                rejections[-1]["outside_edits"] = list(gen.outside_edits)   # 반드시 고칠 교과 밖 수정 (운영자 확인용)
                if not gen.finished:
                    notes.append(f"반려 뒤 생성 에이전트가 완료하지 못함({s.stop_reason}).")
                v = await self.validate(gen.cur, gen.report())   # 재검토도 학생·현업 모두 처음부터 전체를 본다 (2026-12-11 결정)
                items, must_fix, reasons = self._reject_items(gen.cur, v)
                if (rank := self._rank(v, reasons)) > best[0]:
                    best = (rank, gen.cur.model_copy(deep=True), v)
            if best[2] is not v and not i.practitioner:     # 현업 모드는 반려 뒤 수정본을 그대로 쓴다 (되돌리기 없음)
                notes.append("마지막 반려 뒤 수정본이 더 나빠서(커버 판정·반려 사유 기준) 앞선 더 나은 편성표와 검증 결과를 썼어요.")
                gen.cur, v = best[1], best[2]
        if gen.unresolved:
            notes.append(f"생성 에이전트가 고치지 못한 문제: {gen.unresolved}")
        notes += v.student_warnings
        change = "; ".join(dict.fromkeys(f"{c['target']} {c['action']}: {c['reason']}" for c in gen.changes))[:500] if i.parent else ""
        return AgentOutcome(curriculum=gen.cur, validation=v, change_summary=change, trace=self.trace(),
                            rejections=rejections, searched_articles=gen.searched, notes=notes)

    def _kickoff(self, gen: GeneratorToolbox) -> str:
        if not gen.revise:
            return "생성 모드입니다. get_brief로 과정 조건과 설계 의도를 확인하고 편성표를 만들어 주세요."
        lines = ["수정 모드입니다. 기존 편성표가 작업 공간에 있습니다. 요청한 부분만 고치고 나머지는 그대로 두세요."]
        if self.inp.feedback:
            lines.append("[운영자 수정 요청]\n" + "\n".join(f"- {f}" for f in self.inp.feedback))
        if self.inp.locks:
            lines.append(f"[잠금] 다음 교과는 바꾸지 마세요: {', '.join(self.inp.locks)}")
        return "\n\n".join(lines)

    def _scope(self, persona_id: str) -> str:
        return next((p.scope for p in self.inp.roster if p.id == persona_id), "cover")

    def _covered(self, v: Validation) -> list[PersonaResult]:
        return [p for p in v.personas if self._scope(p.persona_id) == "cover"]

    @staticmethod
    def _low_share(p: PersonaResult) -> float:
        return sum(lv == "low" for lv in p.levels.values()) / max(len(p.levels), 1)

    def _edge(self, v: Validation) -> list[PersonaResult]:
        """수료는 가능하지만 '하' 비율이 경계(JOURNAL_NO - EDGE_MARGIN) 이상인 커버 대상 — 1회차 여유를 위해 한 번 더 다듬는다.
        현업 모드는 원래 파이프라인대로 경계 학생을 반려 사유로 보지 않는다."""
        if self.inp.practitioner:
            return []
        return [p for p in self._covered(v) if p.completion != "no" and self._low_share(p) >= JOURNAL_NO - EDGE_MARGIN]

    def _rank(self, v: Validation, reasons: list[str]) -> tuple:
        """검증 결과 비교용 (클수록 좋음): 반려 사유 없음 → 커버 대상 수료 불가 적음 → 경계 학생 적음 → 사유 적음 → 가중 평균."""
        uncovered = sum(p.completion == "no" for p in self._covered(v))
        return (not reasons, -uncovered, -len(self._edge(v)), -len(reasons), learner_avg(v.personas, v.weights))

    def _priority_note(self) -> str:
        if not self.inp.practitioner:
            return ""
        if self.inp.student_priority:
            return ("\n\n[우선순위] 비전공자 비율이 높은 과정이에요. 학생이 따라올 수 있게 하는 것이 먼저이고, "
                    "현업 지적은 난이도를 올리지 않는 방식(같은 시간 안에서 실습을 실무에 가깝게 바꾸기)으로 반영하세요.")
        return ("\n\n[우선순위] 현업 지적을 먼저 반영하세요. 학생이 어려워하는 부분은 내용을 빼지 말고 "
                "보충 수업·기초 자료·수준별 지원(set_proficiency_methods)으로 해결하세요.")

    def _reject_items(self, cur: Curriculum, v: Validation) -> tuple[list[dict], dict[str, str], list[str]]:
        """반려 사유는 판정(verdict.judge)의 학습자 축과 같은 기준(학생은 커버 대상만). 현업 모드는 우선순위에 따라 학생 사유를 건너뛰고 현업 지적을 더한다."""
        ids = {s.name: s.id for c in cur.courses for s in c.subjects}
        items, must_fix, reasons = [], {}, []
        # 판정 미통과면 1회 고친다 (2026-12-11): 현업 우선이어도 학생 가중 평균이 기준 미만이면 학생 사유로 반려
        learner_fail = (self.inp.practitioner and not self.inp.student_rejects and bool(v.personas)
                        and (avg := learner_avg(v.personas, v.weights)) < self.inp.threshold)
        if not (self.inp.student_rejects or learner_fail):   # 현업 우선: 학생 사유는 반려하지 않는다 (경고는 validate에서 남김)
            return self._practitioner_reject(ids, v, items, must_fix, reasons)
        if learner_fail:
            reasons.append(f"학습자 축 미달: 학생 가중 평균 {avg:.2f} < 기준 {self.inp.threshold}")
            votes: dict[str, float] = {}
            for p in self._covered(v):
                for title, lv in p.levels.items():
                    if lv == "low" and title in ids:
                        votes[title] = votes.get(title, 0) + v.weights.get(p.persona_id, 0)
            for title, _w in sorted(votes.items(), key=lambda kv: -kv[1])[:MAX_MUST_FIX_LOW]:
                must_fix.setdefault(ids[title], "학습자 축 미달: 학생 이해도 '하'")
            items += [{"source": f"학생 · {p.name}", "problem": g["problem"], "suggestion": g["suggestion"]}
                      for p in self._covered(v) for g in p.issues if g.get("severity") in ("critical", "major")]

        def gap_items(ps, label=""):
            return [{"source": f"학생 · {p.name}{label}", "problem": g["problem"], "suggestion": g["suggestion"]}
                    for p in ps for g in p.issues]

        covered = self._covered(v)
        uncovered = [p for p in covered if p.completion == "no"]
        edge = self._edge(v)
        if edge:
            reasons.append("커버 대상 수료 경계(여유 부족): " + ", ".join(f"{p.name} '하' {self._low_share(p):.0%}" for p in edge))
        uncovered = uncovered + edge          # 아래 반드시 고칠 교과·지적은 경계 학생도 함께 본다
        if uncovered:
            if uncovered != edge:
                reasons.insert(0, "커버 대상 수료 불가: " + ", ".join(p.name for p in uncovered if p not in edge))
            for p in uncovered:
                for g in p.issues:
                    if g["severity"] == "critical" and g["subject"] in ids:
                        must_fix.setdefault(ids[g["subject"]], f"{p.name} 수료 불가 원인")
            # 수료 못 하는 학생들이 '하'로 본 교과를 가중치 합이 큰 순으로
            # (학생 한 명 순서로 고르면 전공자 1명이 비전공자 3명보다 가중치가 커서 엉뚱한 교과가 먼저 뽑힌다)
            votes: dict[str, list[PersonaResult]] = {}
            for p in uncovered:
                for title, lv in p.levels.items():
                    if lv == "low" and title in ids:
                        votes.setdefault(title, []).append(p)
            ranked = sorted(votes.items(), key=lambda kv: -sum(v.weights.get(p.persona_id, 0) for p in kv[1]))
            for title, ps in ranked[:MAX_MUST_FIX_LOW]:
                must_fix.setdefault(ids[title], f"이해도 '하' (수료 불가·경계): {', '.join(p.name for p in ps)}")
            items += gap_items(uncovered)
        for title, names in hard_subjects(covered).items():
            reasons.append(f"{title}: 커버 대상 {len(names)}명이 이해도 '하'")
            if title in ids:
                must_fix.setdefault(ids[title], f"커버 대상 {len(names)}명 이해도 '하'")
            items += [{"source": f"학생 · {p.name}", "problem": g["problem"], "suggestion": g["suggestion"]}
                      for p in covered for g in p.issues if g["subject"] == title]
        for b in v.blocking_review:
            reasons.append(f"판단형 규정 치명적 위반: {b['problem']}")
            if b["subject"] in ids:
                must_fix.setdefault(ids[b["subject"]], "판단형 규정 위반")
            items.append({"source": "검증 에이전트", "problem": b["problem"], "suggestion": b["suggestion"]})
        if reasons:
            # 불가피 포함 학생은 반려 사유가 아니지만, 고칠 때 보충 경로를 함께 챙기도록 지적만 넘긴다
            support = [p for p in v.personas if self._scope(p.persona_id) == "support" and p.completion == "no"]
            items += gap_items(support, " (불가피 포함 — 보충 경로로 돕기)")
        if self.inp.practitioner:
            return self._practitioner_reject(ids, v, items, must_fix, reasons)
        return self._dedupe(items), must_fix, reasons

    def _practitioner_reject(self, ids: dict, v: Validation, items: list, must_fix: dict, reasons: list):
        if not self.inp.student_rejects:       # 학생 사유를 건너뛴 경우에도 검증 에이전트 치명적 위반은 반려
            for b in v.blocking_review:
                reasons.append(f"판단형 규정 치명적 위반: {b['problem']}")
                if b["subject"] in ids:
                    must_fix.setdefault(ids[b["subject"]], "판단형 규정 위반")
                items.append({"source": "검증 에이전트", "problem": b["problem"], "suggestion": b["suggestion"]})
        # 현업 피드백 반영 라운드: 근거 있는 치명적 + 개선권장 지적이 있으면 1회 고친다 (사소함은 운영자에게만)
        for b in v.practitioner_feedback:
            label = "현업 필수 기준 미충족"
            reasons.append(f"{label}: {b['kind']} {b['criterion']} — {b['problem']}")
            if b["subject"] in ids:
                must_fix.setdefault(ids[b["subject"]], label)
            items.append({"source": "현업 에이전트", "problem": b["problem"], "suggestion": b["suggestion"]})
        return self._dedupe(items), must_fix, reasons

    @staticmethod
    def _dedupe(items: list[dict]) -> list[dict]:
        seen, uniq = set(), []
        for it in items:
            if it["problem"] not in seen:
                seen.add(it["problem"])
                uniq.append(it)
        return uniq

    # ── ③ 검증 ──
    async def validate(self, cur: Curriculum, report: dict | None = None) -> Validation:
        i = self.inp
        report = report or ac.run_all(cur, i.conditions, i.rules, imported=i.imported)
        self.progress("③ " + ("검증·" if i.validator else "") + "학생" + ("·현업" if i.practitioner else "") + " 에이전트 동시 검토 중")
        self.reviews += 1
        self.stage = self.tracer.child(f"③ 검토 {self.reviews}회차", "chain")
        try:
            v = await self._review(cur, report)
        except BaseException as e:
            self.stage.end(error=f"{type(e).__name__}: {e}")
            raise
        self.stage.end({"students": {p.name: p.completion for p in v.personas},
                        "practitioner_blocking": len(v.blocking_practitioner),
                        "practitioner_feedback": len(v.practitioner_feedback), "warnings": v.student_warnings})
        self.stage = self.tracer
        return v

    async def _review(self, cur: Curriculum, report: dict) -> Validation:
        i = self.inp
        review_task = asyncio.create_task(self._validator(cur, report)) if i.validator else None
        prac_task = asyncio.create_task(self._practitioner(cur, report)) if i.practitioner else None
        personas, insufficient, journals, weights = await self._students(cur)
        review, blocking = await review_task if review_task else (None, [])
        prac, prac_block, prac_fb = await prac_task if prac_task else (None, [], [])
        warnings = []
        if i.practitioner and not i.student_rejects:
            warnings = [f"수료 불가 학생: {p.name} (비전공자 {i.conditions.non_major_ratio}% — 현업 우선이라 반려하지 않음)"
                        for p in personas if p.completion == "no"]
            warnings += [f"{t}: 학생 {len(n)}명이 이해도 '하' (현업 우선이라 반려하지 않음)" for t, n in hard_subjects(personas).items()]
        return Validation(check_report=report, personas=personas, insufficient=insufficient, weights=weights,
                          review=review, journals=journals, blocking_review=blocking, practitioner=prac,
                          blocking_practitioner=prac_block, practitioner_feedback=prac_fb, student_warnings=warnings)

    async def _practitioner(self, cur: Curriculum, report: dict) -> tuple[dict, list[dict], list[dict]]:
        tb = PractitionerToolbox(cur, self.inp.conditions, report)
        rec = self._recorder("현업 에이전트", self.stage)
        policy = self.policies.practitioner(tb) if self.policies.practitioner else None
        session = open_session(self.provider, tb, rec, self.ctx("agent:practitioner"), system=_prompt("practitioner_agent"),
                               tier="default", max_turns=PRACTITIONER_MAX_TURNS, policy=policy, api=True)
        async with self._sem_for(session), rec.closing(), session as s:
            await s.send("검토를 시작하세요. get_brief와 get_check_results부터 보세요.")
        return tb.result(), tb.blocking(), tb.feedback()

    async def _validator(self, cur: Curriculum, report: dict) -> tuple[ReviewResult | None, list[dict]]:
        i = self.inp
        tb = ValidatorToolbox(cur, i.conditions, i.rules, i.criteria, report, i.articles, i.announcement, imported=i.imported)
        rec = self._recorder("검증 에이전트", self.stage)
        policy = self.policies.validator(tb) if self.policies.validator else None
        session = open_session(self.provider, tb, rec, self.ctx("agent:validator"), system=_prompt("validator_agent"),
                               tier="default", max_turns=VALIDATOR_MAX_TURNS, policy=policy)
        async with self.sem, rec.closing(), session as s:
            await s.send("검토를 시작하세요. get_criteria와 get_check_results부터 보세요.")
        return tb.review_result(), tb.blocking()

    async def _student_run(self, cur: Curriculum, p: PersonaSpec, n: int) -> dict:
        tb = LearnerToolbox(cur, self.inp.conditions, p)
        rec = self._recorder(f"학생 에이전트 · {p.name}" + (f" #{n}" if n > 1 else ""), self.stage)
        policy = self.policies.student(tb) if self.policies.student else None
        session = open_session(self.provider, tb, rec, self.ctx(f"agent:student:{p.id}"), system=_prompt("student_agent"),
                               tier="quick", max_turns=STUDENT_MAX_TURNS, policy=policy, api=True)
        async with self._sem_for(session), rec.closing(), session as s:
            await s.send("수강을 시작하세요. 내 프로필부터 확인하세요.")
        return tb.run_result()

    def _borderline(self, roster: list[PersonaSpec], runs: dict[str, list[dict]]) -> list[PersonaSpec]:
        """커버 대상 중 수료 판정이 경계에 있는 학생 — 이들만 한 번 더 평가해 다수결을 안정시킨다."""
        return [p for p in roster if p.scope == "cover" and _borderline_runs(runs[p.id])]

    async def _students(self, cur: Curriculum):
        roster = [p for p in self.inp.roster if p.scope != "exclude"]     # 선발에서 제외한 학생은 평가하지 않는다
        runs: dict[str, list[dict]] = {p.id: [] for p in roster}
        weights = learner_weights({p.id: p.group for p in roster}, self.inp.conditions.non_major_ratio)

        async def round_(people: list[PersonaSpec]) -> None:
            results = await asyncio.gather(*(self._student_run(cur, p, len(runs[p.id]) + 1) for p in people))
            for p, r in zip(people, results, strict=True):
                runs[p.id].append(r)

        def aggregate():
            out = [(p, aggregate_learner(p.id, p.name, runs[p.id])) for p in roster]
            return [r for _, r in out if r], [p.name for p, r in out if r is None]

        await round_(roster)
        personas, insufficient = aggregate()
        retry = [p for p in roster if p.name in insufficient]          # 충실도에서 모두 빠진 학생은 한 번 다시
        if retry:
            await round_(retry)
            personas, insufficient = aggregate()
        rounds = 1
        while rounds < MAX_ROUNDS and personas:
            avg = learner_avg(personas, weights)
            if abs(avg - self.inp.threshold) <= BORDERLINE:            # 평균이 기준 근처: 전원 한 번 더
                self.progress(f"③ 기준 근처({avg:.2f}) — 학생 평가 {rounds + 1}회차")
                await round_(roster)
            elif not self.inp.practitioner and (shaky := self._borderline(roster, runs)):   # 현업 모드는 생략              # 수료 판정이 경계인 커버 대상만 한 번 더
                self.progress(f"③ 수료 판정 경계({', '.join(p.name for p in shaky)}) — 학생 평가 {rounds + 1}회차")
                await round_(shaky)
            else:
                break
            personas, insufficient = aggregate()
            rounds += 1
        journals = [{"persona_id": pid, "run": n + 1, **{k: r[k] for k in ("finished", "journal", "gaps", "fidelity")},
                     "scores": r.get("scores"), "completion": r.get("completion"), "summary": r.get("summary", "")}
                    for pid, rs in runs.items() for n, r in enumerate(rs)]
        return personas, insufficient, journals, weights


def _low_share(run: dict) -> float:
    j = run.get("journal") or []
    return sum(e["understanding"] == "하" for e in j) / max(len(j), 1)


def _borderline_runs(rs: list[dict]) -> bool:
    """수료 판정이 실행마다 갈리거나, 일지 '하' 비율이 수료 불가 경계 근처면 True (1회 실행 안정성)."""
    valid = [r for r in rs if r.get("finished") and not r.get("fidelity", {}).get("excluded")]
    if not valid:
        return False
    nos = {r.get("completion") == "불가" or _low_share(r) >= JOURNAL_NO for r in valid}
    return len(nos) > 1 or any(abs(_low_share(r) - JOURNAL_NO) <= EDGE_MARGIN for r in valid)


def run_generate(provider: Provider, inp: AgentInputs, ctx: Callable[[str], CallContext], progress: Callable[[str], None],
                 policies: Policies | None = None, trace_meta: dict | None = None,
                 tracer: Tracer | None = None) -> AgentOutcome:
    """tracer를 넘기면(작업 전체 기록) 그 아래에 ①~④를 남기고 닫지 않는다. 닫는 건 넘긴 쪽(workflow)."""
    own = tracer is None
    if own:
        tracer = Tracer.root("4단계 생성·검증 (에이전트)", {"mode": "수정" if inp.parent else "생성",
                                                       "course": inp.conditions.course_name, "feedback": inp.feedback},
                             trace_meta, tags=["generate"])
    pipe = Pipeline(provider, inp, ctx, progress, policies, tracer)
    try:
        out = asyncio.run(pipe.generate())
    except BaseException as e:
        if own:
            tracer.end(error=f"{type(e).__name__}: {e}")
        raise
    if own:
        tracer.end({"subjects": [s.name for c in out.curriculum.courses for s in c.subjects],
                    "rejections": out.rejections, "notes": out.notes})
    return out


def run_validate(provider: Provider, inp: AgentInputs, cur: Curriculum, ctx: Callable[[str], CallContext],
                 progress: Callable[[str], None], policies: Policies | None = None,
                 trace_meta: dict | None = None) -> tuple[Validation, list[dict]]:
    """가져온 편성표처럼 생성 없이 검증만 (③)."""
    inp.imported = True
    tracer = Tracer.root("4단계 검증만 (에이전트)", {"course": inp.conditions.course_name}, trace_meta, tags=["validate"])
    pipe = Pipeline(provider, inp, ctx, progress, policies, tracer)
    try:
        v = asyncio.run(pipe.validate(cur))
    except BaseException as e:
        tracer.end(error=f"{type(e).__name__}: {e}")
        raise
    tracer.end({"personas": [p.name for p in v.personas]})
    return v, pipe.trace()
