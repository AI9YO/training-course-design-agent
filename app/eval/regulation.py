"""절대 평가: 운영 규정 준수 (오프라인 평가 전용 — 생성 에이전트에 절대 보여 주지 않는다).

과정 유형(요청의 course_type)에 따라 적용할 규정을 고르고, 수치 규정은 코드가, 서술 규정은 LLM judge가 판정한다.
규정: data/eval/regulation/rules.json (원본 source_운영지침_규정.csv). 프로젝트 시간 = capstone 교과 시간.
쓰는 곳: POST /api/eval/regulation (데모 서버, UCA_EVAL_API=1일 때만)
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DATA = Path(__file__).resolve().parents[2] / "data" / "eval" / "regulation"
WEEKS_PER_MONTH = 4.345


class RuleJudgement(BaseModel):
    rule_id: str
    verdict: Literal["충족", "미충족", "근거 부족"]
    evidence: list[str] = Field(default_factory=list)
    reason: str


class RegulationJudgement(BaseModel):
    items: list[RuleJudgement]


def load() -> tuple[dict, str, str]:
    rules = json.loads((DATA / "rules.json").read_text(encoding="utf-8"))
    return rules, (DATA / "judge_system.md").read_text(encoding="utf-8"), (DATA / "judge_request.md").read_text(encoding="utf-8")


def applicable(rules: dict, course_type: str) -> list[dict]:
    return [r for r in rules["rules"] if course_type in r["course_types"]]


def _subjects(cur: dict) -> list[dict]:
    return [s for c in cur.get("courses", []) for s in c.get("subjects", [])]


def _hours(s: dict) -> float:
    h = s.get("hours") or {}
    return float(sum(h.get(k, 0) or 0 for k in ("theory", "practice", "project")))


# ── 코드 검사 ────────────────────────────────────────────────

def facts(cur: dict, months: float | None = None) -> dict:
    """편성표에서 읽는 수치. 기간은 입력한 과정 조건의 개월 수(months)를 쓴다 (2026-12-26 결정).
    없을 때만 마지막 주차 ÷ 4.345로 계산한다 (편성표에 시작·종료일이 없어서)."""
    subs = _subjects(cur)
    total = sum(_hours(s) for s in subs)
    cap = sum(_hours(s) for s in subs if s.get("track") == "capstone")
    weeks = max((s.get("week_end") or 0 for s in subs), default=0)
    daily = next((c.get("daily_hours") for c in cur.get("courses", []) if c.get("daily_hours")), None)
    return {"total_hours": total, "capstone_hours": cap, "project_ratio": cap / total if total else 0.0,
            "weeks": weeks, "months": months if months else (round(weeks / WEEKS_PER_MONTH, 1) if weeks else None),
            "months_source": "과정 조건" if months else "편성표 주차", "daily_hours": daily}


def check(rule_id: str, f: dict) -> dict:
    """verdict: 충족 / 미충족 / 확인 필요 (서류·심의 등 편성표 밖 사실이 있어야 최종 판정)."""
    ratio, total = f["project_ratio"], f["total_hours"]
    if rule_id == "H-14":
        problems, need = [], []
        if f["daily_hours"] is None:
            need.append("1일 훈련시간 정보 없음")
        elif f["daily_hours"] > 12:
            problems.append(f"1일 {f['daily_hours']:g}시간 > 12")
        if f["months"] is None:
            need.append("기간(주차) 정보 없음")
        elif f["months"] > 12:
            problems.append(f"기간 {f['months']}개월 > 12")
        elif f["months"] < 3:
            need.append(f"기간 {f['months']}개월 < 3 (심의위원회 선정 시 인정)")
        if total < 350:
            need.append(f"총 {total:g}시간 < 350 (심의위원회 선정 시 인정)")
        verdict = "미충족" if problems else ("확인 필요" if need else "충족")
        value = (f"1일 {f['daily_hours']}시간 · 기간 {f['months']}개월({f.get('months_source', '편성표 주차')}, 편성 {f['weeks']}주)"
                 f" · 총 {total:g}시간")
        return {"verdict": verdict, "value": value, "detail": problems + need}
    if rule_id in ("H-20", "H-08"):
        th = 0.30 if rule_id == "H-20" else 0.20
        return {"verdict": "충족" if ratio >= th else "미충족",
                "value": f"프로젝트(capstone) {f['capstone_hours']:g} / 총 {total:g}시간 = {ratio:.1%} (기준 {th:.0%} 이상)", "detail": []}
    if rule_id == "H-23":
        problems = []
        if total > 350:
            problems.append(f"총 {total:g}시간 > 350")
        if ratio < 0.70:
            problems.append(f"프로젝트 비율 {ratio:.1%} < 70%")
        return {"verdict": "미충족" if problems else "확인 필요",
                "value": f"총 {total:g}시간 · 프로젝트(capstone) {f['capstone_hours']:g}시간 = {ratio:.1%}",
                "detail": problems or ["시간 조건 충족. 별도 심사·대상자 역량 요건(선발 기준)은 서류로 확인"]}
    raise ValueError(f"코드로 검사하지 않는 규정: {rule_id}")


# ── judge 입력 ───────────────────────────────────────────────

TRACK_KO = {"common": "공통", "track": "트랙", "capstone": "프로젝트"}


def render(cur: dict) -> str:
    """과정명·개요·교과 내용 (시간 정보는 넣지 않는다: 수치 규정은 코드가 본다)."""
    head = [f"과정명: {cur.get('courses', [{}])[0].get('name') or cur.get('title', '')}"]
    if cur.get("summary"):
        head.append(f"과정 개요: {cur['summary']}")
    if (cur.get("plan") or {}).get("intent_summary"):
        head.append(f"설계 목적: {cur['plan']['intent_summary']}")
    out = ["\n".join(head), ""]
    for i, s in enumerate(_subjects(cur), 1):
        lines = [f"{i}. {s['name']} [{TRACK_KO.get(s.get('track'), s.get('track'))}]"]
        if s.get("topics"):
            lines.append("   핵심 내용: " + "; ".join(s["topics"]))
        lines += ["   학습 목표:"] + [f"   - {o}" for o in s.get("objectives", [])]
        if s.get("assessment"):
            lines.append(f"   평가 방법: {s['assessment']}")
        if s.get("deliverable"):
            lines.append(f"   제출물: {s['deliverable']}")
        pp = s.get("project_plan") or {}
        if pp.get("milestones"):
            lines.append("   마일스톤: " + "; ".join(f"{m.get('weeks', '')} {m.get('goal', '')} → {m.get('output', '')}".strip()
                                                    for m in pp["milestones"] if isinstance(m, dict)))
        if pp.get("deliverables"):
            lines.append("   공통 산출물: " + "; ".join(str(x) for x in pp["deliverables"]))
        out.append("\n".join(lines))
    return "\n".join(out)


def rules_text(rules: list[dict]) -> str:
    keys = ("id", "요약", "규정 내용", "질문", "판정 범위", "충족의 뜻")
    return "\n\n".join(json.dumps({k: r[k] for k in keys if k in r}, ensure_ascii=False, indent=1) for r in rules)


def match(rules: list[dict], jm: RegulationJudgement) -> list[dict]:
    got = {" ".join(i.rule_id.split()): i for i in jm.items}
    out = []
    for r in rules:
        i = got.get(" ".join(r["id"].split()))
        out.append({"rule_id": r["id"], "요약": r["요약"], "verdict": i.verdict if i else None,
                    "evidence": i.evidence if i else [], "reason": i.reason if i else "judge가 판정하지 않음"})
    return out


def agreement(runs: list[list[dict]]) -> dict:
    if len(runs) < 2:
        return {"reps": len(runs), "same_verdict_rate": None, "unstable": []}
    unstable = [{"rule_id": base["rule_id"], "verdicts": [run[k]["verdict"] for run in runs]}
                for k, base in enumerate(runs[0]) if len({run[k]["verdict"] for run in runs}) > 1]
    n = len(runs[0])
    return {"reps": len(runs), "same_verdict_rate": (n - len(unstable)) / n if n else None, "unstable": unstable}


# ── 수치화 (2026-12-26 사용자 결정) ───────────────────────────
# 판정을 세 갈래로 본다: 충족 / 보류(확인 필요·근거 부족·판정 누락) / 위반(미충족). 필수 규정만 센다.
# 대표 지표 = 위반 없음 비율: 필수 규정에 '미충족'이 하나도 없는 생성 건수 ÷ 평가 대상 생성 건수 × 100
# 보조 지표 = 완전 통과율: 필수 규정이 모두 '충족'인 생성 건수 ÷ 평가 대상 생성 건수 × 100
# 진단 = 규정별 충족·보류·위반 건수

def bucket(verdict: str | None) -> str:
    return "충족" if verdict == "충족" else ("위반" if verdict == "미충족" else "보류")


def majority(runs: list[list[dict]]) -> list[dict]:
    """judge를 여러 번 돌렸으면 규정마다 가장 많이 나온 판정을 쓴다. 동률이면 충족이 아닌 쪽(보수적)."""
    if len(runs) <= 1:
        return runs[0] if runs else []
    out = []
    for k, base in enumerate(runs[0]):
        c = Counter(run[k]["verdict"] for run in runs)
        top = max(c.values())
        winners = [v for v, n in c.items() if n == top]
        verdict = winners[0] if len(winners) == 1 else next(v for v in winners if v != "충족")
        out.append({**base, "verdict": verdict, "verdicts": [run[k]["verdict"] for run in runs]})
    return out


def required_pass(rules: list[dict], code_checks: list[dict], judge_rows: list[dict]) -> dict:
    """생성 1건: 필수 규정마다 충족/보류/위반, 위반 없음 여부(no_violation), 완전 통과 여부(pass)."""
    required = [r["id"] for r in rules if r.get("필수 여부") == "필수"]
    verdicts = {c["rule_id"]: c["verdict"] for c in code_checks} | {j["rule_id"]: j["verdict"] for j in judge_rows}
    per = {rid: {"verdict": verdicts.get(rid), "bucket": bucket(verdicts.get(rid))} for rid in required}
    return {"required": len(required), "rules": per,
            "no_violation": all(x["bucket"] != "위반" for x in per.values()),
            "pass": all(x["bucket"] == "충족" for x in per.values()),
            "violations": [rid for rid, x in per.items() if x["bucket"] == "위반"],
            "held": [rid for rid, x in per.items() if x["bucket"] == "보류"]}


def metrics(items: list[dict]) -> dict:
    n = len(items)

    def pct(k: int) -> float | None:
        return round(k / n * 100, 1) if n else None

    no_v = sum(1 for it in items if it["required_pass"]["no_violation"])
    full = sum(1 for it in items if it["required_pass"]["pass"])
    per_rule: dict[str, dict] = {}
    for it in items:
        for rid, x in it["required_pass"]["rules"].items():
            per_rule.setdefault(rid, {"충족": 0, "보류": 0, "위반": 0})[x["bucket"]] += 1
    return {"evaluated": n,
            "no_violation_rate": pct(no_v), "no_violation": no_v,
            "full_pass_rate": pct(full), "full_pass": full,
            "per_rule": per_rule,
            "formula": {"no_violation_rate (대표)": "필수 규정에 미충족이 하나도 없는 생성 건수 ÷ 평가 대상 생성 건수 × 100",
                        "full_pass_rate (보조)": "필수 규정이 모두 충족인 생성 건수 ÷ 평가 대상 생성 건수 × 100",
                        "보류": "확인 필요(코드)·근거 부족(judge)·판정 누락 — 위반으로 세지 않는다"}}
