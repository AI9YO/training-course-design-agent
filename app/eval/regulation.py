"""절대 평가: 운영 규정 준수 (오프라인 평가 전용 — 생성 에이전트에 절대 보여 주지 않는다).

규정 48개(data/eval/regulation/rules.json, 원본 source_운영지침_규정.csv)를 과정 유형·조건으로 고르고,
group에 따라 판정한다 (2026-12-27 분류):
  metric   — 수치(위반 없음 비율·완전 통과율)에 들어간다. 코드 / judge / 코드+judge
  info     — 운영 의무·지원요건. 결과표에만 보여 준다
  docs     — 서류로만 확인할 수 있다. 항상 '확인 필요'(보류), 수치에서 뺀다
  excluded — 참고·분류. '평가 대상 아님'
판정: 충족 / 미충족 / 확인 필요(코드·서류) / 근거 부족(judge) / 평가 대상 아님.
프로젝트 시간 = capstone 교과 시간. 기간 = 입력한 과정 조건의 개월 수.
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
LONG_DAY_TYPES = ("KDT", "KDT 단기 심화", "기업 맞춤형 국기")      # C-02: 1일 12시간까지
EXPERT_INSTRUCTORS = ("현직자", "기업인증")                        # H-19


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


def applicable(rules: dict, course_type: str, training_mode: str = "집체", academy_type: str = "일반",
               high_performance: bool = False) -> list[dict]:
    """과정 유형과 조건(훈련 방식·아카데미 유형·맞춤형 고성과 신청)이 맞는 규정."""
    ctx = {"training_mode": training_mode, "academy_type": academy_type, "high_performance": high_performance}
    return [r for r in rules["rules"] if course_type in r["course_types"]
            and all(ctx.get(k) == v for k, v in (r.get("조건") or {}).items())]


def metric_rules(rules: list[dict]) -> list[dict]:
    return [r for r in rules if r["group"] == "metric"]


def judge_rules(rules: list[dict]) -> list[dict]:
    """judge에 보낼 규정: judge, code+judge (C-12처럼 '같은 판정'이 있으면 빼고 그 규정 판정을 쓴다)."""
    return [r for r in rules if r["method"] in ("judge", "code+judge") and not r.get("같은 판정")]


def _subjects(cur: dict) -> list[dict]:
    return [s for c in cur.get("courses", []) for s in c.get("subjects", [])]


def _hours(s: dict) -> float:
    h = s.get("hours") or {}
    return float(sum(h.get(k, 0) or 0 for k in ("theory", "practice", "project")))


# ── 코드 검사 ────────────────────────────────────────────────

def facts(cur: dict, conditions: dict | None = None) -> dict:
    """편성표(+입력한 과정 조건)에서 읽는 수치와 칸. 기간은 입력한 개월 수, 없으면 마지막 주차 ÷ 4.345."""
    c = conditions or {}
    subs = _subjects(cur)
    total = sum(_hours(s) for s in subs)
    caps = [s for s in subs if s.get("track") == "capstone"]
    cap = sum(_hours(s) for s in caps)
    weeks = max((s.get("week_end") or 0 for s in subs), default=0)
    course = next(iter(cur.get("courses", [])), {}) or {}
    months = c.get("months")
    expert = sum(_hours(s) for s in subs if (s.get("instructor_type") or "") in EXPERT_INSTRUCTORS)
    return {"total_hours": total, "capstone_hours": cap, "project_ratio": cap / total if total else 0.0,
            "weeks": weeks, "months": months if months else (round(weeks / WEEKS_PER_MONTH, 1) if weeks else None),
            "months_source": "과정 조건" if months else "편성표 주차",
            "daily_hours": course.get("daily_hours") or c.get("daily_hours"),
            "days_per_week": course.get("days_per_week") or c.get("days_per_week"),
            "capstones": len(caps),
            "capstones_with_deliverables": sum(1 for s in caps if ((s.get("project_plan") or {}).get("deliverables"))),
            "capstone_topics": sum(len(s.get("topics") or []) for s in caps),
            "subjects_missing_goal_or_assessment": [s["name"] for s in subs if s.get("track") != "capstone"
                                                    and not (s.get("objectives") and (s.get("assessment") or "").strip())],
            "proficiency_methods": len(cur.get("proficiency_methods") or []),
            "instructor_type_filled": sum(1 for s in subs if s.get("instructor_type")),
            "expert_instructor_ratio": expert / total if total else 0.0,
            "selection": bool((c.get("selection") or "").strip()),
            "support_plan": bool((c.get("support_plan") or "").strip())}


def _r(verdict: str, value: str, detail: list[str] | None = None) -> dict:
    return {"verdict": verdict, "value": value, "detail": detail or []}


def _hours_rule(f: dict) -> dict:
    total, problems, need = f["total_hours"], [], []
    if f["daily_hours"] is None:
        need.append("1일 훈련시간 정보 없음")
    elif f["daily_hours"] > 12:
        problems.append(f"1일 {f['daily_hours']:g}시간 > 12")
    if f["months"] is None:
        need.append("기간 정보 없음")
    elif f["months"] > 12:
        problems.append(f"기간 {f['months']}개월 > 12")
    elif f["months"] < 3:
        need.append(f"기간 {f['months']}개월 < 3 (심의위원회 선정 시 인정)")
    if total < 350:
        need.append(f"총 {total:g}시간 < 350 (심의위원회 선정 시 인정)")
    return _r("미충족" if problems else ("확인 필요" if need else "충족"),
              f"1일 {f['daily_hours']}시간 · 기간 {f['months']}개월({f['months_source']}, 편성 {f['weeks']}주) · 총 {total:g}시간",
              problems + need)


def _ratio_rule(f: dict, th: float) -> dict:
    ratio = f["project_ratio"]
    return _r("충족" if ratio >= th else "미충족",
              f"프로젝트(capstone) {f['capstone_hours']:g} / 총 {f['total_hours']:g}시간 = {ratio:.1%} (기준 {th:.0%} 이상)")


def check(rule_id: str, f: dict, course_type: str = "KDT", training_mode: str = "집체") -> dict:
    """코드 판정: 충족 / 미충족 / 확인 필요. code+judge 규정은 코드 부분만 (미충족이면 judge와 상관없이 미충족)."""
    total, daily, days = f["total_hours"], f["daily_hours"], f["days_per_week"]
    remote = training_mode == "원격"
    if rule_id in ("H-02", "H-14"):
        return _hours_rule(f)
    if rule_id in ("H-20", "H-08"):
        return _ratio_rule(f, 0.30 if rule_id == "H-20" else 0.20)
    if rule_id == "H-23":
        problems = ([f"총 {total:g}시간 > 350"] if total > 350 else []) + \
                   ([f"프로젝트 비율 {f['project_ratio']:.1%} < 70%"] if f["project_ratio"] < 0.70 else [])
        return _r("미충족" if problems else "확인 필요",
                  f"총 {total:g}시간 · 프로젝트(capstone) {f['capstone_hours']:g}시간 = {f['project_ratio']:.1%}",
                  problems or ["시간 조건 충족. 별도 심사·대상자 역량 요건(선발 기준)은 서류로 확인"])
    if rule_id == "C-02":
        limit = 12 if course_type in LONG_DAY_TYPES else 8
        if daily is None:
            return _r("확인 필요", "1일 훈련시간 정보 없음")
        return _r("충족" if daily <= limit else "미충족", f"1일 {daily:g}시간 (기준 {limit}시간 이하)")
    if rule_id == "H-19":
        if not f["instructor_type_filled"]:
            return _r("확인 필요", "교과목 강사 유형이 비어 있어요")
        return _r("충족" if f["expert_instructor_ratio"] >= 0.80 else "미충족",
                  f"현직자·기업인증 강사 시간 비율 {f['expert_instructor_ratio']:.1%} (기준 80% 이상)")
    if rule_id in ("H-11", "C-12"):
        miss = f["subjects_missing_goal_or_assessment"]
        problems = ([f"학습 목표·평가 방법이 빠진 교과: {', '.join(miss)}"] if miss else []) + \
                   (["보충 방법이 없음"] if not f["proficiency_methods"] else [])
        return _r("미충족" if problems else "충족", f"보충 방법 {f['proficiency_methods']}개", problems)
    if rule_id in ("H-04", "C-03", "C-14"):
        if rule_id == "C-14" and not f["support_plan"]:
            return _r("미충족", "취업 지원 계획이 비어 있어요")
        return _r("충족", "코드로 볼 부분 없음 — judge가 판정")
    if rule_id == "H-12":
        ok = f["capstones"] and f["capstones_with_deliverables"] == f["capstones"]
        return _r("충족" if ok else "미충족", f"공통 산출물이 있는 프로젝트 교과 {f['capstones_with_deliverables']}/{f['capstones']}")
    if rule_id == "H-25":
        problems = (["프로젝트 내용 없음"] if not f["capstone_topics"] else []) + (["선발 기준 없음"] if not f["selection"] else [])
        return _r("미충족" if problems else "확인 필요", "프로젝트 내용·선발 기준", problems or ["참여기업은 서류로 확인"])
    if rule_id == "C-06":
        return _r("확인 필요" if f["weeks"] else "미충족", f"시간표 {f['weeks']}주",
                  ["주말 운영·급식·기숙사 계획은 서류로 확인"] if f["weeks"] else ["교과 주차(시간표)가 없음"])
    if rule_id == "C-16":
        ok = daily is not None and daily <= 8 and days is not None and days <= 2
        return _r("확인 필요" if ok else "미충족", f"1일 {daily}시간 · 주 {days}일",
                  ["주말에만 운영하는지는 정보 없음"] if ok else [])
    if rule_id == "C-17":
        return _r("충족" if total >= 140 and not remote else "미충족", f"총 {total:g}시간 · 원격 {'예' if remote else '아니오'}")
    if rule_id == "C-18":
        ok = total >= 350 and daily is not None and daily >= 5 and not remote
        return _r("충족" if ok else "미충족", f"총 {total:g}시간 · 1일 {daily}시간 · 원격 {'예' if remote else '아니오'}",
                  ["훈련 지역(지급액)은 서류로 확인"] if ok else [])
    if rule_id == "C-19":
        ok = daily is not None and daily >= 5
        return _r("충족" if ok else "미충족", f"1일 {daily}시간", ["급식 제공 계획은 서류로 확인"] if ok else [])
    if rule_id == "C-20":
        ok = daily is not None and daily >= 5 and days is not None and days >= 4
        return _r("충족" if ok else "미충족", f"1일 {daily}시간 · 주 {days}일", ["1일 2식 제공은 서류로 확인"] if ok else [])
    raise ValueError(f"코드로 검사하지 않는 규정: {rule_id}")


# ── judge 입력 ───────────────────────────────────────────────

TRACK_KO = {"common": "공통", "track": "트랙", "capstone": "프로젝트"}


def render(cur: dict, conditions: dict | None = None, training_mode: str = "집체") -> str:
    """과정명·개요·대상·선발·교과 내용·보충 방법·취업 지원 계획 (시간 정보는 넣지 않는다: 수치 규정은 코드가 본다)."""
    c = conditions or {}
    head = [f"과정명: {(cur.get('courses') or [{}])[0].get('name') or cur.get('title', '')}", f"훈련 방식: {training_mode}"]
    for label, val in (("훈련 대상", c.get("target")), ("과정 개요", cur.get("summary")),
                       ("설계 목적", (cur.get("plan") or {}).get("intent_summary")), ("선발 기준", c.get("selection"))):
        if val:
            head.append(f"{label}: {val}")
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
    pm = cur.get("proficiency_methods") or []
    if pm:
        out += ["", "보충 방법:"] + [f"- {m.get('method', '')}: {m.get('description', '')}"
                                    + (f" ({m['timing']})" if m.get("timing") else "") for m in pm]
    if c.get("support_plan"):
        out += ["", f"취업 지원 계획: {c['support_plan']}"]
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


# ── 규정별 최종 판정 ─────────────────────────────────────────

def evaluate(rules: list[dict], f: dict, judge_rows: list[dict], course_type: str, training_mode: str) -> list[dict]:
    """적용 규정 하나하나의 최종 판정. code+judge: 코드가 미충족이면 미충족, 아니면 judge 판정."""
    jby = {j["rule_id"]: j for j in judge_rows}
    out = []
    for r in rules:
        row = {"rule_id": r["id"], "요약": r["요약"], "종류": r["종류"], "group": r["group"], "method": r["method"]}
        if r["group"] == "excluded":
            out.append(row | {"verdict": "평가 대상 아님", "detail": [r.get("이유", "")]})
            continue
        if r["group"] == "docs":
            out.append(row | {"verdict": "확인 필요", "detail": [f"서류 필요: {r.get('필요 자료', '')}"]})
            continue
        code = check(r["id"], f, course_type, training_mode) if r["method"] in ("code", "code+judge") else None
        j = jby.get(r.get("같은 판정") or r["id"]) if r["method"] in ("judge", "code+judge") else None
        if r["method"] == "code":
            out.append(row | code)
        elif r["method"] == "judge":
            out.append(row | {"verdict": j["verdict"] if j else None, "evidence": j["evidence"] if j else [],
                              "reason": j["reason"] if j else "judge가 판정하지 않음"})
        else:
            verdict = "미충족" if code["verdict"] == "미충족" else (j["verdict"] if j else None)
            out.append(row | {"verdict": verdict, "code": code, "evidence": j["evidence"] if j else [],
                              "reason": j["reason"] if j else "judge가 판정하지 않음",
                              **({"같은 판정": r["같은 판정"]} if r.get("같은 판정") else {})})
    return out


# ── 수치화 (2026-12-26 사용자 결정) ───────────────────────────
# 판정을 세 갈래로 본다: 충족 / 보류(확인 필요·근거 부족·판정 누락) / 위반(미충족). group=metric 규정만 센다.
# 대표 지표 = 위반 없음 비율: 수치 대상 규정에 '미충족'이 하나도 없는 생성 건수 ÷ 평가 대상 생성 건수 × 100
# 보조 지표 = 완전 통과율: 수치 대상 규정이 모두 '충족'인 생성 건수 ÷ 평가 대상 생성 건수 × 100
# 서류로만 확인하는 규정(docs)은 항상 보류라 수치에서 뺀다 (넣으면 완전 통과율이 항상 0%).

def bucket(verdict: str | None) -> str:
    return "충족" if verdict == "충족" else ("위반" if verdict == "미충족" else "보류")


def generation_summary(rows: list[dict]) -> dict:
    per = {r["rule_id"]: bucket(r["verdict"]) for r in rows if r["group"] == "metric"}
    return {"metric_rules": len(per), "no_violation": all(b != "위반" for b in per.values()),
            "pass": all(b == "충족" for b in per.values()),
            "violations": [k for k, b in per.items() if b == "위반"], "held": [k for k, b in per.items() if b == "보류"]}


def metrics(items: list[dict]) -> dict:
    n = len(items)

    def pct(k: int) -> float | None:
        return round(k / n * 100, 1) if n else None

    no_v = sum(1 for it in items if it["summary"]["no_violation"])
    full = sum(1 for it in items if it["summary"]["pass"])
    per_rule: dict[str, dict] = {}
    info: dict[str, dict] = {}
    for it in items:
        for r in it["rules"]:
            if r["group"] in ("metric", "info"):
                table = per_rule if r["group"] == "metric" else info
                table.setdefault(r["rule_id"], {"충족": 0, "보류": 0, "위반": 0})[bucket(r["verdict"])] += 1
    return {"evaluated": n,
            "no_violation_rate": pct(no_v), "no_violation": no_v,
            "full_pass_rate": pct(full), "full_pass": full,
            "per_rule": per_rule, "info_rules": info,
            "formula": {"no_violation_rate (대표)": "수치 대상 규정에 미충족이 하나도 없는 생성 건수 ÷ 평가 대상 생성 건수 × 100",
                        "full_pass_rate (보조)": "수치 대상 규정이 모두 충족인 생성 건수 ÷ 평가 대상 생성 건수 × 100",
                        "수치 대상": "group=metric (필수 + 조건에 맞는 조건부 필수, 편성표로 판정 가능한 것)",
                        "보류": "확인 필요(코드·서류)·근거 부족(judge)·판정 누락 — 위반으로 세지 않는다"}}
