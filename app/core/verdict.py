"""c7a 2축 설계 판정 + 지적(Finding) 정리 + [F] 자동 재시도/운영자 검증 분류 — LLM 없음.

판정 규칙 (이익준 judge + 결정 사항):
- 규정 축: 공고·프리셋 규정에 `위반`이 없고, 편성 검사(S-xx)와 숫자 정합성을 모두 통과
- 학습자 축: 평가 명단 평균 ≥ 기준(기본 3.1), 수료 '불가'인 페르소나 없음
- 경고(합격 유지): 개별 페르소나 평균 < 기준(Q13), 수료 '위험', 2점 이하 칸, 미검증·조건부 규정 주의
- 심사 예상 점수는 실제 심사와 상관이 검증되지 않아 '참고용'으로만 표시
"""

from __future__ import annotations

import statistics
from collections import Counter

from app.core.models import (
    CRITERIA,
    CheckReport,
    DesignVerdict,
    Evidence,
    Finding,
    Location,
    PersonaResult,
    ReviewResult,
    RuleResult,
    VerdictAxis,
)

DEFAULT_THRESHOLD = 3.1
_ORDER = {"high": 0, "mid": 1, "low": 2}
_COMPLETION = {"ok": 0, "risk": 1, "no": 2}


def aggregate_persona(pid: str, name: str, runs: list[dict]) -> PersonaResult:
    """같은 페르소나 여러 번 평가 → 점수 평균, 수료·이해도 중앙값, 막힘·지적 합집합 (이익준 aggregate)."""
    scores = {k: round(statistics.mean(r["scores"][k] for r in runs), 2) for k in CRITERIA}
    avg = round(statistics.mean(scores.values()), 3)
    per_run = [statistics.mean(r["scores"][k] for k in CRITERIA) for r in runs]

    def median(vals, order):
        ranked = sorted(vals, key=lambda v: order[v])
        return ranked[len(ranked) // 2]

    levels: dict[str, str] = {}
    for subj in runs[0]["levels"]:
        vals = [r["levels"][subj] for r in runs if subj in r["levels"]]
        levels[subj] = median(vals, _ORDER)
    issues, seen = [], set()
    for r in runs:
        for i in r.get("issues", []):
            if i["problem"] not in seen:
                seen.add(i["problem"])
                issues.append(i)
    return PersonaResult(
        persona_id=pid, name=name, runs=len(runs), scores=scores, avg=avg,
        score_reasons={k: runs[0]["reasons"].get(k, "") for k in CRITERIA},
        completion=median([r["completion"] for r in runs], _COMPLETION), levels=levels,
        blockers=list(dict.fromkeys(b for r in runs for b in r["blockers"])), issues=issues,
        portfolio_level=runs[0].get("portfolio_level", ""),
        spread=round(max(per_run) - min(per_run), 2) if len(per_run) > 1 else 0.0,
    )


def judge(checks: CheckReport, schedule: list[RuleResult], personas: list[PersonaResult],
          review: ReviewResult | None, threshold: float = DEFAULT_THRESHOLD) -> DesignVerdict:
    rule_fail = [f"{r.course} · {r.item}: {r.actual}" for c in checks.courses for r in c.results if r.status == "fail"]
    integrity = [f"{c.course} · {i}" for c in checks.courses for i in c.integrity_issues]
    sched_fail = [f"{r.item}: {r.actual}" for r in schedule if r.status == "fail"]
    rule_reasons = rule_fail + integrity + sched_fail
    rules_axis = VerdictAxis(name="규정", passed=not rule_reasons,
                             reasons=rule_reasons or [(f"규정 {sum(len(c.results) for c in checks.courses)}건 · "
                                                       f"편성 검사 {len(schedule)}건 위반 없음")])

    avg = round(statistics.mean(p.avg for p in personas), 3) if personas else 0.0
    impossible = [p.name for p in personas if p.completion == "no"]
    reasons = []
    if not personas:
        reasons.append("평가 명단이 비어 있어요")
    if personas and avg < threshold:
        reasons.append(f"평균 {avg:.2f}점 < 기준 {threshold}")
    if impossible:
        reasons.append("수료 불가: " + ", ".join(impossible))
    learners_axis = VerdictAxis(name="학습자", passed=not reasons,
                                reasons=reasons or [f"평균 {avg:.2f}점 ≥ 기준 {threshold}, 수료 불가 없음"])

    warnings = [f"{p.name} 평균 {p.avg:.2f}점 — 기준 {threshold} 미만 (합격 유지, 경고)" for p in personas
                if p.avg < threshold and learners_axis.passed]
    warnings += [f"수료 위험: {p.name}" for p in personas if p.completion == "risk"]
    low = [f"{p.name} {CRITERIA[k]} {v:g}점" for p in personas for k, v in p.scores.items() if v <= 2]
    if low:
        warnings.append("2점 이하 칸: " + ", ".join(low))
    warn_rules = [f"{r.course} · {r.item}" for c in checks.courses for r in c.results if r.status == "warn"]
    if warn_rules:
        warnings.append("주의 규정(조건부·미검증): " + ", ".join(warn_rules))
    unstable = [f"{p.name}(차이 {p.spread:g})" for p in personas if p.spread >= 0.5]
    if unstable:
        warnings.append("반복 평가 점수 차이가 큼: " + ", ".join(unstable))

    score = None
    if review and review.expected_total is not None:
        score = f"{review.expected_total:g} / {review.max_total:g}점 (참고용 — 실제 심사와 상관 미검증)"
    return DesignVerdict(passed=rules_axis.passed and learners_axis.passed, rules=rules_axis, learners=learners_axis,
                         warnings=warnings, threshold=threshold, avg=avg, review_score=score)


def _cite(issue: dict) -> list[Evidence]:
    """AI 지적의 편성표 인용 → Evidence(location은 '편성표 · 교과'). 대조 결과는 matched에."""
    c = issue.get("cite")
    if not c:
        return []
    where = issue.get("subject") or "전체"
    return [Evidence(location=f"편성표 · {where}", quote=c["quote"], matched=c["matched"])]


def findings(checks: CheckReport, schedule: list[RuleResult], personas: list[PersonaResult],
             review: ReviewResult | None, rules_by_id: dict) -> list[Finding]:
    """[F] 객관 4조건(코드 판정 · 확정 규정 · 재검사 가능 · 교과로 해결 가능) → objective, 나머지 ambiguous."""
    out: list[Finding] = []

    def add(**kw):
        out.append(Finding(id=f"f{len(out) + 1}", **kw))

    for c in checks.courses:
        for r in c.results:
            if r.status not in ("fail", "warn", "unverified"):
                continue
            rule = rules_by_id.get(r.rule_id)
            confirmed = bool(rule and rule.verified and (rule.origin != "preset" or rule.confirmed_by))
            objective = r.status == "fail" or (r.status == "warn" and confirmed)
            add(source="rule", nature="objective" if objective else "ambiguous",
                severity="critical" if r.status == "fail" else ("major" if r.status == "warn" else "minor"),
                target=Location(course=c.course), problem=f"{r.item}: 기준 {r.criterion}, 현재 {r.actual}",
                suggestion=r.on_violation or "편성표 시간 배분 조정",
                tags=[] if confirmed or r.status == "fail" else ["미검증 규정"])
        for i in c.integrity_issues:
            add(source="rule", nature="objective", severity="critical", target=Location(course=c.course),
                problem=f"숫자 불일치: {i}", suggestion="이론+실습+프로젝트와 집체+원격 시간을 맞추기")
    for r in schedule:
        if r.status == "fail":
            add(source="rule", nature="objective", severity="critical", target=Location(course=r.course),
                problem=f"{r.item}: {r.actual}", suggestion=f"기준 {r.criterion}에 맞게 편성 조정")

    # 페르소나 지적: 같은 문제를 여러 명이 냈는지 일관성 표시
    counter: Counter[str] = Counter()
    first: dict[str, dict] = {}
    for p in personas:
        for i in p.issues:
            key = i["problem"]
            counter[key] += 1
            first.setdefault(key, {**i, "who": []})["who"].append(p.name)
    for key, i in first.items():
        add(source="persona", nature="ambiguous", severity=i.get("severity", "major"),
            consistency=f"{len(personas)}명 중 {counter[key]}명", problem=f"{key} ({', '.join(i['who'])})",
            suggestion=i.get("suggestion", ""), target=Location(subject_id=i.get("subject")), evidence=_cite(i))
    if review:
        for i in review.issues:
            add(source="reviewer", nature="ambiguous", severity=i.get("severity", "major"), problem=i["problem"],
                suggestion=i.get("suggestion", ""), evidence=_cite(i))
    return out


def objective_feedback(fs: list[Finding]) -> list[str]:
    """자동 재시도에 넘길 지시(객관 문제만)."""
    return [f"{f.problem} → {f.suggestion}" for f in fs if f.nature == "objective" and f.severity == "critical"]


def detect_oscillation(history: list[list[str]]) -> list[str]:
    """[F] 진동 감지: 두 회차 전에 고쳤다고 사라진 위반이 다시 나타나면 표시."""
    if len(history) < 3:
        return []
    back = set(history[-3]) - set(history[-2])
    return sorted(back & set(history[-1]))
