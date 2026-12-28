"""생성 에이전트 메타몰픽 평가 (오프라인 평가 전용 — 생성 에이전트에 절대 보여 주지 않는다).

입력을 바꿔 만든 커리큘럼 두 개(원본·변형)를 LLM judge가 기대 관계에 따라 교과목 편성·학습 목표를 0~4점으로,
코드가 시간 분배(총시간·프로젝트 비율·기초 비율)를 검사한다. 설계: Obsidian '생성 agent 평가지표' 2차 설계.
자료: data/eval/generator_metamorphic/ (scenarios.json, relations.json, judge_system.md, judge_request.md)

쓰는 곳: scripts/eval/generator_metamorphic.py(일괄 실행), POST /api/eval/judge(데모 서버, UCA_EVAL_API=1일 때만).
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DATA = Path(__file__).resolve().parents[2] / "data" / "eval" / "generator_metamorphic"

PASS_SCORE = 3                           # judge 항목(편성·목표·해당되는 의도 반영) 모두 이 점수 이상 + 코드 검사 모두 통과 = 통과
STABLE_SHARE = 0.05                      # role_share_stable: 역할별 시간 비중 차이 허용 (5%p)
JUDGE_EFFORT = "high"

FIELD_KO = {"domain": "직무 분야", "course_name": "과정명", "target_job": "목표 직무", "job_code": "직종 코드", "track": "트랙",
            "total_hours": "총 훈련시간", "months": "기간(개월)", "non_major_ratio": "비전공자 예상 비율(%)", "target": "훈련 대상",
            "design_intent": "설계 의도", "purpose": "교육 목적", "min_project_ratio": "프로젝트 최소 비율",
            "days_per_week": "주당 훈련일", "daily_hours": "1일 훈련시간"}
COND_FIELDS = ("course_name", "target_job", "job_code", "track", "total_hours", "months", "non_major_ratio", "target",
               "design_intent", "purpose", "min_project_ratio", "days_per_week", "daily_hours")
TRACK_KO = {"common": "공통", "track": "트랙", "capstone": "프로젝트"}


# ── judge 출력 형식 ──────────────────────────────────────────

class SubjectComposition(BaseModel):
    score: int = Field(ge=0, le=4)
    preserved_subjects: list[str] = Field(default_factory=list)
    appropriately_changed_subjects: list[str] = Field(default_factory=list)
    missing_subjects: list[str] = Field(default_factory=list)
    unnecessarily_changed_subjects: list[str] = Field(default_factory=list)
    reason: str


class LearningGoals(BaseModel):
    score: int = Field(ge=0, le=4)
    appropriately_preserved_goals: list[str] = Field(default_factory=list)
    appropriately_changed_goals: list[str] = Field(default_factory=list)
    missing_changes: list[str] = Field(default_factory=list)
    unnecessary_changes: list[str] = Field(default_factory=list)
    reason: str


class SubjectRole(BaseModel):
    name: str
    role: Literal["기초", "핵심", "프로젝트"]


class SubjectRoles(BaseModel):
    source: list[SubjectRole]
    followup: list[SubjectRole]


class IntentReflection(BaseModel):
    """설계 의도 반영 (기업 직무와 연결되는가): 의도가 요청한 핵심 업무를 훈련생이 프로젝트로 직접 수행하는가."""
    applicable: bool                      # 설계 의도에 구체적인 업무가 없으면 false
    requested_tasks: list[str] = Field(default_factory=list)
    performed_in_project: list[str] = Field(default_factory=list)
    missing_tasks: list[str] = Field(default_factory=list)
    score: int | None = Field(default=None, ge=0, le=4)
    reason: str


class Judgement(BaseModel):
    subject_composition: SubjectComposition
    learning_goals: LearningGoals
    source_intent: IntentReflection
    followup_intent: IntentReflection
    subject_roles: SubjectRoles


# ── 자료 ─────────────────────────────────────────────────────

def load() -> tuple[dict, dict, str, str]:
    sc = json.loads((DATA / "scenarios.json").read_text(encoding="utf-8"))
    rel = json.loads((DATA / "relations.json").read_text(encoding="utf-8"))
    return sc, rel, (DATA / "judge_system.md").read_text(encoding="utf-8"), (DATA / "judge_request.md").read_text(encoding="utf-8")


def months_of(hours: float, days: int, daily: float) -> float:
    weeks = hours / (days * daily)
    return max(1.0, round(weeks / 4.345 * 2) / 2)


def build_input(base: dict, override: dict) -> dict:
    d = {**base, **override}
    d["months"] = months_of(d["total_hours"], d["days_per_week"], d["daily_hours"])
    return d


def input_key(d: dict) -> str:
    return hashlib.sha1(json.dumps(d, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]


def field_diff(src: dict, fu: dict) -> tuple[str, str]:
    keys = [k for k in FIELD_KO if k in src or k in fu]
    changed = [f"- {FIELD_KO[k]}: {src.get(k)!r} → {fu.get(k)!r}" for k in keys if src.get(k) != fu.get(k)]
    fixed = [f"- {FIELD_KO[k]}: {src.get(k)!r}" for k in keys if src.get(k) == fu.get(k)]
    return "\n".join(changed) or "(변경 없음 — 같은 입력)", "\n".join(fixed) or "(없음)"


# ── 커리큘럼 → judge용 글 (시간 정보는 넣지 않는다: 시간은 코드가 본다) ──

def subjects(cur: dict) -> list[dict]:
    return [s for c in cur.get("courses", []) for s in c.get("subjects", [])]


def render(cur: dict) -> str:
    out = []
    for i, s in enumerate(subjects(cur), 1):
        lines = [f"{i}. {s['name']} [{TRACK_KO.get(s.get('track'), s.get('track'))}]"]
        if s.get("topics"):
            lines.append("   핵심 내용: " + "; ".join(s["topics"]))
        lines += ["   학습 목표:"] + [f"   - {o}" for o in s.get("objectives", [])]
        if s.get("deliverable"):
            lines.append(f"   제출물: {s['deliverable']}")
        pp = s.get("project_plan") or {}
        if pp.get("deliverables"):
            lines.append("   공통 산출물: " + "; ".join(str(x) for x in pp["deliverables"]))
        out.append("\n".join(lines))
    return "\n".join(out) or "(교과목 없음)"


def relations_text(rel: dict, ids: list[str]) -> str:
    return "\n\n".join(f"[{i}] " + json.dumps(rel[i], ensure_ascii=False, indent=1) for i in ids)


def request_text(request: str, scenario: str, relations: str, changed: str, fixed: str, src_cur: dict, fu_cur: dict) -> str:
    return request.format(scenario=scenario, expected_relations=relations, changed_fields=changed, unchanged_fields=fixed,
                          source_curriculum=render(src_cur), followup_curriculum=render(fu_cur))


# ── 코드 검사 ────────────────────────────────────────────────

def hours_of(s: dict) -> float:
    h = s.get("hours") or {}
    return float(sum(h.get(k, 0) or 0 for k in ("theory", "practice", "project")))


def code_stats(cur: dict, roles: list[SubjectRole]) -> dict:
    subs = subjects(cur)
    total = sum(hours_of(s) for s in subs)
    by_name = {r.name: r.role for r in roles}
    role_h = {"기초": 0.0, "핵심": 0.0, "프로젝트": 0.0, "미분류": 0.0}
    for s in subs:
        role_h[by_name.get(s["name"], "미분류")] += hours_of(s)
    cap = sum(hours_of(s) for s in subs if s.get("track") == "capstone")
    share = {k: (v / total if total else 0.0) for k, v in role_h.items()}
    return {"total": total, "role_hours": role_h, "role_share": share, "capstone_ratio": cap / total if total else 0.0,
            "basic_ratio": share["기초"], "subjects": len(subs)}


def run_checks(names: list[str], src_in: dict | None, fu_in: dict | None, src: dict, fu: dict) -> list[dict]:
    out = []
    for n in names:
        if n == "total_hours_exact":
            if not (src_in and fu_in):
                continue
            ok = abs(src["total"] - src_in["total_hours"]) < 0.5 and abs(fu["total"] - fu_in["total_hours"]) < 0.5
            val = f"원본 {src['total']:g}/{src_in['total_hours']} · 변형 {fu['total']:g}/{fu_in['total_hours']}"
        elif n.startswith("project_ratio_min_"):
            th = float(n.rsplit("_", 1)[1])
            ok, val = fu["capstone_ratio"] >= th, f"변형 프로젝트 비율 {fu['capstone_ratio']:.0%} (기준 {th:.0%} 이상)"
        elif n.startswith("basic_ratio_max_"):
            th = float(n.rsplit("_", 1)[1])
            ok, val = fu["basic_ratio"] <= th, f"변형 기초 비율 {fu['basic_ratio']:.0%} (기준 {th:.0%} 이하)"
        elif n == "basic_ratio_up":
            ok, val = fu["basic_ratio"] >= src["basic_ratio"], f"기초 비율 {src['basic_ratio']:.0%} → {fu['basic_ratio']:.0%} (같거나 늘어야)"
        elif n == "basic_hours_up":
            a, b = src["role_hours"]["기초"], fu["role_hours"]["기초"]
            ok, val = b > a, f"기초 시간 {a:g} → {b:g} (늘어야)"
        elif n == "role_share_stable":
            diffs = {k: abs(fu["role_share"][k] - src["role_share"][k]) for k in ("기초", "핵심", "프로젝트")}
            ok = max(diffs.values()) <= STABLE_SHARE
            val = "역할별 비중 차이 " + ", ".join(f"{k} {v:.0%}p" for k, v in diffs.items()) + f" (각 {STABLE_SHARE:.0%}p 이하)"
        else:
            raise ValueError(f"모르는 코드 검사: {n}")
        out.append({"check": n, "pass": bool(ok), "value": val})
    return out


def score_run(jm: Judgement, checks_: list[str], src_in: dict | None, fu_in: dict | None, src_cur: dict, fu_cur: dict) -> dict:
    """judge 한 번의 결과 + 그 분류로 계산한 코드 검사 → 통과 여부."""
    cs, cf = code_stats(src_cur, jm.subject_roles.source), code_stats(fu_cur, jm.subject_roles.followup)
    checks = run_checks(checks_, src_in, fu_in, cs, cf)
    si, fi = intent_score(jm.source_intent), intent_score(jm.followup_intent)
    intent_ok = all(x is None or x >= PASS_SCORE for x in (si, fi)) \
        and not any(i.applicable and i.score is None for i in (jm.source_intent, jm.followup_intent))
    ok = jm.subject_composition.score >= PASS_SCORE and jm.learning_goals.score >= PASS_SCORE and intent_ok \
        and all(c["pass"] for c in checks)
    return {"comp": jm.subject_composition.score, "goals": jm.learning_goals.score, "src_intent": si, "fu_intent": fi,
            "pass": ok, "checks": checks,
            "comp_reason": jm.subject_composition.reason, "goals_reason": jm.learning_goals.reason,
            "src_intent_reason": jm.source_intent.reason, "fu_intent_reason": jm.followup_intent.reason,
            "src_stats": cs, "fu_stats": cf}


def intent_score(i: IntentReflection) -> int | None:
    """설계 의도 반영 점수. 의도에 구체적인 업무가 없으면(applicable=false) None = 통과 판정에서 뺀다."""
    return i.score if i.applicable else None


def _sd(xs: list[float]) -> float:
    return statistics.pstdev(xs) if len(xs) > 1 else 0.0


def stability(runs: list[dict]) -> dict:
    """같은 쌍을 judge에 여러 번 넣은 결과의 흔들림. 노트 권장: SD ≤ 0.5, 최대-최소 ≤ 1, 통과 판정 일치율 ≥ 90%."""
    comp, goals, passes = [r["comp"] for r in runs], [r["goals"] for r in runs], [r["pass"] for r in runs]
    n = len(runs)
    agree = max(sum(passes), n - sum(passes)) / n if n else 0.0
    out = {"judge_n": n,
           "comp_mean": statistics.mean(comp) if comp else None, "comp_sd": _sd(comp), "comp_range": max(comp) - min(comp) if comp else None,
           "goals_mean": statistics.mean(goals) if goals else None, "goals_sd": _sd(goals),
           "goals_range": max(goals) - min(goals) if goals else None,
           "pass_rate": sum(passes) / n if n else None, "pass_agreement": agree}
    ok_intent = True
    for k in ("src_intent", "fu_intent"):
        xs = [r[k] for r in runs if r.get(k) is not None]
        out[f"{k}_n"] = len(xs)
        out[f"{k}_mean"] = statistics.mean(xs) if xs else None
        out[f"{k}_sd"] = _sd(xs)
        out[f"{k}_range"] = max(xs) - min(xs) if xs else None
        ok_intent = ok_intent and (not xs or (out[f"{k}_sd"] <= 0.5 and out[f"{k}_range"] <= 1))
    out["meets_note_criteria"] = bool(n) and out["comp_sd"] <= 0.5 and out["goals_sd"] <= 0.5 and out["comp_range"] <= 1 \
        and out["goals_range"] <= 1 and agree >= 0.9 and ok_intent
    return out


# ── judge 호출 ───────────────────────────────────────────────

def judge(provider, system: str, user: str, tier: str = "complex", ctx=None, schema: type[BaseModel] = Judgement):
    """API 방식(UCA_AGENT_RUNTIME=api + 키)이면 Anthropic API를 직접(프로세스 없이), 아니면 공급자의 구조화 호출(Claude Code)."""
    from app.agents.agentic.runtime import api_runtime
    from app.llm import CallContext, ClaudeCLIProvider

    ctx = ctx or CallContext(project="generator-metamorphic", step="judge")
    if isinstance(provider, ClaudeCLIProvider) and api_runtime():
        return _judge_api(provider, system, user, tier, ctx, schema)
    return provider.ask(system, user, schema, tier, ctx)


def _judge_api(provider, system: str, user: str, tier: str, ctx, schema: type[BaseModel] = Judgement):
    import anthropic

    from app import config
    from app.llm.base import MODELS, LLMError, Usage
    from app.llm.pricing import cost_usd

    model = MODELS[tier]
    if provider.ledger:
        provider.ledger.ensure_budget(ctx.project, ctx.run_id)
    start = time.monotonic()
    client = anthropic.Anthropic(max_retries=config.API_MAX_RETRIES)       # 키는 ANTHROPIC_API_KEY 환경 변수에서
    try:
        # Opus 5.5는 temperature·강제 도구 호출을 받지 않는다 → 구조화 출력(output_format)으로 JSON을 받는다.
        # 심사 모델이 바뀌면 같은 judge의 반복 안정성을 잴 수 없으므로 거절 시 다른 모델로 넘기지(fallbacks) 않는다.
        r = client.messages.parse(model=model, max_tokens=16000, system=system,
                                  messages=[{"role": "user", "content": user}],
                                  output_format=schema, output_config={"effort": JUDGE_EFFORT})
    except anthropic.APIError as e:
        provider._record(ctx, Usage(model=model, duration_s=time.monotonic() - start), str(e)[:300])
        raise LLMError(f"judge 호출 실패: {e}") from e
    u = r.usage
    read, write = int(u.cache_read_input_tokens or 0), int(u.cache_creation_input_tokens or 0)
    usage = Usage(model=model, input_tokens=int(u.input_tokens or 0), output_tokens=int(u.output_tokens or 0),
                  cost_usd=cost_usd(model, int(u.input_tokens or 0), int(u.output_tokens or 0), read, write) or 0.0,
                  duration_s=time.monotonic() - start)
    if r.stop_reason in ("refusal", "max_tokens") or r.parsed_output is None:
        provider._record(ctx, usage, f"stop_reason={r.stop_reason}")
        raise LLMError(f"judge 응답이 끝나지 않았어요 (stop_reason={r.stop_reason})")
    provider._record(ctx, usage, None)
    return r.parsed_output


def summarize(rows: list[dict]) -> dict:
    """여러 원본·변형 쌍 → 모델별 메타몰픽 통과율. 쌍 통과 = judge 반복의 과반이 통과."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r.get("model") or "(비용 기록 없음)", []).append(r)
    out = {}
    for model, rs in by.items():
        st = [r["stability"] for r in rs]

        def mean(k: str, st: list[dict] = st) -> float | None:
            xs = [s[k] for s in st if s.get(k) is not None]
            return round(statistics.mean(xs), 4) if xs else None

        out[model] = {"pairs": len(rs),
                      "pass_rate": round(sum(1 for s in st if (s["pass_rate"] or 0) > 0.5) / len(rs), 4),
                      "run_pass_rate": mean("pass_rate"),
                      "comp_mean": mean("comp_mean"), "goals_mean": mean("goals_mean"),
                      "src_intent_mean": mean("src_intent_mean"), "fu_intent_mean": mean("fu_intent_mean")}
    return out
