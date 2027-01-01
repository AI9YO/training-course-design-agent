"""과정 흐름 (Phase 1 설계 루프): 1단계 서류 → 2단계 규정 확인🔒 → 3단계 조건·의도·명단 → 4단계 생성·검증 → 5단계 수정 → 6단계 승인🔒.

- 오래 걸리는 AI 작업은 jobs 테이블에 상태를 남기는 백그라운드 스레드로 돈다(서버 재시작 시 '중단됨').
- 예산 상한에 걸리면 그때까지 만든 버전을 버리지 않고 '중단됨'으로 저장한다.
- [F] 객관 문제(코드 판정 위반)는 자동 재시도(최대 AUTO_RETRY회), 애매한 지적은 운영자가 고른다.
- 사람 관문(p4): 규정 확인, 승인은 운영자 확인 없이는 넘어가지 않는다.
"""

from __future__ import annotations

import json
import re
import threading
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from app import config
from app.agents.agentic.pipeline import AgentInputs, Policies, run_generate, run_validate
from app.agents.agentic.tracing import Tracer
from app.agents.debate_agents import dump, moderate, speak
from app.agents.design import (
    check_eligibility,
    evaluate_roster,
    generate_schedule,
    instruct,
    intent_check,
    review,
    suggest_personas,
)
from app.agents.detail import detail_all
from app.agents.forms import map_slots
from app.agents.materials import cross_check_quiz, make_material
from app.agents.notice_rules import extract_rules
from app.agents.prefill import find_fields
from app.agents.student import study
from app.agents.writers import PLACEHOLDER, write_blocks
from app.core import agent_checks
from app.core.debate import (
    MAX_ROUNDS,
    MIN_ROUNDS,
    Agreement,
    add_comment,
    apply_evidence_standard,
    apply_flags,
    check_reopen,
    close,
    consensus,
    detect_direction_conflicts,
    merge_duplicates,
    new_thread,
    record_agreements,
)
from app.core.detail_gate import fit_units, schedule_from_units
from app.core.detail_gate import gate as detail_gate
from app.core.diagnosis import conditions_key, diagnose
from app.core.diff import diff_versions, enforce_locks
from app.core.learning import compare, fidelity, grade, learning_verdict, matrix
from app.core.models import (
    AutoFix,
    Conditions,
    Curriculum,
    Finding,
    GateRecord,
    Instruction,
    PersonaSpec,
    ReviewResult,
    Rule,
    Version,
)
from app.core.ncs import ncs_units
from app.core.prefill import verify
from app.core.preflight import coverage_checks, preflight, project_ratio_floor
from app.core.rules.catalog import load_preset
from app.core.rules.crosscheck import crosscheck
from app.core.rules.engine import check
from app.core.rules.evidence import unmatched
from app.core.rules.merge import gate_blockers, groups, merge
from app.core.schedule_checks import check_schedule
from app.core.verdict import (
    DEFAULT_THRESHOLD,
    aggregate_persona,
    detect_oscillation,
    findings,
    judge,
    objective_feedback,
)
from app.docio.forms import docx_slots, fill_docx, fill_hwpx, hwpx_slots
from app.docio.regulations import builtin_articles, split_articles
from app.docio.regulations import search as search_regulations
from app.docio.split import find_parts
from app.docio.split import split as split_text
from app.eval import agent_metrics
from app.llm.base import MODELS, CallContext, LLMError, Provider
from app.llm.ledger import BudgetExceeded
from app.market.trend import market_trend
from app.store.db import Store

DOMAINS = Path(__file__).resolve().parents[2] / "data" / "domains"
AUTO_RETRY = 2
DOC_KINDS = ("announcement", "criteria", "form", "regulation", "institution", "other")
DEFAULT_RUNS = 3


def original_path(pid: str, did: str, filename: str) -> Path:
    """업로드 원본 위치. 파일 이름은 서류 id로만 만든다(경로 조작 방지), 확장자만 원본에서."""
    ext = Path(filename).suffix.lower()
    ext = ext if re.fullmatch(r"\.[a-z0-9]{1,5}", ext) else ""
    return config.WORKSPACE / pid / "uploads" / f"{did}{ext}"


def debate_participants(debate: dict, findings: list, roster: list[dict]) -> tuple[list[dict], list[str]]:
    """방향 충돌 토론의 양쪽 참여자와 근거 묶음. 지적 끝 괄호의 학생 이름이 그 쪽 참여자가 된다."""
    by_id = {f.id: f for f in findings}
    by_name = {p["name"]: p for p in roster}
    participants: list[dict] = []
    pool: list[str] = []
    for side, ids in (("늘리기·앞당기기", debate["up"]), ("줄이기·미루기", debate["down"])):
        for fid in ids:
            f = by_id[fid]
            pool += [f.problem, f.suggestion]
            names = re.findall(r"\(([^()]+)\)\s*$", f.problem)
            for n in (names[0].split(", ") if names else [f"{side} 검증원"]):
                if n not in [x["name"] for x in participants]:
                    prof = by_name.get(n, {}).get("profile", "검증 지적을 낸 쪽")
                    participants.append({"id": by_name.get(n, {}).get("id", n), "name": n, "profile": prof, "side": side})
        # 반복 평가에서 같은 학생이 양쪽 지적을 모두 냈으면 앞쪽에만 앉는다 → 빈 쪽은 지적을 대변하는 검증원이 맡는다
        if ids and side not in {x["side"] for x in participants}:
            participants.append({"id": f"advocate_{len(participants)}", "name": f"{side} 검증원",
                                 "profile": "이 쪽 지적을 대변하는 검증원", "side": side})
    return participants, pool


class JobCancelled(Exception):
    """운영자가 작업 취소를 눌렀다. 다음 진행 지점에서 멈추고 그때까지 결과는 남긴다."""


class FlowError(ValueError):
    """화면에 보여 줄 단계 진행 오류 (409/422)."""


def load_domain(domain_id: str) -> dict | None:
    p = DOMAINS / f"{domain_id}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def list_domains() -> list[dict]:
    """새 과정 만들기의 '과정 분야' 목록. macOS ._ 사본 같은 숨김 파일은 뺀다."""
    out = []
    for f in sorted(DOMAINS.glob("*.json")):
        if f.name.startswith("."):
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"id": f.stem, "name": d.get("name", f.stem), "description": d.get("description", "")})
    return out


def base_roster(domain_id: str) -> list[PersonaSpec]:
    d = load_domain(domain_id) or {}
    return [PersonaSpec.model_validate({**p, "origin": "base"}) for p in d.get("personas", [])]


# 학생 에이전트·커버 판정용 칸. 예전에 저장된 명단에는 없어서 기본값(group=non_major 등)으로 채워지면 틀린다.
AGENT_PERSONA_FIELDS = ("group", "knows", "doesnt_know", "review_hours", "cares_about", "level")


def hydrate_persona(p: PersonaSpec, domain_id: str) -> PersonaSpec:
    """저장되지 않은 에이전트용 칸을 같은 id의 도메인 기본 페르소나 값으로 채운다 (운영자가 정한 값은 그대로)."""
    base = {b.id: b for b in base_roster(domain_id)}.get(p.id)
    if base is None:
        return p
    missing = {k: getattr(base, k) for k in AGENT_PERSONA_FIELDS if k not in p.model_fields_set}
    return p.model_copy(update=missing) if missing else p


def roster_of(project: dict, active_only: bool = True) -> list[PersonaSpec]:
    return [hydrate_persona(PersonaSpec.model_validate(p), project.get("domain_id", "game_dev"))
            for p in project["data"].get("roster", []) if not active_only or p.get("status") == "active"]


def rules_of(project: dict) -> list[Rule]:
    return [Rule.model_validate(r) for r in project["data"].get("rules", [])]


class Workflow:
    def __init__(self, store: Store, provider_for: Callable[[str], Provider], pipeline: str = "quick",
                 policies: Policies | None = None):
        """pipeline: 'agent'(도구를 쓰는 생성·검증 에이전트) | 'quick'(단발 호출 워크플로). 과정 data.pipeline이 있으면 그쪽이 우선.
        policies: 시연·테스트 공급자에서 에이전트 대신 도구를 부르는 정책 (live에서는 쓰지 않음)."""
        self.store = store
        self.provider_for = provider_for
        self.traces: dict[str, Tracer] = {}     # 작업 id → LangSmith 트레이스 (끝나면 평가 점수를 붙이고 지움)
        self.pipeline = pipeline
        self.policies = policies

    def pipeline_of(self, project: dict) -> str:
        return project["data"].get("pipeline") or self.pipeline

    def _agentic(self, project: dict) -> bool:
        """에이전트 파이프라인(현업 에이전트 포함 모드도)인지."""
        return self.pipeline_of(project) in ("agent", "agent_practitioner")

    def _provider(self, project: dict) -> Provider:
        return self.provider_for(project["mode"])

    def _project(self, pid: str) -> dict:
        p = self.store.project(pid)
        if p is None:
            raise KeyError(f"없는 과정: {pid}")
        return p

    # ── 작업 실행기 ──
    def start_job(self, pid: str, kind: str, fn: Callable[[Callable[[str], None], str], object]) -> dict:
        if (active := self.store.active_job(pid)) is not None:
            raise FlowError(f"이미 진행 중인 작업이 있어요: {active['kind']} ({active['progress'] or '대기'})")
        job = self.store.create_job(pid, kind, code_version=config.CODE_VERSION)
        jid = job["id"]

        def progress(msg: str) -> None:
            if self.store.cancel_requested(jid):
                raise JobCancelled()
            self.store.update_job(jid, progress=msg)

        def run() -> None:
            self.store.update_job(jid, status="running", progress="시작")
            try:
                result = fn(progress, jid)
                self.store.update_job(jid, status="done", progress="완료", result=result)
            except BudgetExceeded as e:
                self.store.update_job(jid, status="stopped", error=f"{e} — 그때까지의 결과는 저장했어요.")
            except JobCancelled:
                self.store.update_job(jid, status="stopped", progress="취소됨",
                                      error="운영자가 작업을 취소했어요. 그때까지 만든 결과는 남아 있어요.")
            except (LLMError, FlowError) as e:
                self.store.update_job(jid, status="failed", error=str(e))
            except Exception as e:  # noqa: BLE001 — 예상 못한 오류도 작업 상태로 남긴다
                traceback.print_exc()
                self.store.update_job(jid, status="failed", error=f"내부 오류: {type(e).__name__}: {e}")
            self._send_scores(jid, kind)

        threading.Thread(target=run, name=f"job-{jid}", daemon=True).start()
        return self.store.job(jid)

    def _send_scores(self, jid: str, kind: str) -> None:
        """작업이 끝나면(실패 포함) 평가 지표를 계산해 LangSmith 트레이스에 점수로 붙인다. 실패해도 작업에는 영향 없음."""
        tracer = self.traces.pop(jid, None)
        if tracer is None or tracer.run is None:
            return
        try:
            runs = agent_metrics.load(self.store.path, None, [kind], None, job_ids=[jid])
            if runs:
                tracer.feedback(agent_metrics.job_scores(runs[0]))
        except Exception:  # noqa: BLE001
            traceback.print_exc()

    # ── 2단계 규정 ──
    def start_rule_extraction(self, pid: str) -> dict:
        project = self._project(pid)
        # 합본에서 나눈 '규정·지침'(공고 붙임의 운영 지침)도 공고의 일부라 함께 읽는다. 따로 올린 고시 원문은 c4b 검색용
        notice = "\n\n".join(d["text"] for d in self.store.docs(pid) if d["kind"] in ("announcement", "criteria")
                               or (d["kind"] == "regulation" and d["source_format"] == "split"))
        if not notice.strip():
            raise FlowError("공고문이나 심사기준 서류가 없어요. 1단계 서류에서 먼저 올려 주세요.")

        def fn(progress, jid):
            progress("AI가 공고에서 규정을 뽑는 중 (보통 1~2분)")
            notice_rules, profile = extract_rules(self._provider(project), notice,
                                                  CallContext(project=pid, step="notice_rules", run_id=jid))
            progress("사업 프리셋과 합치는 중")
            rules = merge(load_preset(project["preset_id"]).rules, notice_rules)
            self.store.update_project(pid, status="draft", data={
                "rules": [r.model_dump(mode="json") for r in rules],
                "notice": {"summary": profile.summary.model_dump(), "criteria": [c.model_dump() for c in profile.criteria],
                           "selection_rules": profile.selection_rules,
                           "documents": [d.model_dump() for d in profile.documents],
                           "operator_questions": [q.model_dump() for q in profile.operator_questions]},
                "unmatched_evidence": unmatched(rules),
            })
            prefill = self._prefill(self._project(pid), jid, progress)
            return {"rules": len(rules), "blockers": len(gate_blockers(rules)), "prefill": prefill}

        return self.start_job(pid, "rules", fn)

    # ── 3단계 조건 자동 채우기 (서류 → 칸, 인용 대조는 코드) ──
    def _prefill(self, project: dict, jid: str, progress) -> int | str:
        pid = project["id"]
        docs = [d for d in self.store.docs(pid) if d["kind"] in ("announcement", "criteria", "institution")]
        if not docs:
            return 0
        progress("서류에서 과정 조건 칸 찾는 중")
        tracks = list((load_domain(project["domain_id"]) or {}).get("tracks", {}).keys())
        try:
            found = find_fields(self._provider(project), docs, tracks, self._ctx(pid, jid, "prefill"))
        except LLMError as e:   # 자동 채우기 실패는 규정 추출을 막지 않는다
            self.store.update_project(pid, data={"prefill": {"fields": {}, "error": str(e)}})
            return f"실패: {e}"
        fields = verify(found, docs, tracks)
        self.store.update_project(pid, data={"prefill": {
            "fields": fields, "at": datetime.now().isoformat(timespec="seconds"), "doc_ids": [d["id"] for d in docs],
            "dropped": len(found) - len(fields)}})
        return len(fields)

    def start_prefill(self, pid: str) -> dict:
        self._project(pid)

        def fn(progress, jid):
            return {"prefill": self._prefill(self._project(pid), jid, progress)}

        return self.start_job(pid, "prefill", fn)

    def use_preset_only(self, pid: str) -> dict:
        """공고 없이 사업 프리셋만으로 시작(공고 미정 단계의 사전 설계)."""
        project = self._project(pid)
        rules = merge(load_preset(project["preset_id"]).rules, [])
        return self.store.update_project(pid, data={"rules": [r.model_dump(mode="json") for r in rules], "notice": {}})

    def decide_rule(self, pid: str, rule_id: str, decision: str, by: str, note: str = "") -> Rule:
        project = self._project(pid)
        if project["status"] not in ("draft",):
            raise FlowError("규정 확인 관문을 이미 통과했어요. 규정을 바꾸려면 규정 확인을 다시 열어 주세요.")
        rules = rules_of(project)
        hit = next((r for r in rules if r.id == rule_id), None)
        if hit is None:
            raise KeyError(f"없는 규정: {rule_id}")
        allowed = {"conflict": ("apply", "use_preset"), "missing_suspect": ("apply", "exclude")}.get(
            hit.merge_flag or "", ("apply", "exclude"))
        if decision not in allowed:
            raise FlowError(f"이 규정에 쓸 수 없는 결정입니다: {decision} (가능: {', '.join(allowed)})")
        hit.decision, hit.confirmed_by, hit.decision_note = decision, by, note
        self.store.update_project(pid, data={"rules": [r.model_dump(mode="json") for r in rules]})
        return hit

    def confirm_rules(self, pid: str, by: str) -> dict:
        project = self._project(pid)
        rules = rules_of(project)
        if not rules:
            raise FlowError("규정이 없어요. 공고에서 규정을 뽑거나 프리셋만으로 시작해 주세요.")
        if blockers := gate_blockers(rules):
            raise FlowError(f"확인하지 않은 규정이 {len(blockers)}건 있어요: {', '.join(r.id for r in blockers[:5])}")
        g = {k: len(v) for k, v in groups(rules).items()}
        decided = sum(1 for r in rules if r.decision)
        note = (f"규정 {len(rules)}건 (둘 다 {g['both']} · 공고 고유 {g['notice_only']} · 프리셋만 {g['preset_only']}"
                f" · 충돌 {g['conflict']}), 운영자 결정 {decided}건")
        self.store.record_gate(pid, GateRecord(gate="rules_confirmed", by=by, note=note))
        return self.store.update_project(pid, status="rules_confirmed")

    def reopen_rules(self, pid: str, by: str) -> dict:
        self.store.record_gate(pid, GateRecord(gate="rules_reopened", by=by))
        return self.store.update_project(pid, status="draft")

    # ── 3단계 조건 ──
    def set_conditions(self, pid: str, conditions: Conditions, roster: list[PersonaSpec], runs: int,
                       threshold: float) -> dict:
        project = self._project(pid)
        if project["status"] == "draft":
            raise FlowError("2단계 규정 확인 관문을 먼저 통과해 주세요.")
        if not [p for p in roster if p.status == "active"]:
            raise FlowError("평가 명단에 활성 페르소나가 한 명 이상 있어야 해요.")
        checks = preflight(conditions, rules_of(project), project.get("preset_id"))
        out_of_scope = [p.name for p in roster if p.status == "active" and p.eligible is False]
        if out_of_scope:
            checks.append({"level": "warn", "item": "평가 명단 대상 요건",
                           "detail": f"훈련 대상 요건 밖으로 판단된 페르소나가 평가에 들어가요: {', '.join(out_of_scope)}. "
                                     "실제 대상이라면 그대로 두고, 아니면 체크를 빼세요."})
        roster = [hydrate_persona(p, project.get("domain_id", "game_dev")) for p in roster]
        checks += coverage_checks(conditions, roster)
        data = {"conditions": conditions.model_dump(), "roster": [p.model_dump() for p in roster],
                "runs": max(1, min(runs, 5)), "threshold": threshold, "preflight": checks}
        status = project["status"] if project["status"] in ("in_review", "approved") else "conditions_set"
        return self.store.update_project(pid, status=status, data=data)

    def suggest(self, pid: str, conditions: Conditions, roster: list[PersonaSpec]) -> list[dict]:
        """[J] 조건 맞춤 추천 후보. 운영자가 켜기 전에는 평가에 쓰지 않는다(status=suggested)."""
        project = self._project(pid)
        out = suggest_personas(self._provider(project), conditions, roster, CallContext(project=pid, step="persona_suggest"))
        stamp = len(roster)
        return [PersonaSpec(id=f"sg_{stamp}_{i}", name=x["name"], profile=f"{x['profile']} (추천 이유: {x['reason']})",
                            origin="condition", status="suggested", level=x.get("level", 2),
                            group="major" if x.get("level", 2) >= 4 else "non_major").model_dump() for i, x in enumerate(out)]

    def split_preview(self, pid: str, did: str) -> list[dict]:
        doc = self.store.doc(did)
        if doc is None or doc["project_id"] != pid:
            raise KeyError("없는 서류")
        lines = doc["text"].splitlines()
        parts = find_parts(doc["text"])
        out = []
        for i, p in enumerate(parts):
            end = parts[i + 1]["start_line"] if i + 1 < len(parts) else len(lines)
            out.append(p | {"chars": len("\n".join(lines[p["start_line"]:end])),
                            "head": " ".join(x.strip() for x in lines[p["start_line"]:p["start_line"] + 3] if x.strip())[:120]})
        return out

    def split_doc(self, pid: str, did: str, parts: list[dict]) -> list[dict]:
        """c2b 운영자가 확인한 위치로 나눠 서류를 새로 만든다. 원본은 '기타'로 바꿔 두 번 읽히지 않게 한다."""
        doc = self.store.doc(did)
        if doc is None or doc["project_id"] != pid:
            raise KeyError("없는 서류")
        pieces = split_text(doc["text"], parts)
        if len(pieces) < 2:
            raise FlowError("나눌 위치가 두 곳 이상이어야 해요.")
        stem = Path(doc["filename"]).stem[:40]
        made = []
        for n, p in enumerate(pieces, 1):
            kind = p["kind"] if p["kind"] in DOC_KINDS else "other"
            d = self.store.add_doc(pid, filename=f"{stem} › {p['name']}", kind=kind, source_format="split", text=p["text"],
                                   warnings=[f"'{doc['filename']}'에서 나눈 서류 ({n}/{len(pieces)}, {p['start_line'] + 1}번째 줄부터)"])
            made.append({"id": d["id"], "filename": d["filename"], "kind": kind, "chars": len(p["text"])})
        self.store.update_doc(did, kind="other")
        return made

    def regulation_search(self, project: dict, c: Conditions) -> list[dict]:
        """c4b 조문 검색. 결과 목록(본문 제외)은 과정에 남겨 화면·교차 검사에서 쓴다."""
        uploaded = [{"filename": d["filename"], "text": d["text"]} for d in self.store.docs(project["id"])
                    if d["kind"] == "regulation"]
        regs = search_regulations(c, project.get("preset_id"), uploaded)
        brief = [{"article": a["article"], "source": a["source"], "score": a["score"], "excerpt": a["text"][:300]}
                 for a in regs]
        self.store.update_project(project["id"], data={"regulations": brief})
        project["data"]["regulations"] = brief
        return regs

    ELIG_WORDS = ("대상", "자격", "연령", "나이", "세 이하", "세 이상", "재직", "미취업", "실업", "졸업", "학력", "거주")

    def eligibility_requirement(self, project: dict, conditions: Conditions) -> str:
        """c6f 검사 기준: 과정 조건의 훈련 대상 + 공고 요약의 훈련 대상 + 대상 관련 규정 근거."""
        parts = []
        if (conditions.target or "").strip():
            parts.append(f"과정 조건의 훈련 대상: {conditions.target.strip()}")
        notice_target = ((project["data"].get("notice") or {}).get("summary") or {}).get("target", "")
        if str(notice_target).strip():
            parts.append(f"공고의 훈련 대상: {str(notice_target).strip()}")
        for r in rules_of(project):
            if r.decision == "exclude" or not any(w in r.item for w in self.ELIG_WORDS):
                continue
            quote = next((e.quote for e in r.evidence if e.quote), "")
            parts.append(f"규정 {r.id} {r.item}: {r.description or ''} {quote}".strip())
        return "\n".join(parts)[:4000]

    def eligibility(self, pid: str, conditions: Conditions, roster: list[PersonaSpec]) -> list[dict]:
        """c6f 평가 명단이 공고 훈련 대상에 드는지 검사. 결과는 표시·경고만 하고 명단은 운영자가 정한다(p4)."""
        project = self._project(pid)
        req = self.eligibility_requirement(project, conditions)
        if not req:
            raise FlowError("훈련 대상 요건이 없어요. 3단계의 '훈련 대상'을 적거나 공고에서 규정을 먼저 뽑아 주세요.")
        targets = [p for p in roster if p.status != "inactive"] or roster
        res = check_eligibility(self._provider(project), req, targets, CallContext(project=pid, step="eligibility"))
        return [p.model_copy(update=res.get(p.id, {})).model_dump() for p in roster]

    def estimate(self, project: dict, ledger) -> dict:
        roster = [p for p in project["data"].get("roster", []) if p.get("status") == "active"]
        runs = project["data"].get("runs", DEFAULT_RUNS)
        intent = bool((project["data"].get("conditions") or {}).get("design_intent", "").strip())
        if self._agentic(project):
            # 학생 에이전트는 1인 1회가 기본(기준 근처면 회차를 늘림). 반려 1회까지 고려해 1.5배로 잡는다
            calls = {"agent:generator": 1, "agent:validator": 1, "agent:student": len(roster), "intent": int(intent),
                     "instruct": 1}
            default = {"agent:generator": 1.2, "agent:validator": 0.4, "agent:student": 0.25, "intent": 0.04, "instruct": 0.05}
            factor = {"agent:generator": 1.5, "agent:validator": 1.5, "agent:student": 1.5}
            if self.pipeline_of(project) == "agent_practitioner":
                calls["agent:practitioner"], default["agent:practitioner"], factor["agent:practitioner"] = 1, 0.15, 1.5
        else:
            calls = {"schedule": 1, "persona": len(roster) * runs, "review": 1, "intent": int(intent), "instruct": 1}
            default = {"schedule": 0.15, "persona": 0.02, "review": 0.08, "intent": 0.04, "instruct": 0.05}
            factor = {}
        cost = 0.0
        known = True
        for step, n in calls.items():
            if not n:
                continue
            if step in ("persona", "agent:student"):
                med = ledger.estimate_prefix(f"{step}:")
            else:
                med = ledger.estimate(step=step)
            if med is None:
                known = False
                med = default[step]
            cost += med * n * factor.get(step, 1)
        return {"calls": calls, "total_calls": sum(calls.values()), "cost_usd": round(cost, 3),
                "basis": "지난 실행 중앙값" if known else "기본 추정치(실행 기록이 쌓이면 정확해져요)"}

    # ── 4단계 생성·검증 ──
    def _ctx(self, pid: str, jid: str, step: str) -> CallContext:
        if self.store.cancel_requested(jid):     # AI 호출 직전에도 취소를 확인한다
            raise JobCancelled()
        return CallContext(project=pid, step=step, run_id=jid)

    def _validate(self, provider: Provider, project: dict, v: Version, jid: str, progress,
                  with_learners: bool = True) -> Version:
        c = Conditions.model_validate(project["data"]["conditions"])
        rules = rules_of(project)
        v.checks = check(rules, v.curriculum)
        v.schedule_checks = check_schedule(v.curriculum, c, project_ratio_floor(c, rules))
        if with_learners:
            roster = [p for p in roster_of(project) if p.scope != "exclude"]     # 선발에서 제외한 학생은 평가하지 않는다
            v.roster = [p.id for p in roster]
            raw = evaluate_roster(provider, v.curriculum, roster, c, project["data"].get("runs", DEFAULT_RUNS),
                                  self._ctx(project["id"], jid, "persona"), progress)
            v.persona_results = [aggregate_persona(p.id, p.name, raw[p.id]) for p in roster if raw[p.id]]
            progress("심사위원 관점 검토 중")
            criteria = project["data"].get("notice", {}).get("criteria", [])
            v.review = review(provider, v.curriculum, rules, criteria, c, self._ctx(project["id"], jid, "review"))
        return self._judge(project, v)

    def _judge(self, project: dict, v: Version, weights: dict | None = None, insufficient: list[str] = (),
               extra_rule_fails: list[str] = (), soft_completion: list[str] = ()) -> Version:
        """2축 판정 + 지적 정리 (코드). 에이전트 파이프라인은 가중치·충실도·check_* FAIL을 함께 넘긴다."""
        rules = rules_of(project)
        threshold = project["data"].get("threshold", DEFAULT_THRESHOLD)
        v.verdict = judge(v.checks, v.schedule_checks, v.persona_results, v.review, threshold, weights=weights,
                          insufficient=list(insufficient), extra_rule_fails=list(extra_rule_fails),
                          soft_completion=list(soft_completion), roster=roster_of(project))
        v.diagnosis = diagnose(v, roster_of(project), Conditions.model_validate(project["data"]["conditions"]))
        fs = findings(v.checks, v.schedule_checks, v.persona_results, v.review, {r.id: r for r in rules}, v.practitioner)
        fs += [Finding(source="rule", nature="objective", severity="critical", problem=f"코드 점검: {x}",
                       suggestion="생성 에이전트 수정 모드에서 고치기") for x in extra_rule_fails]
        regs = project["data"].get("regulations")
        fs += crosscheck(v.curriculum, v.checks, rules, [a["article"] for a in regs] if regs is not None else None)
        subjects = [s.name for c_ in v.curriculum.courses for s in c_.subjects]
        fs = apply_evidence_standard(merge_duplicates(fs))
        agreements = [Agreement.model_validate(a) for a in project["data"].get("agreements", [])]
        v.findings = check_reopen(agreements, fs, subjects)
        v.debates = detect_direction_conflicts(v.findings, subjects)
        return v

    def _instruct(self, provider: Provider, project: dict, v: Version, jid: str, history: list[Version]) -> Version:
        c = Conditions.model_validate(project["data"]["conditions"])
        hist = [{"version": h.no, "avg": h.verdict.avg if h.verdict else None,
                 "instructions": [i.text for i in h.instructions if i.status == "applied"]} for h in history]
        out = instruct(provider, v.curriculum, c, v.verdict.model_dump(), [f.model_dump(mode="json") for f in v.findings
                       if f.nature == "ambiguous"][:20], hist, self._ctx(project["id"], jid, "instruct"))
        v.instructions = [Instruction(id=f"i{n}", text=t, source="instructor") for n, t in enumerate(out.instructions, 1)]
        v.operator_review = v.operator_review + out.operator_review + ([f"지적 충돌 정리: {out.conflicts}"] if out.conflicts else [])
        return v

    def _build(self, project: dict, jid: str, progress, origin: str, parent: Version | None,
               feedback: list[str], locks: list[str] | None = None, must_fix: dict[str, str] | None = None,
               max_rejections: int | None = None) -> Version:
        if self._agentic(project):
            return self._build_agent(project, jid, progress, origin, parent, feedback, locks, must_fix, max_rejections)
        pid = project["id"]
        provider = self._provider(project)
        c = Conditions.model_validate(project["data"]["conditions"])
        rules = rules_of(project)
        domain = load_domain(project["domain_id"])
        notice = project["data"].get("notice", {}).get("summary")
        regs = self.regulation_search(project, c)
        progress(f"운영 규정 조문 {len(regs)}개 찾음")
        cur: Curriculum | None = parent.curriculum if parent else None
        locks = [x for x in (locks or []) if parent and any(s.name == x for c_ in parent.curriculum.courses for s in c_.subjects)]
        lock_note = [f"[잠금] 다음 교과는 이름·주차·시간·내용을 그대로 둔다: {', '.join(locks)}"] if locks else []
        feedback = lock_note + list(feedback)
        fb = list(feedback)
        lock_log: list[str] = []
        fixes: list[AutoFix] = []
        history: list[list[str]] = []
        no = self.store.next_version_no(pid)
        v: Version | None = None
        for rnd in range(AUTO_RETRY + 1):
            progress(f"편성표 {'수정' if cur else '생성'} 중" + (f" (자동 재시도 {rnd}/{AUTO_RETRY})" if rnd else ""))
            new_cur, change = generate_schedule(provider, c, rules, domain, notice, self._ctx(pid, jid, "schedule"),
                                                previous=cur, feedback=fb, regulations=regs)
            if locks:
                new_cur, restored = enforce_locks(new_cur, parent.curriculum, locks)
                lock_log += restored
            v = Version(project_id=pid, no=no, origin=origin, parent=parent.no if parent else None,
                        curriculum=new_cur, change_summary=change, round=rnd + 1, locks=locks,
                        diff=diff_versions(parent.curriculum, new_cur) if parent else None)
            progress("규정·편성 검사 중 (코드)")
            v = self._validate(provider, project, v, jid, progress, with_learners=False)
            objective = objective_feedback(v.findings)
            history.append(objective)
            if osc := detect_oscillation(history):
                v.operator_review.append("진동 감지: 고쳤던 위반이 다시 나타나 자동 재시도를 멈춤 → " + "; ".join(osc))
                break
            if not objective or rnd == AUTO_RETRY:
                break
            fixes.append(AutoFix(round=rnd + 1, violations=objective))
            cur, fb = v.curriculum, list(feedback) + objective
        if fixes:
            remaining = objective_feedback(v.findings)
            fixes[-1].remaining = remaining
            fixes[-1].resolved = [x for x in fixes[-1].violations if x not in remaining]
        v.auto_fixes = fixes
        v.operator_review += list(dict.fromkeys(lock_log))
        return self._finish(provider, project, v, jid, progress)

    # ── 에이전트 파이프라인 (설계안: 생성 에이전트 → 완료 관문 → 검증·학생 에이전트 → 반려 1회) ──
    def _agent_inputs(self, project: dict, parent: Version | None = None, feedback: list[str] = (),
                      locks: list[str] = (), must_fix: dict[str, str] | None = None,
                      max_rejections: int | None = None) -> AgentInputs:
        docs = self.store.docs(project["id"])
        articles = builtin_articles() + [a for d in docs if d["kind"] == "regulation"
                                         for a in split_articles(d["text"], d["filename"])]
        notice = project["data"].get("notice") or {}
        return AgentInputs(
            conditions=Conditions.model_validate(project["data"]["conditions"]), rules=rules_of(project),
            roster=roster_of(project),
            threshold=project["data"].get("threshold", DEFAULT_THRESHOLD), notice_summary=notice.get("summary"),
            criteria=notice.get("criteria", []), domain=load_domain(project["domain_id"]), articles=articles,
            announcement="\n\n".join(d["text"] for d in docs if d["kind"] in ("announcement", "criteria") and d.get("text")),
            parent=parent.curriculum if parent else None, feedback=list(feedback), locks=list(locks),
            must_fix=dict(must_fix or {}), max_rejections=max_rejections,
            practitioner=self.pipeline_of(project) == "agent_practitioner",
            validator=config.VALIDATOR_AGENT,
            student_reject=bool(project["data"].get("student_reject", config.STUDENT_REJECT)),
            market=market_trend(self.store.path, project["domain_id"]), ncs=ncs_units(project["domain_id"]))

    def _build_agent(self, project: dict, jid: str, progress, origin: str, parent: Version | None,
                     feedback: list[str], locks: list[str] | None = None, must_fix: dict[str, str] | None = None,
                     max_rejections: int | None = None) -> Version:
        pid = project["id"]
        provider = self._provider(project)
        c = Conditions.model_validate(project["data"]["conditions"])
        regs = self.regulation_search(project, c)          # 조문 목록을 과정에 남겨 crosscheck 기준으로 쓴다
        progress(f"운영 규정 조문 {len(regs)}개 찾음")
        locks = [x for x in (locks or []) if parent and any(s.name == x for c_ in parent.curriculum.courses for s in c_.subjects)]
        inp = self._agent_inputs(project, parent, feedback, locks, must_fix, max_rejections)
        pipeline = self.pipeline_of(project)
        # LangSmith: 작업 하나 = 트레이스 하나 (①~④ 에이전트 + ⑤ 마무리). 키가 없으면 아무것도 안 함
        tracer = Tracer.root(f"생성 작업 · {c.course_name}",
                             {"mode": "수정" if parent else "생성", "course": c.course_name,
                              "feedback": list(feedback), "locks": locks},
                             {"project": pid, "job": jid, "origin": origin, "pipeline": pipeline,
                              "code_version": config.CODE_VERSION, "models": dict(MODELS),
                              "non_major_ratio": c.non_major_ratio, "students": len(inp.roster),
                              "ncs_units": len(inp.ncs)},   # 0이면 NCS 없이 돈 생성 (UCA_NCS=0 또는 분야에 없음)
                             tags=[pipeline, origin])
        self.traces[jid] = tracer
        try:
            v = self._build_agent_traced(project, jid, progress, origin, parent, provider, inp, locks, tracer)
        except BaseException as e:
            tracer.end(error=f"{type(e).__name__}: {e}")
            raise
        tracer.end({"version": v.no, "passed": v.verdict.passed if v.verdict else None,
                    "rejections": len(v.rejections), "subjects": sum(len(x.subjects) for x in v.curriculum.courses)})
        return v

    def _build_agent_traced(self, project: dict, jid: str, progress, origin: str, parent: Version | None,
                            provider: Provider, inp: AgentInputs, locks: list[str], tracer: Tracer) -> Version:
        pid = project["id"]
        out = run_generate(provider, inp, lambda step: self._ctx(pid, jid, step), progress, self.policies,
                           tracer=tracer)
        cur, lock_log = out.curriculum, []
        if locks:
            cur, lock_log = enforce_locks(cur, parent.curriculum, locks)
        if out.searched_articles:                          # 생성기가 직접 검색한 조문도 인용 허용 목록에 넣는다
            known = project["data"].get("regulations") or []
            extra = [{"article": a, "source": "생성 에이전트 검색", "score": 0, "excerpt": ""} for a in out.searched_articles
                     if a not in {k["article"] for k in known}]
            if extra:
                self.store.update_project(pid, data={"regulations": known + extra})
                project["data"]["regulations"] = known + extra
        v = Version(project_id=pid, no=self.store.next_version_no(pid), origin=origin, parent=parent.no if parent else None,
                    curriculum=cur, change_summary=out.change_summary, round=1 + len(out.rejections), locks=locks,
                    diff=diff_versions(parent.curriculum, cur) if parent else None, pipeline=self.pipeline_of(project),
                    agent_trace=out.trace, journals=out.validation.journals, rejections=out.rejections,
                    operator_review=out.notes + list(dict.fromkeys(lock_log)))
        v = self._apply_agent_validation(project, v, out.validation)
        return self._finish(provider, project, v, jid, progress, evaluate=False, tracer=tracer)

    def _apply_agent_validation(self, project: dict, v: Version, val) -> Version:
        """검증 에이전트·학생 에이전트 결과를 버전에 넣고 2축 판정을 낸다 (판정은 코드)."""
        c = Conditions.model_validate(project["data"]["conditions"])
        rules = rules_of(project)
        inp = self._agent_inputs(project)
        v.pipeline = "agent_practitioner" if inp.practitioner else "agent"
        v.practitioner = val.practitioner
        v.operator_review = list(dict.fromkeys(v.operator_review + val.student_warnings))
        v.checks = check(rules, v.curriculum)
        v.schedule_checks = check_schedule(v.curriculum, c, project_ratio_floor(c, rules))
        v.agent_checks = val.check_report
        v.roster = [p.id for p in inp.roster]
        v.persona_results, v.review = val.personas, val.review
        # 순서·빠진 것 FAIL은 생성 에이전트가 만든 편성표(계획이 있는 것)에만 규정 축으로 묻는다. 가져온 편성표는 퀴즈·숙련목표가 없다
        extra = agent_checks.blocking_fails(val.check_report, ("check_sequence", "check_coverage")) if v.curriculum.plan else []
        # 현업 우선(비전공자 비율 < 기준): 비전공자 학생의 '수료 불가'는 불합격 대신 경고
        soft = [] if inp.student_priority else [p.name for p in inp.roster if p.group != "major"]
        return self._judge(project, v, weights=val.weights, insufficient=val.insufficient, extra_rule_fails=extra,
                           soft_completion=soft)

    def _finish(self, provider: Provider, project: dict, v: Version, jid: str, progress, evaluate: bool = True,
                tracer: Tracer | None = None) -> Version:
        """학습자 평가 → 의도 대조 → 수정 지시 → 저장. 생성본과 가져온 편성표가 함께 쓴다.
        evaluate=False: 에이전트 파이프라인이 검증을 이미 끝낸 경우."""
        pid = project["id"]
        self.store.save_version(v)  # 학습자 평가 전에 한 번 저장 (예산 중단 대비)
        if evaluate:
            v = self._validate(provider, project, v, jid, progress, with_learners=True)
        tracer = tracer or Tracer()
        if v.verdict:
            tracer.log("⑤ 판정 (코드)", "chain", {}, v.verdict.model_dump(mode="json"))
        if c_intent := Conditions.model_validate(project["data"]["conditions"]).design_intent.strip():
            progress("설계 의도 대조 중 (블라인드 검증 뒤)")
            amb = [f.model_dump(mode="json") for f in v.findings if f.nature == "ambiguous" and not f.merged_into][:20]
            t = tracer.child("⑤ 설계 의도 대조", "chain", {"design_intent": c_intent, "ambiguous_findings": len(amb)})
            v.intent_check = intent_check(provider, v.curriculum, c_intent, amb, self._ctx(pid, jid, "intent"))
            t.end(v.intent_check)
            burden = {b["finding_id"]: b["reason"] for b in v.intent_check["burdens"]}
            for f in v.findings:
                if f.id in burden:
                    f.tags.append("의도 때문에 생긴 부담")
            if burden:
                v.debates.append({"id": "dbt_intent", "subject": "설계 의도", "trigger": "intent",
                                  "findings": list(burden), "reasons": burden})
        progress("수정 지시 정리 중")
        t = tracer.child("⑤ 수정 지시 정리", "chain")
        v = self._instruct(provider, project, v, jid, self.store.versions(pid)[-3:])
        t.end({"instructions": [i.text for i in v.instructions]})
        v.status = "validated"
        self.store.save_version(v)
        self.store.update_project(pid, status="in_review")
        return v

    def start_import(self, pid: str, cur: Curriculum, filename: str, by: str) -> dict:
        """[C] 두 번째 진입점: 이미 가진 편성표를 가져와 같은 검증을 돌린다(생성 없음)."""
        project = self._project(pid)
        if project["status"] in ("draft", "rules_confirmed"):
            raise FlowError("2단계 규정 확인과 3단계 조건 저장을 먼저 해 주세요. 가져온 편성표도 같은 규정·명단으로 검증해요.")
        self.store.record_gate(pid, GateRecord(gate="schedule_imported", by=by, note=filename))

        def fn(progress, jid):
            p_ = self._project(pid)
            v = Version(project_id=pid, no=self.store.next_version_no(pid), origin="manual", curriculum=cur,
                        change_summary=f"가져온 편성표: {filename}")
            if self._agentic(p_):
                prov = self._provider(p_)
                val, trace = run_validate(prov, self._agent_inputs(p_), cur, lambda step: self._ctx(pid, jid, step), progress,
                                          self.policies, {"project": pid, "job": jid, "mode": p_["mode"]})
                v.agent_trace, v.journals = trace, val.journals
                v = self._finish(prov, p_, self._apply_agent_validation(p_, v, val), jid, progress, evaluate=False)
                return {"version": v.no, "passed": v.verdict.passed if v.verdict else None}
            progress("규정·편성 검사 중 (코드)")
            v = self._validate(self._provider(p_), p_, v, jid, progress, with_learners=False)
            v = self._finish(self._provider(p_), p_, v, jid, progress)
            return {"version": v.no, "passed": v.verdict.passed if v.verdict else None}

        return self.start_job(pid, "import", fn)

    # ── 2회차: 실패 진단에 맞춘 경로 (docs/설계_커버리지_판정.md §7) ──
    SECOND_ATTEMPT_REJECTIONS = 3

    def start_second_attempt(self, pid: str, no: int, by: str) -> dict:
        """1회차 실패 진단(v.diagnosis)에 따라 2회차를 돌린다.

        revise = 막힌 교과 표적 수정(반드시 고칠 교과 지정, 자동 반려 3회) · revalidate = 같은 편성표 학생 평가만 다시 ·
        conditions = 3단계 조건이 바뀌었을 때만 새로 생성 (안 바뀌었으면 막고 바꿀 것을 알려 준다).
        """
        project = self._project(pid)
        v = self.store.version(pid, no)
        if v is None:
            raise KeyError(f"없는 버전: v{no}")
        if project["status"] == "approved":
            raise FlowError("승인된 과정이에요. 2회차를 돌리려면 승인을 취소해 주세요.")
        diag = v.diagnosis or diagnose(v, roster_of(project), Conditions.model_validate(project["data"]["conditions"]))
        if diag.get("passed"):
            raise FlowError(f"v{no}은(는) 이미 판정을 통과했어요.")
        route = diag.get("next")
        if route == "conditions":
            if conditions_key(project["data"]["conditions"]) == diag.get("conditions_key"):
                need = [f"{x['persona']}: " + " / ".join(o["label"] + (f" ({', '.join(o['add'])})" if o["add"] else "")
                                                         for o in x["options"]) for x in diag["causes"] if x["kind"] == "capacity"]
                raise FlowError("교과 수정만으로는 같은 실패가 반복돼요. 3단계 조건을 먼저 바꿔 주세요 — " + " | ".join(need))
            self.store.record_gate(pid, GateRecord(gate="revision_requested", by=by, note=f"v{no} 2회차: 조건 변경 후 새로 생성"))
            return self.start_generation(pid)
        if route == "revalidate":
            self.store.record_gate(pid, GateRecord(gate="revision_requested", by=by, note=f"v{no} 2회차: 학생 평가 다시"))
            return self._start_revalidate(pid, v)
        must_fix = {t: f"1회차 진단: {x['persona']} 수료 불가" for x in diag["causes"] if x["kind"] == "subjects"
                    for t in x.get("targets", [])}
        texts = [f for x in diag["causes"] if x["kind"] == "subjects" for f in x.get("feedback", [])]
        texts += [f"[규정] {r}" for x in diag["causes"] if x["kind"] == "rules" for r in x["detail"]]
        texts += objective_feedback(v.findings)
        if not texts and not must_fix:
            texts = [f"1회차 판정 실패 원인: {'; '.join(map(str, diag['causes'][0]['detail']))}"]
        self.store.record_gate(pid, GateRecord(gate="revision_requested", by=by,
                                               note=f"v{no} 2회차: 표적 수정 (반드시 고칠 교과 {len(must_fix)}개)"))

        def fn(progress, jid):
            nv = self._build(self._project(pid), jid, progress, "revised", v, texts, list(v.locks), must_fix,
                             self.SECOND_ATTEMPT_REJECTIONS)
            return {"version": nv.no, "passed": nv.verdict.passed if nv.verdict else None}

        return self.start_job(pid, "revise", fn)

    def _start_revalidate(self, pid: str, base: Version) -> dict:
        cur = base.curriculum.model_copy(deep=True)

        def fn(progress, jid):
            p_ = self._project(pid)
            v = Version(project_id=pid, no=self.store.next_version_no(pid), origin="revised", parent=base.no,
                        curriculum=cur, change_summary=f"v{base.no}과 같은 편성표 — 수료 판정이 갈려 학생 평가만 다시 함 (2회차)")
            if self._agentic(p_):
                prov = self._provider(p_)
                val, trace = run_validate(prov, self._agent_inputs(p_), cur, lambda step: self._ctx(pid, jid, step), progress,
                                          self.policies, {"project": pid, "job": jid, "mode": p_["mode"]})
                v.agent_trace, v.journals = trace, val.journals
                v = self._finish(prov, p_, self._apply_agent_validation(p_, v, val), jid, progress, evaluate=False)
            else:
                v = self._validate(self._provider(p_), p_, v, jid, progress)
                v = self._finish(self._provider(p_), p_, v, jid, progress)
            return {"version": v.no, "passed": v.verdict.passed if v.verdict else None}

        return self.start_job(pid, "revise", fn)

    def start_generation(self, pid: str) -> dict:
        project = self._project(pid)
        if project["status"] in ("draft", "rules_confirmed"):
            raise FlowError("3단계 조건을 먼저 저장해 주세요." if project["status"] == "rules_confirmed"
                            else "2단계 규정 확인 관문을 먼저 통과해 주세요.")
        stored = project["data"].get("preflight", [])
        if c := project["data"].get("conditions"):
            # 점검 규칙이 늘었거나 규정을 다시 확정했을 수 있어 저장값 대신 지금 다시 계산한다
            fresh = preflight(Conditions(**c), rules_of(project), project.get("preset_id")) + coverage_checks(Conditions(**c), roster_of(project))
            stored = fresh + [x for x in stored if x["item"] == "평가 명단 대상 요건"]
            project = self.store.update_project(pid, data={"preflight": stored})
        fails = [x for x in stored if x["level"] == "fail"]
        if fails:
            raise FlowError("실행 전 점검에 '불가' 항목이 있어요. 3단계 조건을 고쳐 주세요: "
                            + ", ".join(x["item"] for x in fails))

        def fn(progress, jid):
            v = self._build(self._project(pid), jid, progress, "generated", None, [])
            return {"version": v.no, "passed": v.verdict.passed if v.verdict else None}

        return self.start_job(pid, "generate", fn)

    # ── 5단계 수정 ──
    def start_revision(self, pid: str, base_no: int, accepted: list[str], free_text: str, by: str,
                       locks: list[str] | None = None) -> dict:
        project = self._project(pid)
        base = self.store.version(pid, base_no)
        if base is None:
            raise KeyError(f"없는 버전: v{base_no}")
        if project["status"] == "approved":
            raise FlowError("승인된 과정이에요. 수정하려면 승인을 취소해 주세요.")
        texts = [i.text for i in base.instructions if i.id in accepted]
        if free_text.strip():
            texts.append(free_text.strip())
        texts += objective_feedback(base.findings)
        if not texts:
            raise FlowError("반영할 지시를 하나 이상 고르거나 직접 적어 주세요.")
        locks = list(locks or [])
        for i in base.instructions:
            i.status = "applied" if i.id in accepted else ("rejected" if i.status == "proposed" else i.status)
        if free_text.strip():
            base.instructions.append(Instruction(id=f"o{len(base.instructions) + 1}", text=free_text.strip(),
                                                 source="operator", status="applied"))
        self.store.save_version(base)
        subjects = [s.name for c_ in base.curriculum.courses for s in c_.subjects]
        prev = [Agreement.model_validate(a) for a in project["data"].get("agreements", [])]
        agreements = record_agreements(prev, base.findings, subjects, texts, by, base.no)
        self.store.update_project(pid, data={"agreements": [a.model_dump() for a in agreements]})
        self.store.record_gate(pid, GateRecord(gate="revision_requested", by=by, note=f"v{base_no} 기반, 지시 {len(texts)}건" + (f", 잠금 {len(locks)}건" if locks else "")))

        def fn(progress, jid):
            origin = "feedback_applied" if accepted else "revised"   # 검증 지시 반영 vs 운영자 자연어 수정
            v = self._build(self._project(pid), jid, progress, origin, base, texts, locks)
            return {"version": v.no, "passed": v.verdict.passed if v.verdict else None}

        return self.start_job(pid, "revise", fn)

    def institution_text(self, pid: str) -> str:
        """'기관 정보'로 분류된 서류 본문 — 초안·서식 채우기의 기관 사실 근거."""
        return "\n\n".join(f"[{d['filename']}]\n{d['text']}" for d in self.store.docs(pid) if d["kind"] == "institution")

    # ── 8단계 제출 서류 초안 ([G] 공통 서술 블록 → c10b) ──
    def start_documents(self, pid: str, no: int) -> dict:
        project = self._project(pid)
        v = self.store.version(pid, no)
        if v is None:
            raise KeyError(f"없는 버전: v{no}")
        if v.status != "validated":
            raise FlowError("검증이 끝난 버전으로만 서류 초안을 만들 수 있어요.")

        def fn(progress, jid):
            progress("공통 서술 블록 작성 중 (보통 1~2분)")
            c = Conditions.model_validate(project["data"]["conditions"])
            draft = write_blocks(self._provider(project), v.curriculum, c, project["data"].get("notice", {}),
                                 self._ctx(pid, jid, "writers"), institution=self.institution_text(pid))
            draft["version"] = no
            drafts = dict(self._project(pid)["data"].get("drafts", {}))
            drafts[str(no)] = draft
            self.store.update_project(pid, data={"drafts": drafts})
            return {"version": no, "operator_needed": len(draft["operator_needed"])}

        return self.start_job(pid, "documents", fn)

    # ── 7단계 학습 자료 (c9a · c9b) ──
    def start_material(self, pid: str, no: int, subject_id: str, cross: bool) -> dict:
        project = self._project(pid)
        v = self.store.version(pid, no)
        if v is None:
            raise KeyError(f"없는 버전: v{no}")
        subj = next((s for c_ in v.curriculum.courses for s in c_.subjects if s.id == subject_id), None)
        if subj is None:
            raise KeyError(f"없는 교과: {subject_id}")

        def fn(progress, jid):
            progress(f"'{subj.name}' 학습 자료 작성 중")
            c = Conditions.model_validate(project["data"]["conditions"])
            prov = self._provider(project)
            mat = make_material(prov, subj, c, self._ctx(pid, jid, "materials"))
            check_ = None
            if cross:
                progress("퀴즈 교차 검사 중 (정답을 숨기고 다시 풀기)")
                check_ = cross_check_quiz(prov, mat, self._ctx(pid, jid, "quiz_check"))
            mats = dict(self._project(pid)["data"].get("materials", {}))
            mats[f"{no}:{subject_id}"] = {"version": no, "subject_id": subject_id, "subject": subj.name,
                                         "material": mat, "check": check_}
            self.store.update_project(pid, data={"materials": mats})
            bad = sum(1 for x in (check_ or []) if not x["ok"])
            return {"subject": subj.name, "quiz": len(mat["quiz"]), "check_mismatch": bad if cross else None}

        return self.start_job(pid, "materials", fn)

    # ── c5b 상세화 ──
    def start_detail(self, pid: str, no: int) -> dict:
        """편성은 고정하고 목표·KC·단원·자료 목록을 붙인 새 버전(depth=detailed)을 만든다.
        편성이 같으므로 검증 결과는 부모 버전 것을 그대로 쓴다(추가 평가 없음)."""
        project = self._project(pid)
        base = self.store.version(pid, no)
        if base is None:
            raise KeyError(f"없는 버전: v{no}")
        if base.status != "validated":
            raise FlowError("검증이 끝난 버전만 상세화할 수 있어요.")

        def fn(progress, jid):
            c = Conditions.model_validate(project["data"]["conditions"])
            detail = detail_all(self._provider(project), base.curriculum, c, pid, jid, progress)
            detail["gate"] = detail_gate(base.curriculum, detail)
            v = base.model_copy(deep=True)
            v.no, v.parent, v.depth, v.detail, v.approved = self.store.next_version_no(pid), base.no, "detailed", detail, None
            v.change_summary = f"v{base.no} 상세화 (편성 그대로)"
            v.created_at = datetime.now()
            self.store.save_version(v)
            return {"version": v.no, "gate_ok": detail["gate"]["ok"], "deviation": detail["gate"]["deviation"]}

        return self.start_job(pid, "detail", fn)

    def resolve_deviation(self, pid: str, no: int, choice: str, by: str) -> dict:
        """편성 이탈 해결: fit_detail = 상세를 편성에 맞춤(코드) / update_schedule = 편성표에 반영해 새 버전 재검증."""
        v = self.store.version(pid, no)
        if v is None or not v.detail:
            raise KeyError(f"상세 설계가 없는 버전: v{no}")
        if choice == "fit_detail":
            v.detail = fit_units(v.curriculum, v.detail)
            v.detail["gate"] = detail_gate(v.curriculum, v.detail)
            self.store.save_version(v)
            self.store.record_gate(pid, GateRecord(gate="deviation_fit_detail", by=by, note=f"v{no}"))
            return {"version": no, "gate": v.detail["gate"]}
        if choice != "update_schedule":
            raise FlowError("choice는 fit_detail 또는 update_schedule이에요.")
        cur = schedule_from_units(v.curriculum, v.detail)
        detail = v.detail
        self.store.record_gate(pid, GateRecord(gate="deviation_update_schedule", by=by, note=f"v{no}"))

        def fn(progress, jid):
            p_ = self._project(pid)
            nv = Version(project_id=pid, no=self.store.next_version_no(pid), origin="revised", parent=no,
                         depth="detailed", curriculum=cur, change_summary=f"v{no} 상세 설계의 단원 시간을 편성표에 반영",
                         diff=diff_versions(v.curriculum, cur))
            nv.detail = {**detail, "gate": detail_gate(cur, detail)}
            progress("바뀐 편성표 규정·편성 검사 중 (코드)")
            nv = self._validate(self._provider(p_), p_, nv, jid, progress, with_learners=False)
            nv = self._finish(self._provider(p_), p_, nv, jid, progress)
            return {"version": nv.no, "passed": nv.verdict.passed if nv.verdict else None}

        return self.start_job(pid, "revise", fn)

    # ── 5단계 에이전트 토론 (§4.3 d3) ──
    def start_debate(self, pid: str, no: int, debate_id: str) -> dict:
        project = self._project(pid)
        v = self.store.version(pid, no)
        if v is None:
            raise KeyError(f"없는 버전: v{no}")
        debate = next((d for d in v.debates if d["id"] == debate_id), None)
        if debate is None or debate.get("trigger") != "direction":
            raise KeyError(f"토론할 수 있는 쟁점이 아니에요: {debate_id}")
        participants, pool = debate_participants(debate, v.findings, project["data"].get("roster", []))
        subj =next((s for c_ in v.curriculum.courses for s in c_.subjects if s.name == debate["subject"]), None)
        if subj:
            pool.append(f"{subj.name}: {subj.week_start}~{subj.week_end}주차, 이론 {subj.hours.theory:g} · 실습 "
                        f"{subj.hours.practice:g} · 프로젝트 {subj.hours.project:g}시간")
        sides = {p_["side"] for p_ in participants}
        if len(sides) < 2:
            raise FlowError("양쪽 참여자를 찾지 못해 토론을 열 수 없어요.")

        def fn(progress, jid):
            prov = self._provider(project)
            th = new_thread(debate, participants)
            agreed, mediation = None, ""
            for rnd in range(1, MAX_ROUNDS + 1):
                th["round"] = rnd
                for who in th["participants"]:
                    progress(f"토론 {rnd}라운드 · {who['name']} 발언")
                    t = speak(prov, who, debate, pool, th["comments"], rnd, self._ctx(pid, jid, f"debate:{who['id']}"))
                    add_comment(th, who["name"], who["id"], who["side"], dump(t), pool)
                progress(f"토론 {rnd}라운드 · 사회자 정리")
                m = moderate(prov, debate, pool, th["comments"], self._ctx(pid, jid, "moderator"))
                apply_flags(th, [f.model_dump() for f in m.flags])
                th["round"] = rnd + 1
                if rnd >= MIN_ROUNDS and (agreed := consensus(th, [x["id"] for x in th["participants"]])):
                    break
                if m.mediation_needed and rnd >= MIN_ROUNDS:
                    mediation = m.mediation_issue
                    break
            th["round"] = min(th["round"], MAX_ROUNDS)
            close(th, agreed, mediation)
            cur = self.store.version(pid, no)
            for d in cur.debates:
                if d["id"] == debate_id:
                    d["thread"] = th
            self.store.save_version(cur)
            return {"status": th["status"], "comments": len(th["comments"])}

        return self.start_job(pid, "debate", fn)

    # ── 8단계 c10a 기관 서식 원본 채우기 ──
    def start_form_fill(self, pid: str, no: int, did: str) -> dict:
        self._project(pid)
        v = self.store.version(pid, no)
        doc = self.store.doc(did)
        if v is None or doc is None or doc["project_id"] != pid:
            raise KeyError("없는 버전이나 서류예요")
        src = original_path(pid, did, doc["filename"])
        ext = src.suffix
        if ext not in (".docx", ".hwpx") or not src.exists():
            raise FlowError("DOCX·HWPX 서식만 채울 수 있어요(원본 파일이 필요해요). HWP·PDF 서식은 한글에서 HWPX로 저장해 올려 주세요.")
        data = src.read_bytes()
        slots = docx_slots(data) if ext == ".docx" else hwpx_slots(data)
        if not slots:
            raise FlowError("채울 칸을 찾지 못했어요. 표의 '항목명 | 빈 칸'·'머리행 아래 빈 칸' 구조나 {{항목}} 자리 표시가 있어야 해요.")

        def fn(progress, jid):
            progress(f"서식 칸 {len(slots)}개에 넣을 값 고르는 중")
            p_ = self._project(pid)
            c = Conditions.model_validate(p_["data"]["conditions"])
            subs = [s_ for c_ in v.curriculum.courses for s_ in c_.subjects]
            total = sum(s_.hours.total for s_ in subs)
            draft = p_["data"].get("drafts", {}).get(str(no), {})
            facts = {"과정 조건": c.model_dump(exclude={"design_intent"}),
                     "계산값": {"총 훈련시간": total, "프로젝트 시간": sum(s_.hours.project for s_ in subs),
                              "편성 주수": max((s_.week_end or 0) for s_ in subs), "개강일": c.start_date,
                              "종료일": v.curriculum.courses[0].end_date, "교과 수": len(subs)},
                     "교과 목록": [f"{s_.name} ({s_.week_start}~{s_.week_end}주, {s_.hours.total:g}시간)" for s_ in subs],
                     "공고 요약": p_["data"].get("notice", {}).get("summary", {}),
                     "서술 블록": draft.get("blocks", {}),
                     "기관 정보": self.institution_text(pid)[:12000] or "(없음)"}
            values = map_slots(self._provider(p_), [s_.__dict__ for s_ in slots], facts, self._ctx(pid, jid, "forms"))
            progress("원본 서식에 쓰는 중")
            info = self._write_form(pid, no, did, doc, [s_.__dict__ for s_ in slots], values)
            return {"slots": len(slots), "filled": info["filled"], "needed": len(info["needed"])}

        return self.start_job(pid, "forms", fn)

    def _write_form(self, pid: str, no: int, did: str, doc: dict, slot_list: list[dict], values: dict[str, str]) -> dict:
        """원본 서식에 값을 쓰고 기록을 남긴다. 고칠 때도 언제나 '원본'에서 다시 쓴다(덧쓰기 누적 방지)."""
        src = original_path(pid, did, doc["filename"])
        data, ext = src.read_bytes(), src.suffix
        skipped: list[str] = []
        if ext == ".docx":
            out = fill_docx(data, values)
        else:
            out, skipped = fill_hwpx(data, values)
        dest = config.WORKSPACE / pid / "forms" / f"{did}_v{no}{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(out)
        needed = sorted({m.strip() for val in values.values() for m in PLACEHOLDER.findall(val)})
        forms = dict(self._project(pid)["data"].get("forms", {}))
        info = {"version": no, "doc_id": did, "source": doc["filename"], "path": str(dest),
                "slots": len(slot_list), "filled": len(values), "needed": needed, "skipped": skipped,
                "empty": [s_["label"] for s_ in slot_list if s_["id"] not in values],
                "slot_list": slot_list, "values": values}
        forms[f"{no}:{did}"] = info
        self.store.update_project(pid, data={"forms": forms})
        return info

    def form_preview(self, pid: str, no: int, did: str) -> dict:
        info = self._project(pid)["data"].get("forms", {}).get(f"{no}:{did}")
        if not info:
            raise KeyError("아직 채우지 않은 서식이에요")
        if "slot_list" not in info:
            raise KeyError("이전 방식으로 채운 서식이라 미리볼 수 없어요. 한 번 더 채워 주세요")
        vals = info["values"]
        return {"source": info["source"], "filled": info["filled"],
                "slots": [{"id": s_["id"], "label": s_["label"], "context": s_.get("context", ""), "value": vals.get(s_["id"], ""),
                           "needs_check": not vals.get(s_["id"]) or bool(PLACEHOLDER.search(vals.get(s_["id"], "")))}
                          for s_ in info["slot_list"]]}

    def form_update(self, pid: str, no: int, did: str, changes: dict[str, str]) -> dict:
        """c10a 운영자가 미리보기에서 고친 값(p4)을 원본 서식에 다시 쓴다. 칸 목록에 없는 id는 무시."""
        info = self._project(pid)["data"].get("forms", {}).get(f"{no}:{did}")
        doc = self.store.doc(did)
        if not info or "slot_list" not in info or doc is None:
            raise KeyError("아직 채우지 않은 서식이에요")
        ids = {s_["id"] for s_ in info["slot_list"]}
        values = dict(info["values"])
        for k, v in changes.items():
            if k in ids:
                if v.strip():
                    values[k] = v.strip()[:2000]
                else:
                    values.pop(k, None)
        self._write_form(pid, no, did, doc, info["slot_list"], values)
        return self.form_preview(pid, no, did)

    # ── Phase 3 학습 시뮬레이션 (c6b·c6c·[D]·c7b·[E]) ──
    def start_simulation(self, pid: str, no: int, n_subjects: int = 2, cross: bool = False) -> dict:
        project = self._project(pid)
        v = self.store.version(pid, no)
        if v is None:
            raise KeyError(f"없는 버전: v{no}")
        if not v.persona_results:
            raise FlowError("페르소나 평가가 끝난 버전만 시뮬레이션할 수 있어요(예측과 비교해야 해요).")
        roster = roster_of(project)
        subjects = sorted([s_ for c_ in v.curriculum.courses for s_ in c_.subjects],
                          key=lambda s_: (s_.week_start or 0, s_.week_end or 0))[: max(1, min(n_subjects, 4))]

        def fn(progress, jid):
            prov = self._provider(project)
            c = Conditions.model_validate(project["data"]["conditions"])
            mats = dict(self._project(pid)["data"].get("materials", {}))
            for s_ in subjects:
                key = f"{no}:{s_.id}"
                if key not in mats or (cross and mats[key].get("check") is None):
                    progress(f"'{s_.name}' 학습 자료 준비 중")
                    mat = mats[key]["material"] if key in mats else make_material(prov, s_, c, self._ctx(pid, jid, "materials"))
                    chk = cross_check_quiz(prov, mat, self._ctx(pid, jid, "quiz_check")) if cross else None
                    mats[key] = {"version": no, "subject_id": s_.id, "subject": s_.name, "material": mat, "check": chk}
            self.store.update_project(pid, data={"materials": mats})
            predicted = {pr.persona_id: pr.levels for pr in v.persona_results}
            jobs = [(p_, s_) for p_ in roster for s_ in subjects]
            rows = []
            with ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(study, prov, p_, s_.name, mats[f"{no}:{s_.id}"]["material"],
                                  self._ctx(pid, jid, f"student:{p_.id}")): (p_, s_) for p_, s_ in jobs}
                for n, f in enumerate(as_completed(futs), 1):
                    p_, s_ = futs[f]
                    run = f.result()
                    g = grade(run, mats[f"{no}:{s_.id}"]["material"])
                    pred = predicted.get(p_.id, {}).get(s_.name)
                    row = {"persona": p_.name, "persona_id": p_.id, "subject": s_.name, "predicted": pred, **g,
                           "practice_done": run["practice_done"], "stuck": len(run["stuck"]), "stuck_detail": run["stuck"],
                           "extra_hours": run["extra_hours"], "note": run["note"],
                           "completed": run["practice_done"] and g["quiz_rate"] >= 0.6}
                    row["fidelity"] = fidelity(pred, run, g)
                    self.store.add_learning_run(pid, no, p_.id, s_.name, row)
                    rows.append(row)
                    progress(f"학생 에이전트 학습 {n}/{len(jobs)}")
            cmp_ = compare(rows)
            fresh = self.store.version(pid, no)
            checks = {s_.name: (None if mats[f"{no}:{s_.id}"].get("check") is None
                                else sum(1 for x in mats[f"{no}:{s_.id}"]["check"] if not x["ok"])) for s_ in subjects}
            lv = learning_verdict(rows, bool(v.verdict and v.verdict.rules.passed), checks,
                                  {s_.name: s_.hours.total for s_ in subjects}, bool(fresh and fresh.approved))
            sim = {"version": no, "subjects": [s_.name for s_ in subjects], "personas": [p_.name for p_ in roster],
                   "rows": rows, "compare": cmp_, "verdict": lv,
                   "matrix": matrix(bool(v.verdict and v.verdict.passed), lv["overall"]),
                   "at": datetime.now().isoformat(timespec="seconds")}
            p_now = self._project(pid)["data"]
            sims = dict(p_now.get("simulations", {}))
            sims[str(no)] = sim
            log = list(p_now.get("calibration_log", [])) + [{"version": no, "at": sim["at"], **{k: cmp_[k] for k in
                                                                                               ("compared", "hits", "hit_rate")}}]
            self.store.update_project(pid, data={"simulations": sims, "calibration_log": log})
            return {"overall": lv["overall"], "hit_rate": cmp_["hit_rate"], "runs": len(rows)}

        return self.start_job(pid, "simulate", fn)

    # ── 6단계 승인 ──
    def approve(self, pid: str, no: int, by: str, note: str = "") -> Version:
        v = self.store.version(pid, no)
        if v is None:
            raise KeyError(f"없는 버전: v{no}")
        if v.status != "validated" or v.verdict is None:
            raise FlowError("검증이 끝난 버전만 승인할 수 있어요.")
        if not v.verdict.passed and not note.strip():
            raise FlowError("판정을 통과하지 못한 버전이에요. 그래도 승인하려면 사유를 적어 주세요.")
        v.approved = GateRecord(gate="approved", by=by, note=note)
        self.store.save_version(v)
        self.store.record_gate(pid, GateRecord(gate="approved", by=by, note=f"v{no} " + note))
        self.store.update_project(pid, status="approved", data={"approved_version": no})
        return v

    def unapprove(self, pid: str, by: str) -> dict:
        project = self._project(pid)
        no = project["data"].get("approved_version")
        if no and (v := self.store.version(pid, no)):
            v.approved = None
            self.store.save_version(v)
        self.store.record_gate(pid, GateRecord(gate="approval_revoked", by=by, note=f"v{no}"))
        return self.store.update_project(pid, status="in_review", data={"approved_version": None})


def summarize_review(r: ReviewResult | None) -> str | None:
    return None if r is None or r.expected_total is None else f"{r.expected_total:g}/{r.max_total:g}"
