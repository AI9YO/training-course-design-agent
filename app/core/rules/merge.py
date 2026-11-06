"""[A] 규칙 집합 = 사업 프리셋 ⊕ 공고 추출 (설계서 §4.1 A).

- 같은 측정 항목·같은 방향(하한/상한/일치/목록)의 계산 규정이 둘 다 있으면
  - 값이 같으면 공고 규정에 origin="both"
  - 값이 다르면 **공고 값 우선**(결정됨 2026-11-04), merge_flag="conflict", 프리셋 조건은 conflict_with에 보존
- 프리셋에만 있는 규정 → merge_flag="missing_suspect" (권장 등급은 표시만, 관문 대상 아님)
- 공고에만 있는 규정 → merge_flag="notice_only"

c4e 관문은 missing_suspect·conflict를 전부 처리해야 열린다(gate_blockers).
"""

from __future__ import annotations

from app.core.models import Rule

_DIRECTION = {">=": "min", ">": "min", "<=": "max", "<": "max", "==": "eq", "between": "range", "in": "set"}
_MATCHABLE = ("required", "conditional")


def _key(r: Rule) -> tuple[str, str] | None:
    if r.method != "compute" or not r.condition:
        return None
    return r.condition.metric, _DIRECTION[r.condition.op]


def merge(preset: list[Rule], notice: list[Rule]) -> list[Rule]:
    pool: dict[tuple[str, str], list[Rule]] = {}
    for p in preset:
        if (k := _key(p)) and p.grade in _MATCHABLE:
            pool.setdefault(k, []).append(p)
    used: set[str] = set()
    out: list[Rule] = []

    for n in notice:
        n = n.model_copy(deep=True)
        n.origin = "notice"
        cands = [p for p in pool.get(_key(n), []) if p.id not in used] if _key(n) else []
        if cands:
            p = cands[0]
            used.add(p.id)
            if p.condition.value == n.condition.value:
                n.origin, n.merge_flag = "both", None
            else:
                n.merge_flag, n.conflict_with = "conflict", p.condition
            n.evidence = n.evidence + p.evidence
        else:
            n.merge_flag = "notice_only"
        out.append(n)

    for p in preset:
        if p.id in used:
            continue
        p = p.model_copy(deep=True)
        p.origin = "preset"
        p.merge_flag = None if p.grade == "recommended" else "missing_suspect"
        out.append(p)
    return out


def gate_blockers(rules: list[Rule]) -> list[Rule]:
    """c4e 확인 관문을 막는 규정: 누락 의심·충돌 중 운영자가 아직 확인하지 않은 것."""
    return [r for r in rules if r.merge_flag in ("missing_suspect", "conflict") and not r.confirmed_by]


def groups(rules: list[Rule]) -> dict[str, list[Rule]]:
    """c4e 화면 4묶음: 둘 다 · 공고 고유 · 프리셋만(누락 의심) · 충돌."""
    g: dict[str, list[Rule]] = {"both": [], "notice_only": [], "preset_only": [], "conflict": []}
    for r in rules:
        if r.merge_flag == "conflict":
            g["conflict"].append(r)
        elif r.origin == "both":
            g["both"].append(r)
        elif r.origin == "preset":
            g["preset_only"].append(r)
        else:
            g["notice_only"].append(r)
    return g
