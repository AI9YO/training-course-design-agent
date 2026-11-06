"""§4.3 에이전트 토론 기반 — Phase 1은 코드만(추가 AI 호출 없음). LLM 없음(p1).

d1 · 근거 순위 1~5, 비대칭 근거 기준, 독립성 규칙, 병합·기각 지적 보존, 방향 충돌(발제 조건 1) 감지
d2 · 합의 기록: 운영자가 확정한 결정을 고정하고, 같은 교과·쟁점이 다시 나오면 이전 합의를 보여 준다.
     재론하려면 이전보다 높은 순위의 새 근거가 있어야 한다.

다중 라운드 토론·사회자·스레드 화면(d3)은 Phase 2.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from pydantic import BaseModel

from app.core.models import Finding

RANK_LABEL = {1: "확정 규정·코드 검사", 2: "공고 원문 인용", 3: "실측 기록", 4: "일관된 AI 평가", 5: "단일 AI 평가"}

_UP = re.compile(r"늘리|늘려|증가|추가|앞당|확대|보강|더 많")
_DOWN = re.compile(r"줄이|줄여|감소|축소|삭제|미루|뒤로|빼")


def evidence_rank(f: Finding) -> int:
    if f.source == "rule" and f.nature == "objective":
        return 1
    if any(e.matched for e in f.evidence):
        return 2
    if f.source == "student":
        return 3
    if f.consistency:
        m = re.match(r"(\d+)명 중 (\d+)명", f.consistency)
        if m and int(m.group(2)) >= 2:
            return 4
    return 5


def apply_evidence_standard(fs: list[Finding]) -> list[Finding]:
    """비대칭 기준: critical(탈락·위반 단정)은 1~3순위 근거가 있어야 한다. 없으면 major로 낮추고 태그를 단다."""
    for f in fs:
        rank = evidence_rank(f)
        f.tags = [t for t in f.tags if not t.startswith("근거 ")] + [f"근거 {rank}순위: {RANK_LABEL[rank]}"]
        if f.severity == "critical" and rank > 3:
            f.severity = "major"
            f.tags.append("근거 부족으로 치명적 → 개선 권장")
    return fs


def independent_votes(voters: list[str]) -> int:
    """독립성 규칙: 같은 페르소나의 반복 실행은 1표. 'nonmajor#2' 같은 실행 표기는 페르소나 id로 합친다."""
    return len({v.split("#")[0] for v in voters})


def direction(text: str) -> int:
    up, down = bool(_UP.search(text)), bool(_DOWN.search(text))
    return 1 if up and not down else -1 if down and not up else 0


def subject_key(f: Finding, subjects: list[str]) -> str | None:
    if f.target.subject_id:
        return f.target.subject_id
    hits = [s for s in subjects if s and s in (f.problem + " " + f.suggestion)]
    return max(hits, key=len) if hits else None


def detect_direction_conflicts(fs: list[Finding], subjects: list[str]) -> list[dict]:
    """발제 조건 1: 같은 교과에 반대 방향의 애매한 수정 제안. 걸린 지적에 debate_id와 태그를 붙인다."""
    by_subject: dict[str, list[Finding]] = defaultdict(list)
    for f in fs:
        if f.nature != "ambiguous" or f.merged_into:
            continue
        if (key := subject_key(f, subjects)) and direction(f.suggestion):
            by_subject[key].append(f)
    out = []
    for subj, items in by_subject.items():
        ups = [f for f in items if direction(f.suggestion) > 0]
        downs = [f for f in items if direction(f.suggestion) < 0]
        if ups and downs:
            did = "dbt_" + hashlib.sha1(subj.encode()).hexdigest()[:8]
            for f in ups + downs:
                f.debate_id = did
                if "방향 충돌" not in f.tags:
                    f.tags.append("방향 충돌")
            out.append({"id": did, "subject": subj, "trigger": "direction",
                        "up": [f.id for f in ups], "down": [f.id for f in downs]})
    return out


def merge_duplicates(fs: list[Finding]) -> list[Finding]:
    """같은 문제 문장은 첫 지적으로 병합하되 지우지 않고 merged_into로 보존한다."""
    seen: dict[str, str] = {}
    for f in fs:
        key = re.sub(r"\s+", "", f.problem.split(" (")[0])
        if key in seen and f.nature == "ambiguous":
            f.merged_into = seen[key]
        else:
            seen.setdefault(key, f.id)
    return fs


# ── d2 합의 기록 ──

class Agreement(BaseModel):
    key: str                 # 교과|쟁점 요약
    subject: str
    issue: str
    conclusion: str
    best_rank: int
    decided_by: str
    version: int


def issue_key(subject: str, problem: str) -> str:
    core = re.sub(r"[\s\d.,()·:]+", "", problem)[:24]
    return f"{subject}|{core}"


def record_agreements(prev: list[Agreement], fs: list[Finding], subjects: list[str], applied_texts: list[str],
                      by: str, version: int) -> list[Agreement]:
    """운영자가 수정 지시를 반영(또는 거절)한 쟁점을 합의 기록으로 남긴다."""
    out = {a.key: a for a in prev}
    for f in fs:
        if f.nature != "ambiguous" or f.merged_into:
            continue
        subj = subject_key(f, subjects) or "과정 전체"
        key = issue_key(subj, f.problem)
        adopted = any(f.suggestion and f.suggestion[:20] in t for t in applied_texts)
        out[key] = Agreement(key=key, subject=subj, issue=f.problem[:200],
                             conclusion="제안 반영" if adopted else "제안 반영 안 함",
                             best_rank=evidence_rank(f), decided_by=by, version=version)
    return list(out.values())


def check_reopen(agreements: list[Agreement], fs: list[Finding], subjects: list[str]) -> list[Finding]:
    """재론 방지: 이미 합의된 쟁점이 다시 나오면, 근거 순위가 더 높지(숫자가 작지) 않으면 '재론 불가'로 표시한다."""
    idx = {a.key: a for a in agreements}
    for f in fs:
        a = idx.get(issue_key(subject_key(f, subjects) or "과정 전체", f.problem))
        if a is None:
            continue
        if evidence_rank(f) < a.best_rank:
            f.tags.append(f"재론 가능: v{a.version} 합의({a.conclusion})보다 강한 새 근거")
        else:
            f.tags.append(f"이전 합의 있음: v{a.version} {a.conclusion} — 새 근거 없음")
            f.rejected_reason = f"v{a.version} 합의 기록과 같은 쟁점, 새 근거 없음"
    return fs
