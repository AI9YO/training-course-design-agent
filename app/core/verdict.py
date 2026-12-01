"""c7a 2축 설계 판정 + 지적(Finding) 정리 + [F] 자동 재시도/운영자 검증 분류 — LLM 없음.

판정 규칙 (팀원 A judge + 결정 사항):
- 규정 축: 공고·프리셋 규정에 `위반`이 없고, 편성 검사(S-xx)와 숫자 정합성을 모두 통과
- 학습자 축: 평가 명단 (가중) 평균 ≥ 기준(기본 3.0), 커버 대상 중 수료 '불가'인 페르소나 없음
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
    PersonaSpec,
    ReviewResult,
    RuleResult,
    VerdictAxis,
)

DEFAULT_THRESHOLD = 3.0
_ORDER = {"high": 0, "mid": 1, "low": 2}
_COMPLETION = {"ok": 0, "risk": 1, "no": 2}


def aggregate_persona(pid: str, name: str, runs: list[dict]) -> PersonaResult:
    """같은 페르소나 여러 번 평가 → 점수 평균, 수료·이해도 중앙값, 막힘·지적 합집합 (팀원 A aggregate)."""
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


_UNDERSTANDING = {"상": 5, "중": 3, "하": 1}
_LEVEL = {"상": "high", "중": "mid", "하": "low"}
_COMP_KO = {"가능": "ok", "위험": "risk", "불가": "no"}
_GAP_SEVERITY = {"높음": "critical", "중간": "major", "낮음": "minor"}
JOURNAL_NO, JOURNAL_RISK = 0.7, 0.5      # 일지 '하' 비율이 이 이상이면 수료 불가 / 위험 (2026-11-20 운영자 결정: 30%·60% 초과 → 50%·70% 이상)


def journal_completion(journal: list[dict]) -> str:
    n = max(len(journal), 1)
    low = sum(e["understanding"] == "하" for e in journal) / n
    return "no" if low >= JOURNAL_NO else "risk" if low >= JOURNAL_RISK else "ok"


def aggregate_learner(pid: str, name: str, runs: list[dict]) -> PersonaResult | None:
    """학생 에이전트 실행 결과 → PersonaResult (Content_Agent judge.aggregate + 일지 재계산).

    학생 점수 = (AI 5개 항목 평균 + 일지 이해도 점수[상 5·중 3·하 1]) ÷ 2.
    수료 = AI 답과 일지 기준 중 나쁜 쪽. 충실도에서 빠졌거나 끝내지 못한 실행은 쓰지 않는다(전부 빠지면 None).
    """
    valid = [r for r in runs if r.get("finished") and not r.get("fidelity", {}).get("excluded")]
    if not valid:
        return None
    scores = {k: round(statistics.mean(r["scores"][k] for r in valid), 2) for k in CRITERIA}
    per_run, comps = [], []
    for r in valid:
        ai = statistics.mean(r["scores"][k] for k in CRITERIA)
        jr = statistics.mean(_UNDERSTANDING[e["understanding"]] for e in r["journal"]) if r["journal"] else ai
        per_run.append((ai + jr) / 2)
        comps.append(max(_COMP_KO[r["completion"]], journal_completion(r["journal"]), key=lambda c: _COMPLETION[c]))
    top = Counter(comps).most_common()
    completion = max((c for c, k in top if k == top[0][1]), key=lambda c: _COMPLETION[c])   # 동률이면 나쁜 쪽
    levels: dict[str, str] = {}
    for title in dict.fromkeys(e["title"] for r in valid for e in r["journal"]):
        vals = sorted((_LEVEL[e["understanding"]] for r in valid for e in r["journal"] if e["title"] == title),
                      key=lambda v: _ORDER[v])
        levels[title] = vals[len(vals) // 2]
    issues, seen = [], set()
    for r in valid:
        for g in r["gaps"]:
            key = (g["title"], g["issue"])
            if key not in seen:
                seen.add(key)
                issues.append({"severity": _GAP_SEVERITY.get(g["severity"], "major"),
                               "problem": f"[{g['title']}] {g['issue']}" + (f" ({g['reason']})" if g.get("reason") else ""),
                               "suggestion": g["suggestion"], "subject": g["title"],
                               # 위치는 학생이 고른 교과 id를 코드가 교과명으로 바꾼 것이라 편성표에 그대로 있다
                               "cite": {"quote": g["title"], "matched": True}})
    return PersonaResult(
        persona_id=pid, name=name, runs=len(valid), scores=scores, avg=round(statistics.mean(per_run), 3),
        score_reasons={k: valid[-1].get("summary", "") for k in CRITERIA}, completion=completion, levels=levels,
        blockers=list(dict.fromkeys(f"{e['title']}: {e['blocked_reason']}" for r in valid for e in r["journal"]
                                    if e.get("blocked_reason"))),
        issues=issues, portfolio_level=valid[-1].get("summary", ""),
        spread=round(max(per_run) - min(per_run), 2) if len(per_run) > 1 else 0.0,
    )


def learner_weights(groups: dict[str, str], non_major_ratio: float | None) -> dict[str, float]:
    """비전공자 비율 가중치 (Content_Agent judge._weights). groups: persona_id → major | non_major."""
    r = 50.0 if non_major_ratio is None else float(non_major_ratio)
    major = [p for p, g in groups.items() if g == "major"]
    non = [p for p, g in groups.items() if g != "major"]
    w = {p: ((100 - r) / len(major) if non else 100 / len(major)) for p in major}
    w |= {p: (r / len(non) if major else 100 / len(non)) for p in non}
    total = sum(w.values()) or 1
    return {k: v / total for k, v in w.items()}


def hard_subjects(personas: list[PersonaResult], min_people: int = 3) -> dict[str, list[str]]:
    """학생 min_people명 이상이 이해도 '하'인 교과 → 그 학생들."""
    out: dict[str, list[str]] = {}
    for p in personas:
        for title, lv in p.levels.items():
            if lv == "low":
                out.setdefault(title, []).append(p.name)
    return {t: names for t, names in out.items() if len(names) >= min_people}


def learner_avg(personas: list[PersonaResult], weights: dict[str, float] | None = None) -> float:
    """학습자 축 점수: weights가 있으면 비전공자 비율 가중 평균, 없으면 단순 평균. 판정과 반려가 같은 값을 쓴다."""
    if not personas:
        return 0.0
    if weights:
        total_w = sum(weights.get(p.persona_id, 0) for p in personas) or 1
        return round(sum(p.avg * weights.get(p.persona_id, 0) for p in personas) / total_w, 3)
    return round(statistics.mean(p.avg for p in personas), 3)


def judge(checks: CheckReport, schedule: list[RuleResult], personas: list[PersonaResult],
          review: ReviewResult | None, threshold: float = DEFAULT_THRESHOLD, *,
          weights: dict[str, float] | None = None, insufficient: list[str] = (),
          extra_rule_fails: list[str] = (), soft_completion: list[str] = (),
          roster: list[PersonaSpec] | None = None) -> DesignVerdict:
    """학습자 축: 수료 '불가'인 학생이 없고 (가중) 평균이 기준(기본 3.0) 이상이면 합격.

    weights가 있으면 학습자 평균을 비전공자 비율 가중 평균으로 낸다(에이전트 파이프라인).
    soft_completion: 현업 우선 모드에서 '수료 불가'를 불합격 대신 경고로 보는 학생 이름.
    roster: 범위(scope)·준비도(level)를 가진 명단 (docs/설계_커버리지_판정.md). 선발 제외는 평가하지 않고,
    불가피 포함 학생의 '수료 불가'는 불합격 대신 경고(학습 관리 계획으로 돕는다). 없으면 전원을 커버 대상으로 본다.
    insufficient: 충실도 검사에서 모든 실행이 빠진 학생. extra_rule_fails: check_sequence·check_coverage FAIL."""
    rule_fail = [f"{r.course} · {r.item}: {r.actual}" for c in checks.courses for r in c.results if r.status == "fail"]
    integrity = [f"{c.course} · {i}" for c in checks.courses for i in c.integrity_issues]
    sched_fail = [f"{r.item}: {r.actual}" for r in schedule if r.status == "fail"]
    rule_reasons = list(dict.fromkeys(rule_fail + integrity + sched_fail + list(extra_rule_fails)))
    rules_axis = VerdictAxis(name="규정", passed=not rule_reasons,
                             reasons=rule_reasons or [(f"규정 {sum(len(c.results) for c in checks.courses)}건 · "
                                                       f"편성 검사 {len(schedule)}건 위반 없음")])

    label = "가중 평균" if weights and personas else "평균"
    avg = learner_avg(personas, weights)
    spec = {p.id: p for p in roster or []}
    scope = {p.persona_id: (spec[p.persona_id].scope if p.persona_id in spec else "cover") for p in personas}
    covered = [p for p in personas if scope[p.persona_id] == "cover"]
    support = [p for p in personas if scope[p.persona_id] == "support"]
    excluded = [p.name for p in roster or [] if p.status == "active" and p.scope == "exclude"]
    # soft_completion: 현업 우선 모드에서 '수료 불가'를 불합격 대신 경고로 보는 비전공자 학생 이름
    uncovered = [p.name for p in covered if p.completion == "no" and p.name not in soft_completion]
    soft = [p.name for p in covered if p.completion == "no" and p.name in soft_completion]
    weakest = min((spec[p.persona_id] for p in covered if p.persona_id in spec), key=lambda x: x.level, default=None)
    reasons = []
    if not covered:
        reasons.append("판정 근거 부족 (모든 학생 결과가 충실도 검사에서 빠짐)" if insufficient
                       else "평가 명단이 비어 있어요" if not personas else "커버 대상(수료시킬 학생) 결과가 없어요")
    if uncovered:
        reasons.append("커버 대상 수료 불가: " + ", ".join(uncovered))
    if personas and avg < threshold:
        reasons.append(f"{label} {avg:.2f}점 < 기준 {threshold}")
    ok_msg = (f"{label} {avg:.2f}점 ≥ 기준 {threshold}, 수료 불가 없음 · 커버 대상 {len(covered)}명"
              + (f" (가장 약한 대상: {weakest.name})" if weakest else ""))
    learners_axis = VerdictAxis(name="학습자", passed=not reasons, reasons=reasons or [ok_msg])
    coverage = {"covered": [p.name for p in covered if p.completion != "no"], "uncovered": uncovered,
                "support": [{"name": p.name, "completion": p.completion} for p in support],
                "excluded": excluded, "weakest": weakest.name if weakest else None}

    warnings = [f"{p.name} 평균 {p.avg:.2f}점 — 기준 {threshold} 미만 (합격 유지, 경고)" for p in personas
                if p.avg < threshold and learners_axis.passed]
    warnings += [f"수료 위험: {p.name}" for p in covered if p.completion == "risk"]
    warnings += [f"수료 불가: {n} (비전공자 비율이 낮아 현업 우선 — 합격 유지, 경고)" for n in soft]
    warnings += [f"불가피 포함 {p.name}: 수료 불가 — 학습 관리 계획을 강화하거나 선발에서 거르세요" for p in support
                 if p.completion == "no"]
    if excluded:
        warnings.append("선발에서 제외(평가 안 함): " + ", ".join(excluded))
    low = [f"{p.name} {CRITERIA[k]} {v:g}점" for p in personas for k, v in p.scores.items() if v <= 2]
    if low:
        warnings.append("2점 이하 칸: " + ", ".join(low))
    warn_rules = [f"{r.course} · {r.item}" for c in checks.courses for r in c.results if r.status == "warn"]
    if warn_rules:
        warnings.append("주의 규정(조건부·미검증): " + ", ".join(warn_rules))
    if insufficient and personas:
        warnings.append("설정과 다른 답이 많아 판정에서 뺀 학생: " + ", ".join(insufficient))
    for title, names in hard_subjects(personas).items():
        warnings.append(f"{title}: 학생 {len(names)}명이 이해도 '하' ({', '.join(names)})")
    unstable = [f"{p.name}(차이 {p.spread:g})" for p in personas if p.spread >= 0.5]
    if unstable:
        warnings.append("반복 평가 점수 차이가 큼: " + ", ".join(unstable))

    score = None
    if review and review.expected_total is not None:
        score = f"{review.expected_total:g} / {review.max_total:g}점 (참고용 — 실제 심사와 상관 미검증)"
    return DesignVerdict(passed=rules_axis.passed and learners_axis.passed, rules=rules_axis, learners=learners_axis,
                         warnings=warnings, threshold=threshold, avg=avg, review_score=score, coverage=coverage)


def _cite(issue: dict) -> list[Evidence]:
    """AI 지적의 편성표 인용 → Evidence(location은 '편성표 · 교과'). 대조 결과는 matched에."""
    c = issue.get("cite")
    if not c:
        return []
    where = issue.get("subject") or "전체"
    return [Evidence(location=f"편성표 · {where}", quote=c["quote"], matched=c["matched"])]


def findings(checks: CheckReport, schedule: list[RuleResult], personas: list[PersonaResult],
             review: ReviewResult | None, rules_by_id: dict, practitioner: dict | None = None) -> list[Finding]:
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
    if practitioner:
        for i in practitioner.get("issues", []):
            add(source="practitioner", nature="ambiguous", severity=i.get("severity", "major"), problem=i["problem"],
                suggestion=i.get("suggestion", ""), evidence=_cite(i), target=Location(subject_id=i.get("subject") or None))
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
