"""근거 인용 ↔ 공고 원문 대조 (p1, 팀원 D 근거 96/96 검사).

인용이 공고 원문에 그대로 있으면 matched=True. 공백·줄바꿈·강조 기호 차이는 무시한다.
대조에 실패한 인용은 AI가 지어냈을 수 있으므로 화면에서 따로 표시한다.
"""

from __future__ import annotations

import re

from app.core.models import Rule

_NOISE = re.compile(r"[\s*_`>#|]+")


def _norm(s: str) -> str:
    return _NOISE.sub("", s)


def match_evidence(rules: list[Rule], source_text: str) -> list[Rule]:
    src = _norm(source_text)
    out = []
    for r in rules:
        r = r.model_copy(deep=True)
        for e in r.evidence:
            if r.origin == "notice":
                e.matched = bool(e.quote) and _norm(e.quote) in src
        out.append(r)
    return out


def unmatched(rules: list[Rule]) -> list[tuple[str, str]]:
    return [(r.id, e.quote) for r in rules for e in r.evidence if e.matched is False]
