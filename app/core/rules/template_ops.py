"""템플릿(사업 프리셋) 점검과 판 비교. LLM 없는 순수 로직.

- check_template: 저장을 막는 오류(errors)와 알려 주기만 하는 경고(warnings)
- diff_templates: 두 판 사이 바뀐 규칙·근거 문서·기본 정보
- trace: 규칙 → 근거 문서, 근거 문서 → 규칙 연결표
"""

from __future__ import annotations

import re
from typing import Any

from app.core.models import RulePreset
from app.core.rules.engine import METRICS

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
URL_RE = re.compile(r"^https?://", re.IGNORECASE)
RESERVED_IDS = {"meta", "files"}               # /api/templates/<id>와 겹치는 경로 이름
_DATE_METRICS = ("start_date", "end_date")
_TEXT_METRICS = ("job_code",)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_META = ("name", "as_of", "verified", "source_note", "description")
_RULE_FIELDS = ("item", "grade", "method", "condition", "description", "on_violation", "scope", "evidence",
                "confidence", "verified")
_SOURCE_FIELDS = ("title", "kind", "grade", "issuer", "number", "issued", "url", "file", "checked_at", "note")


def _scalar_ok(metric: str, v: Any) -> bool:
    if metric in _DATE_METRICS:
        return isinstance(v, str) and bool(_DATE_RE.match(v))
    if metric in _TEXT_METRICS:
        return isinstance(v, str | int) and str(v).strip() != ""
    return isinstance(v, int | float) and not isinstance(v, bool)


def condition_error(metric: str, op: str, value: Any) -> str | None:
    """검사 엔진이 비교하다 멈추지 않게, 저장 전에 값 모양을 확인한다."""
    kind = "날짜(YYYY-MM-DD)" if metric in _DATE_METRICS else "글자" if metric in _TEXT_METRICS else "숫자"
    if op == "between":
        if not (isinstance(value, list) and len(value) == 2 and all(_scalar_ok(metric, x) for x in value)):
            return f"'between'에는 {kind} 두 개(하한, 상한)가 필요해요."
        if value[0] > value[1]:
            return "범위의 하한이 상한보다 커요."
        return None
    if op == "in":
        if not (isinstance(value, list) and value and all(_scalar_ok(metric, x) for x in value)):
            return f"'in'에는 {kind} 목록이 필요해요."
        return None
    if not _scalar_ok(metric, value):
        return f"값은 {kind}여야 해요."
    return None


def check_template(t: RulePreset) -> dict[str, list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if t.id in RESERVED_IDS:
        errors.append(f"'{t.id}'는 예약된 이름이라 템플릿 id로 쓸 수 없어요.")
    if not ID_RE.match(t.id):
        errors.append(f"템플릿 id '{t.id}'는 영문 소문자로 시작하고 영문 소문자·숫자·_만 쓸 수 있어요(2~41자).")
    if not t.name.strip():
        errors.append("템플릿 이름이 비어 있어요.")
    src_ids = [s.id for s in t.sources]
    for d in {x for x in src_ids if src_ids.count(x) > 1}:
        errors.append(f"근거 문서 id '{d}'가 겹쳐요.")
    rule_ids = [r.id for r in t.rules]
    for d in {x for x in rule_ids if rule_ids.count(x) > 1}:
        errors.append(f"규칙 id '{d}'가 겹쳐요.")
    for s in t.sources:
        if s.url and not URL_RE.match(s.url.strip()):
            errors.append(f"근거 문서 '{s.title}'의 링크는 http:// 또는 https://로 시작해야 해요.")
    known = set(src_ids)
    by_id = {s.id: s for s in t.sources}
    for r in t.rules:
        if not r.item.strip():
            errors.append(f"{r.id}: 규칙 내용이 비어 있어요.")
        if r.method == "compute":
            if r.condition is None:
                errors.append(f"{r.id}: '계산' 규칙에는 조건(측정 항목·비교·값)이 있어야 해요.")
            elif r.condition.metric not in METRICS:
                errors.append(f"{r.id}: 측정 항목 '{r.condition.metric}'은 검사 엔진이 계산하지 못해요.")
            elif msg := condition_error(r.condition.metric, r.condition.op, r.condition.value):
                errors.append(f"{r.id}: {msg}")
        for e in r.evidence:
            if e.url and not URL_RE.match(e.url.strip()):
                errors.append(f"{r.id}: 근거 링크는 http:// 또는 https://로 시작해야 해요.")
            if e.source_id and e.source_id not in known:
                errors.append(f"{r.id}: 근거가 없는 문서 '{e.source_id}'를 가리켜요.")
        if not r.evidence:
            warnings.append(f"{r.id}: 근거가 없어요. 어디서 온 규칙인지 적어 주세요.")
        elif not any(e.source_id for e in r.evidence):
            warnings.append(f"{r.id}: 근거가 근거 문서 목록과 연결되지 않았어요.")
        if r.verified and not any(e.source_id in by_id and by_id[e.source_id].grade == "1차" and e.location.strip()
                                  for e in r.evidence):
            warnings.append(f"{r.id}: '확인됨'으로 표시했지만 1차 문서의 조항 위치가 있는 근거가 없어요.")
    used = {e.source_id for r in t.rules for e in r.evidence if e.source_id}
    for s in t.sources:
        if s.id not in used:
            warnings.append(f"근거 문서 '{s.title}'를 인용하는 규칙이 없어요.")
        if not (s.url or s.file):
            warnings.append(f"근거 문서 '{s.title}'에 링크나 원문 파일이 없어요.")
    return {"errors": errors, "warnings": warnings}


def _dump(x: Any) -> Any:
    return x.model_dump(mode="json") if hasattr(x, "model_dump") else x


def diff_templates(a: RulePreset | None, b: RulePreset) -> dict[str, Any]:
    """a → b 에서 바뀐 것. a가 None이면 전부 추가."""
    out: dict[str, Any] = {"meta": [], "rules": {"added": [], "removed": [], "changed": []},
                           "sources": {"added": [], "removed": [], "changed": []}}
    if a is not None:
        for k in _META:
            if getattr(a, k) != getattr(b, k):
                out["meta"].append({"field": k, "before": getattr(a, k), "after": getattr(b, k)})

    def cmp(xs: list, ys: list, fields: tuple[str, ...], key: str, label) -> None:
        old = {x.id: x for x in xs}
        new = {y.id: y for y in ys}
        for i, y in new.items():
            if i not in old:
                out[key]["added"].append({"id": i, "label": label(y)})
            else:
                ch = [{"field": f, "before": _dump(getattr(old[i], f)), "after": _dump(getattr(y, f))}
                      for f in fields if _dump(getattr(old[i], f)) != _dump(getattr(y, f))]
                if ch:
                    out[key]["changed"].append({"id": i, "label": label(y), "fields": ch})
        for i, x in old.items():
            if i not in new:
                out[key]["removed"].append({"id": i, "label": label(x)})

    cmp(a.rules if a else [], b.rules, _RULE_FIELDS, "rules", lambda r: r.item)
    cmp(a.sources if a else [], b.sources, _SOURCE_FIELDS, "sources", lambda s: s.title)
    return out


def summarize(d: dict[str, Any]) -> str:
    parts = []
    for key, name in (("rules", "규칙"), ("sources", "근거 문서")):
        for k, verb in (("added", "추가"), ("changed", "수정"), ("removed", "삭제")):
            if n := len(d[key][k]):
                parts.append(f"{name} {verb} {n}")
    if d["meta"]:
        parts.append("기본 정보 수정")
    return " · ".join(parts) or "바뀐 내용 없음"


def trace(t: RulePreset) -> dict[str, Any]:
    """규칙 ↔ 근거 문서 연결. 연결 안 된 근거(옛 형식)는 unlinked로 따로."""
    by_source: dict[str, list[dict]] = {s.id: [] for s in t.sources}
    unlinked = []
    for r in t.rules:
        for e in r.evidence:
            row = {"rule_id": r.id, "item": r.item, "location": e.location, "quote": e.quote}
            if e.source_id in by_source:
                by_source[e.source_id].append(row)
            else:
                unlinked.append({**row, "url": e.url})
    return {"by_source": by_source, "unlinked": unlinked}
