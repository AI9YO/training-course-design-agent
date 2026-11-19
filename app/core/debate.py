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
    # 2순위는 공고 원문 인용만. AI 지적의 편성표 인용(location '편성표 · …')은 근거 위치 표시용이라 순위를 올리지 않는다
    if any(e.matched and not e.location.startswith("편성표") for e in f.evidence):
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


# ── d3 다중 라운드 토론: 진행·집계 (코드) ──

MIN_ROUNDS, MAX_ROUNDS, MAX_PARTICIPANTS = 2, 3, 4   # Q15 결정값
_NEEDS_EVIDENCE = ("rebuttal", "objection")


def _norm(s: str) -> str:
    return re.sub(r"[\s\"'“”‘’·.,()\[\]-]+", "", s)


def add_comment(thread: dict, author: str, author_id: str, side: str, turn: dict, pool: list[str]) -> dict:
    """댓글을 붙이고 유효성을 코드로 판정한다: 반론·이의는 근거 필수, 근거는 근거 자료에 실제로 있는 문장이어야 한다."""
    pool_n = [_norm(p) for p in pool]
    ev = [e for e in turn.get("evidence", []) if e.strip()]
    found = [e for e in ev if any(_norm(e)[:30] and _norm(e)[:30] in p for p in pool_n)]
    valid, why = True, ""
    if turn["kind"] in _NEEDS_EVIDENCE and not found:
        valid, why = False, "근거 없는 반론·이의(무효)" if not ev else "근거 자료에 없는 인용(무효)"
    c = {"no": len(thread["comments"]) + 1, "round": thread["round"], "author": author, "author_id": author_id,
         "side": side, "kind": turn["kind"], "refs": turn.get("refs", []), "text": turn["text"],
         "evidence": found, "evidence_rank": 1 if found else None, "proposal": turn.get("proposal", ""),
         "valid": valid, "blinded": why or None, "flags": []}
    thread["comments"].append(c)
    return c


def apply_flags(thread: dict, flags: list[dict]) -> None:
    by_no = {c["no"]: c for c in thread["comments"]}
    for f in flags:
        c = by_no.get(f["comment_no"])
        if c is None:
            continue
        # 사회자는 표시만 한다(설계 §4.3). 유효성은 add_comment의 근거 대조(코드)로만 정한다.
        c["flags"].append(f"{f['kind']}: {f['note']}")


def consensus(thread: dict, participant_ids: list[str]) -> dict | None:
    """가장 최근의 유효한 합의안이 (1) 제안자를 뺀 참여자 전원(독립성 규칙: 사람 단위) 동의를 얻고
    (2) 그 뒤 유효한 이의가 없으며 (3) 제시 후 한 라운드 이상 지났으면 합의."""
    props = [c for c in thread["comments"] if c["kind"] == "proposal" and c["valid"] and c["proposal"]]
    if props:
        p = props[-1]
        after = [c for c in thread["comments"] if c["no"] > p["no"] and c["valid"]]
        consents = {c["author_id"] for c in after if c["kind"] == "consent"}
        others = set(participant_ids) - {p["author_id"]}
        if not any(c["kind"] == "objection" for c in after) and others <= consents and thread["round"] > p["round"]:
            return p
    return _counter_proposal(thread, participant_ids)


def _counter_proposal(thread: dict, participant_ids: list[str]) -> dict | None:
    """이의(objection)에 절충안을 담아 내고, 나머지 전원이 그 이의를 짚어(refs) 동의했으면 그 절충안이 합의안이다.
    (발언자가 대안을 proposal 대신 objection으로 내는 경우 — 내용상 수정 제안이므로 같은 합의 규칙을 적용)"""
    objs = [c for c in thread["comments"] if c["kind"] == "objection" and c["valid"]]
    if not objs:
        return None
    o = objs[-1]
    after = [c for c in thread["comments"] if c["no"] > o["no"] and c["valid"]]
    if any(c["kind"] == "objection" for c in after):
        return None
    consents = {c["author_id"] for c in after if c["kind"] == "consent" and o["no"] in c["refs"]}
    others = set(participant_ids) - {o["author_id"]}
    if others and others <= consents and thread["round"] > o["round"]:
        return {**o, "proposal": o["proposal"] or o["text"]}
    return None


def new_thread(debate: dict, participants: list[dict]) -> dict:
    return {"id": debate["id"], "subject": debate["subject"], "trigger": debate["trigger"], "status": "open",
            "round": 1, "participants": participants[:MAX_PARTICIPANTS], "comments": [], "result": None}


def close(thread: dict, agreed: dict | None, mediation: str = "") -> dict:
    if agreed:
        thread["status"] = "agreed"
        thread["result"] = {"kind": "agreement", "proposal": agreed["proposal"], "by": agreed["author"], "no": agreed["no"]}
    elif mediation:
        thread["status"] = "mediation"
        thread["result"] = {"kind": "mediation", "issue": mediation}
    else:
        thread["status"] = "no_consensus"
        best = {}
        for c in thread["comments"]:
            if c["valid"] and c["kind"] in ("claim", "rebuttal", "proposal") and c["side"] not in best:
                best[c["side"]] = {"no": c["no"], "text": c["proposal"] or c["text"], "evidence": c["evidence"]}
        thread["result"] = {"kind": "unresolved", "sides": best}
    return thread
