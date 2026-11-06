"""원본 규정 프로필 → 통합 프리셋(app/core/rules/presets/*.json) 변환.

입력:
  - joupark data/profiles/*.json 6종 (kdt_regular, kdt_short, kdc, card_general, ai_campus, sandaetuk)
  - 이익준 data/rules_kdt.json → kdt_8

Q4 결정(2026-11-05): 프리셋은 데이터로만 변환하고 검증 전까지 모든 규정을 verified=False로 둔다.
원본의 출처 등급(1차·2차 등)은 description에 남긴다.

사용법: python scripts/convert_presets.py <joupark profiles 폴더> <이익준 rules_kdt.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.models import Condition, Evidence, Rule, RulePreset

OUT = ROOT / "app" / "core" / "rules" / "presets"
LEVEL = {"FAIL": "required", "WARN": "conditional", "INFO": "recommended"}

# 숫자 조건이 없는 항목 → 사람 확인 규정으로 옮긴다
TEXT_ITEMS = {
    "partners": "기업 협약", "ncs": "NCS 기반 편성", "job_family": "직종 범위", "skillset_certificate": "스킬셋 인증",
    "remote": "원격·혼합 훈련 요건", "title_prefix": "과정명 머리말", "outcome": "성과 지표", "ai_literacy": "AI 리터러시 포함",
}


def _ev(r: dict) -> list[Evidence]:
    loc = r.get("article") or r.get("grade") or ""
    return [Evidence(location=loc, quote=r.get("source", ""), url=r.get("url"))] if r.get("source") else []


def _desc(r: dict) -> str:
    parts = [f"출처 등급: {r['grade']}" if r.get("grade") else "", r.get("note", "")]
    return " · ".join(p for p in parts if p)


def _rule(pid: str, n: int, item: str, r: dict, cond: Condition | None, grade: str | None = None) -> Rule:
    return Rule(
        id=f"{pid}-{n:02d}", item=item,
        grade=grade or LEVEL.get(r.get("level", "WARN"), "conditional"),
        method="compute" if cond else "human_check",
        condition=cond, description=_desc(r), evidence=_ev(r),
        on_violation=r.get("on_violation", ""), verified=False, origin="preset", confidence=0.5,
    )


def from_joupark(d: dict) -> RulePreset:
    pid, rules = d["id"], []

    def add(item, r, cond=None, grade=None):
        rules.append(_rule(pid, len(rules) + 1, item, r, cond, grade))

    if r := d.get("total_hours"):
        if "min" in r:
            add(f"총 훈련시간 {r['min']}시간 이상", r, Condition(metric="total_hours", op=">=", value=r["min"], unit="시간"))
        if "max" in r:
            add(f"총 훈련시간 {r['max']}시간 이하", r, Condition(metric="total_hours", op="<=", value=r["max"], unit="시간"))
        if "min" not in r and "max" not in r:
            add("총 훈련시간 기준", r, grade="human_check")
    if (r := d.get("project_ratio")) and "min" in r:
        add(f"프로젝트 비율 {r['min']:.0%} 이상", r,
            Condition(metric="project_ratio", op=">=", value=r["min"], unit="비율(0~1)"))
    if r := d.get("daily_max_hours"):
        add(f"1일 훈련시간 {r['value']}시간 이하", r, Condition(metric="daily_hours", op="<=", value=r["value"], unit="시간"))
    if r := d.get("allowance_min_hours"):
        add(f"훈련장려금 대상: 총 {r['value']}시간 이상", r,
            Condition(metric="total_hours", op=">=", value=r["value"], unit="시간"))
    if r := d.get("special_allowance"):
        add(f"특별훈련수당 대상: 총 {r['min_total']}시간 이상", r,
            Condition(metric="total_hours", op=">=", value=r["min_total"], unit="시간"))
        add(f"특별훈련수당 대상: 1일 {r['min_daily']}시간 이상", r,
            Condition(metric="daily_hours", op=">=", value=r["min_daily"], unit="시간"))
    if (r := d.get("instructor_bonus")) and "min" in r:
        add(f"현직자 강사 비율 {r['min']:.0%} 이상(가점)", r,
            Condition(metric="industry_instructor_ratio", op=">=", value=r["min"], unit="비율(0~1)"))
    for key, label in TEXT_ITEMS.items():
        if r := d.get(key):
            add(label, r, grade="human_check")
    if allowed := d.get("delivery"):
        src = d.get("delivery_source", {})
        add(f"훈련 방식 허용: {' · '.join(allowed)}", {**src, "level": d.get("delivery_level", "FAIL")},
            grade="human_check")
    for u in d.get("unverified", []):
        add(f"[미확인] {u['rule']}", {"source": u.get("source", ""), "level": "INFO"}, grade="human_check")
    return RulePreset(id=pid, name=d["name"], as_of=d.get("as_of"), verified=False,
                      source_note="joupark data/profiles 변환", rules=rules)


def from_ikjun(d: dict) -> RulePreset:
    pid, rules, src = "kdt_8", [], d["rules"]
    if r := src.get("min_total_hours"):
        rules.append(_rule(pid, 1, r["label"], {**r, "level": "FAIL", "grade": "확인(고용24)"},
                           Condition(metric="total_hours", op=">=", value=r["value"], unit="시간")))
    if r := src.get("min_project_ratio"):
        rules.append(_rule(pid, 2, r["label"], {**r, "level": "FAIL", "grade": "확인(고용24)"},
                           Condition(metric="project_ratio", op=">=", value=r["value"] / 100, unit="비율(0~1)")))
    for u in d.get("unverified", []):
        rules.append(_rule(pid, len(rules) + 1, f"[미확인] {u}", {"note": d.get("note", ""), "level": "INFO"},
                           None, grade="human_check"))
    return RulePreset(id=pid, name=d["name"], as_of=d.get("checked_at"), verified=False,
                      source_note="이익준 data/rules_kdt.json 변환", rules=rules)


def main(profiles_dir: str, ikjun_rules: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    presets = [from_joupark(json.loads(p.read_text(encoding="utf-8")))
               for p in sorted(Path(profiles_dir).glob("*.json"))]
    presets.append(from_ikjun(json.loads(Path(ikjun_rules).read_text(encoding="utf-8"))))
    for p in presets:
        (OUT / f"{p.id}.json").write_text(p.model_dump_json(indent=2, exclude_none=True) + "\n", encoding="utf-8")
        print(f"{p.id}: {len(p.rules)}개 규정")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
