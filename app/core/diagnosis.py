"""1회차 실패 진단 — 코드만, AI 호출 없음 (docs/설계_커버리지_판정.md §7).

판정이 실패하면 원인을 분류하고 2회차를 어떻게 돌릴지 정한다.
- subjects: 수료 못 한 커버 대상의 '하'가 일부 교과에 몰림 → 그 교과를 반드시 고칠 교과로 지정해 표적 수정
- capacity: '하'가 대부분 교과에 퍼짐 → 교과만 고쳐서는 안 됨. 조건(입과 준비·시간·범위)을 바꿔야 2회차를 돌릴 수 있다
- unstable: 같은 학생의 수료 판정이 실행마다 갈림 → 편성표는 두고 학생 평가만 다시
- rules: 규정 축 실패 → 위반 항목을 지시로 넘겨 수정
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter

from app.core.models import Conditions, PersonaSpec, Version

WIDESPREAD = 0.75        # 수료 못 한 학생이 '하'로 본 교과 비율이 이 이상이면 교과 수정으로는 못 고친다
MAX_TARGETS = 4          # 표적 수정에서 반드시 고칠 교과 최대 수


def conditions_key(c: Conditions | dict) -> str:
    """조건이 바뀌었는지 비교하는 지문 (설계 의도 제외 — 검증 결과를 바꾸지 않는 칸)."""
    d = c.model_dump() if isinstance(c, Conditions) else dict(c)
    d.pop("design_intent", None)
    return hashlib.sha1(json.dumps(d, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _runs(v: Version, pid: str) -> list[dict]:
    return [j for j in v.journals if j["persona_id"] == pid and j.get("finished")
            and not j.get("fidelity", {}).get("excluded")]


def diagnose(v: Version, roster: list[PersonaSpec], c: Conditions) -> dict:
    vd = v.verdict
    if vd is None:
        return {"passed": None, "causes": [], "next": None}
    out: dict = {"passed": vd.passed, "causes": [], "next": None, "conditions_key": conditions_key(c)}
    if vd.passed:
        return out
    spec = {p.id: p for p in roster}
    subjects = {s.name: s for co in v.curriculum.courses for s in co.subjects}
    n_subj = max(len(subjects), 1)

    if not vd.rules.passed:
        out["causes"].append({"kind": "rules", "persona": None, "detail": vd.rules.reasons,
                              "fix": "규정 위반 항목을 고친다 (객관 위반은 수정 지시로 넘어간다)."})

    for p in v.persona_results:
        s = spec.get(p.persona_id)
        if p.completion != "no" or (s is not None and s.scope != "cover"):
            continue
        runs = _runs(v, p.persona_id)
        comps = {r.get("completion") for r in runs}
        low = [t for t, lv in p.levels.items() if lv == "low"]
        share = len(low) / n_subj
        if len(runs) > 1 and len(comps) > 1 and comps & {"가능", "위험"}:
            out["causes"].append({"kind": "unstable", "persona": p.name,
                                  "detail": f"실행 {len(runs)}회 중 수료 판정이 갈림({', '.join(sorted(comps))})",
                                  "fix": "편성표는 그대로 두고 학생 평가만 다시 한다."})
            continue
        if share >= WIDESPREAD:
            # 막힌 교과의 선수 지식 중 이 학생이 아는 것(입과 준비 포함)에 없는 것 → 입과 준비(사전과정)에 넣을 후보
            # 과정 안 앞 교과에서 가르치는 개념은 빼고(그건 사전과정이 아니라 분량 문제), 입과 전에 몰라서 막힌 것만 남긴다
            known = [k for k in [*(s.knows if s else []), *c.entry_knowledge] if k != "*"]
            known_all = bool(s and "*" in s.knows)
            ordered = sorted(subjects.values(), key=lambda x: (x.week_start or 0, x.week_end or 0))
            taught: dict[str, set[str]] = {}
            pool: set[str] = set()
            for x in ordered:
                taught[x.name] = set(pool)
                pool |= {*x.concepts_taught, *x.topics, x.name}
            missing = Counter(pre for t in low if t in subjects for pre in subjects[t].prerequisites
                              if not known_all and not any(k in pre or pre in k for k in known)
                              and not any(k in pre or pre in k for k in taught.get(t, ())))
            workload = p.scores.get("workload")
            out["causes"].append({
                "kind": "capacity", "persona": p.name,
                "detail": f"교과 {len(low)}/{n_subj}개를 '하'로 이해 — 일부 교과가 아니라 과정 전체가 이 학생 수준을 넘음"
                          + (f", 학습 분량 {workload:g}점" if workload is not None else ""),
                "options": [
                    {"change": "entry_knowledge", "label": "입과 준비(사전과정)에 선수 지식 추가",
                     "add": [k for k, _ in missing.most_common(6)]},
                    {"change": "hours", "label": "총 시간·기간을 늘리거나 범위를 줄임",
                     "add": []},
                    {"change": "scope", "label": f"{p.name}을(를) '불가피 포함' 또는 '선발에서 제외'로",
                     "add": []},
                ],
                "fix": "3단계 조건을 바꾼 뒤 2회차를 돌린다 (교과 수정만으로는 같은 실패가 반복됨)."})
            continue
        gaps = [g for g in p.issues if g.get("subject") in low]
        out["causes"].append({
            "kind": "subjects", "persona": p.name,
            "detail": f"'하' 교과 {len(low)}/{n_subj}개에 몰림: {', '.join(low[:MAX_TARGETS])}",
            "targets": [subjects[t].id for t in low[:MAX_TARGETS] if t in subjects and subjects[t].id],
            "target_names": low[:MAX_TARGETS],
            "feedback": [f"[{p.name} 수료 불가] {g['problem']} → {g['suggestion']}" for g in gaps][:8],
            "fix": "막힌 교과만 표적 수정한다."})

    kinds = {x["kind"] for x in out["causes"]}
    if not out["causes"]:
        out["causes"].append({"kind": "unknown", "persona": None, "detail": vd.learners.reasons + vd.rules.reasons,
                              "fix": "결과 화면의 지적을 보고 운영자가 수정 지시를 적는다."})
        out["next"] = "revise"
    elif "capacity" in kinds:
        out["next"] = "conditions"
    elif kinds <= {"unstable"}:
        out["next"] = "revalidate"
    else:
        out["next"] = "revise"
    return out
