"""NCS 능력단위 기준표 (data/ncs/*.json, scripts/ncs_extract.py로 학습모듈 PDF에서 뽑음).

생성 에이전트가 계획(set_plan) 전에 '이 직무는 이런 역량을 길러야 하는구나'를 보는 레퍼런스다.
평가 기준이 아니다: 생성 에이전트가 NCS를 따랐는지 재는 지표는 따로 두고 에이전트에게 보여 주지 않는다.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

NCS_DIR = Path(__file__).resolve().parents[2] / "data" / "ncs"

# 과정 분야(domain_id) → 볼 NCS 소분류. 없는 분야는 NCS 기준표를 주지 않는다.
DOMAIN_NCS = {"ai_engineer": "인공지능"}


@lru_cache(maxsize=1)
def _all_units() -> tuple[dict, ...]:
    """한 번 읽어 메모리에 둔다 (41개 · 약 130KB). 기준표는 거의 안 바뀌어서 서버를 다시 켤 때만 다시 읽는다."""
    return tuple(json.loads(p.read_text(encoding="utf-8")) for p in sorted(NCS_DIR.glob("*.json")))


def ncs_units(domain_id: str | None) -> list[dict]:
    """그 분야에 해당하는 능력단위 전체. 생성 에이전트에 넘기는 칸만 남긴다 (notes·source는 사람이 원문 대조용)."""
    from app import config

    sub = DOMAIN_NCS.get(domain_id or "")
    if not sub or not config.NCS:                  # UCA_NCS=0이면 NCS 없이 (비교용)
        return []
    keep = ("code", "name", "classification", "goal", "key_terms", "elements")
    return [{k: u[k] for k in keep} for u in _all_units() if u["classification"].get("소분류") == sub]
