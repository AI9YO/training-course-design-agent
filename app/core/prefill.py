"""③ 과정 조건 자동 채우기 — 코드 쪽 (p1).

AI가 낸 칸 값은 (1) 인용이 그 서류 원문에 실제로 있어야 하고 (2) 칸의 형식으로 바뀌어야 채운다.
둘 중 하나라도 실패하면 값은 버리고, 인용이 맞으면 '조건' 힌트로만 남긴다. 지어낸 값이 칸에 들어가지 않게 한다.
"""

from __future__ import annotations

import re
from datetime import date

from app.core.rules.evidence import _norm

INT = {"total_hours", "days_per_week", "class_size", "non_major_ratio"}
FLOAT = {"months", "daily_hours", "min_project_ratio"}
RANGES = {"days_per_week": (1, 7), "daily_hours": (0.5, 12), "months": (0.5, 36), "total_hours": (1, 5000),
          "class_size": (1, 500), "non_major_ratio": (0, 100), "min_project_ratio": (0, 1)}


def _coerce(field: str, raw: str, tracks: list[str]):
    raw = raw.strip()
    if not raw:
        return None
    if field in INT or field in FLOAT:
        m = re.search(r"-?\d+(?:[.,]\d+)?", raw.replace(",", ""))
        if not m:
            return None
        v = float(m.group(0))
        if field == "min_project_ratio" and v > 1:
            v = v / 100            # 30 → 0.3
        lo, hi = RANGES[field]
        if not lo <= v <= hi:
            return None
        return int(v) if field in INT else v
    if field == "start_date":
        try:
            return date.fromisoformat(raw[:10]).isoformat()
        except ValueError:
            return None
    if field == "track":
        return next((t for t in tracks if t.replace("·", "").lower() in raw.replace("·", "").lower()), None)
    if field == "required_subjects":
        return [x.strip() for x in re.split(r"[,，/·]", raw) if x.strip()][:10] or None
    return raw[:300]


def verify(found: list[dict], docs: list[dict], tracks: list[str]) -> dict[str, dict]:
    """칸 이름 → {value, constraint, quote, source, doc_id}. 같은 칸이 여러 번 나오면 값이 있는 쪽을 먼저 쓴다."""
    texts = {d["filename"]: (d["id"], _norm(d["text"])) for d in docs}
    out: dict[str, dict] = {}
    for f in sorted(found, key=lambda x: not x.get("value")):
        q = _norm(f.get("quote", ""))
        hit = texts.get(f.get("source", "")) if q else None
        if hit is None or q not in hit[1]:
            hit = next(((n, t) for n, t in texts.items() if q and q in t[1]), None)
            if hit is None:
                continue                      # 서류에 없는 인용 → 버림
            src, (doc_id, _) = hit
        else:
            src, doc_id = f["source"], hit[0]
        value = _coerce(f["field"], f.get("value", ""), tracks)
        cur = out.get(f["field"])
        if cur and cur.get("value") is not None:
            continue
        out[f["field"]] = {"value": value, "constraint": (f.get("constraint") or "").strip()[:80],
                           "quote": f["quote"].strip()[:300], "source": src, "doc_id": doc_id}
    return out


def apply(defaults: dict, prefill: dict[str, dict]) -> dict:
    """저장된 조건이 없을 때 기본값 위에 서류 값을 얹는다."""
    out = dict(defaults or {})
    for k, v in prefill.items():
        if v.get("value") is not None:
            out[k] = v["value"]
    return out
