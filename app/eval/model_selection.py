"""생성 에이전트 모델 선정 평가 (오프라인 평가 전용 — 생성 에이전트에 절대 보여 주지 않는다).

모델 선정 = 내용(judge) + 과정(app/eval/process.py, 기록에서 코드로 계산).
여기는 내용 judge: 팀 프로젝트가 교과목과 연결되는가(교과목마다 연결/미연결), 훈련생이 직접 문제를 해결할 수 있는가.
기업 직무 연결(설계 의도 반영)은 메타몰픽 평가(app/eval/metamorphic.py)가 본다.
시간·비율·주차 코드 검사는 넣지 않는다: 생성 에이전트의 check_hours가 FAIL이면 finish를 막아 끝까지 마친 생성은 모델과 상관없이 늘 통과한다.
기준표·프롬프트: data/eval/model_selection/
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.eval.regulation import _subjects

DATA = Path(__file__).resolve().parents[2] / "data" / "eval" / "model_selection"

TRACK_KO = {"common": "공통", "track": "트랙", "capstone": "프로젝트"}


# ── judge 출력 형식 ──────────────────────────────────────────

class SubjectLink(BaseModel):
    subject: str                                      # 프로젝트가 아닌 교과목명 그대로
    linked: bool
    evidence: list[str] = Field(default_factory=list)  # 교과목 쪽 내용 → 프로젝트 쪽 과업·산출물
    reason: str


class SelfDirected(BaseModel):
    verdict: Literal["충족", "미충족", "근거 부족"]
    evidence: list[str] = Field(default_factory=list)
    reason: str


class ModelSelectionJudgement(BaseModel):
    subject_links: list[SubjectLink]
    untaught_in_project: list[str] = Field(default_factory=list)   # 프로젝트가 요구하는데 어느 교과목에서도 안 배운 기술
    self_directed: SelfDirected


def load() -> tuple[dict, str, str]:
    return (json.loads((DATA / "criteria.json").read_text(encoding="utf-8")),
            (DATA / "judge_system.md").read_text(encoding="utf-8"), (DATA / "judge_request.md").read_text(encoding="utf-8"))


# ── 커리큘럼 → judge용 글 (시간 정보 없음) ───────────────────

def _subject_text(i: int, s: dict) -> str:
    lines = [f"{i}. {s['name']} [{TRACK_KO.get(s.get('track'), s.get('track'))}]"]
    if s.get("topics"):
        lines.append("   핵심 내용: " + "; ".join(s["topics"]))
    if s.get("objectives"):
        lines += ["   학습 목표:"] + [f"   - {o}" for o in s["objectives"]]
    if s.get("deliverable"):
        lines.append(f"   제출물: {s['deliverable']}")
    return "\n".join(lines)


def _project_text(i: int, s: dict) -> str:
    lines = [_subject_text(i, s)]
    pp = s.get("project_plan") or {}
    if s.get("tasks"):                                  # 외부 평가 데이터용 (생성 편성표에는 없음)
        lines.append("   과업:")
        lines += [f"   - {x}" for x in s["tasks"]]
    if pp.get("milestones"):
        lines.append("   마일스톤:")
        lines += [f"   - {m.get('weeks') + '주: ' if m.get('weeks') else ''}{m.get('goal')}"
                  + (f" → {m['output']}" if m.get("output") else "") for m in pp["milestones"]]
    if pp.get("deliverables"):
        lines.append("   공통 산출물: " + "; ".join(str(x) for x in pp["deliverables"]))
    if pp.get("rubric"):
        lines.append("   평가 기준:")
        lines += [f"   - {r.get('name')}: {r.get('good') or ''}".rstrip(": ") for r in pp["rubric"]]
    if s.get("notes"):
        lines.append(f"   비고: {s['notes']}")
    return "\n".join(lines)


def render(cur: dict) -> tuple[str, str]:
    """(프로젝트가 아닌 교과목, 대표 과제=프로젝트 교과) — 편성표 순서대로."""
    subs = _subjects(cur)
    others = [_subject_text(i, s) for i, s in enumerate((s for s in subs if s.get("track") != "capstone"), 1)]
    projects = [_project_text(i, s) for i, s in enumerate((s for s in subs if s.get("track") == "capstone"), 1)]
    return "\n".join(others) or "(교과목 없음)", "\n".join(projects) or "(프로젝트 교과 없음)"


def request_text(request: str, cur: dict, target_job: str) -> str:
    subjects, projects = render(cur)
    return request.format(target_job=target_job or "(입력 없음)", subjects=subjects, projects=projects)


def norm_name(name: str) -> str:
    """judge가 붙여 쓰는 번호('1. ')·트랙 표시(' [공통]')를 떼고 공백을 정리한 교과목명."""
    name = re.sub(r"^\s*\d+\.\s*", "", name)
    name = re.sub(r"\s*\[[^\]]*\]\s*$", "", name)
    return " ".join(name.split())


def link_summary(cur: dict, jm: ModelSelectionJudgement) -> dict:
    """프로젝트가 아닌 교과목마다 judge 연결 판정을 붙이고 연결률을 낸다. judge가 빠뜨린 교과목은 누락(분모에서 뺌)."""
    got = {norm_name(x.subject): x for x in jm.subject_links}
    rows = []
    for s in _subjects(cur):
        if s.get("track") == "capstone":
            continue
        x = got.get(norm_name(s["name"]))
        rows.append({"subject": s["name"], "linked": x.linked if x else None,
                     "evidence": x.evidence if x else [], "reason": x.reason if x else "judge가 판정하지 않음"})
    judged = [r for r in rows if r["linked"] is not None]
    linked = sum(1 for r in judged if r["linked"])
    return {"subjects": len(rows), "judged": len(judged), "missing": len(rows) - len(judged), "linked": linked,
            "link_rate": linked / len(judged) if judged else None,
            "unlinked": [r["subject"] for r in judged if not r["linked"]],
            "untaught_in_project": jm.untaught_in_project, "rows": rows}


# ── 생성 하나·모델별 요약 (POST /api/eval/model_selection) ──────

VERDICTS = ("충족", "미충족", "근거 부족")


def _mean(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def generation_result(runs: list[dict]) -> dict:
    """judge를 여러 번 돌린 생성 하나 → 연결률 평균, 미연결 교과목(과반), 안 배운 기술, 직접 문제 해결(다수결)."""
    n = len(runs)
    votes = {v: sum(1 for r in runs if r["self_directed"] == v) for v in VERDICTS}
    top = max(VERDICTS, key=lambda v: votes[v])
    unlinked: dict[str, int] = {}
    for r in runs:
        for s in r["unlinked"]:
            unlinked[s] = unlinked.get(s, 0) + 1
    return {"link_rate": _mean([r["link_rate"] for r in runs]),
            "unlinked": sorted(s for s, k in unlinked.items() if k * 2 > n),
            "untaught_in_project": runs[-1]["untaught_in_project"] if runs else [],
            "untaught_count": _mean([len(r["untaught_in_project"]) for r in runs]),
            "self_directed": top if votes[top] else None, "self_directed_votes": votes,
            "agreement": votes[top] / n if n else None}


def summarize(rows: list[dict]) -> dict:
    """여러 생성 → 모델별 내용 지표. self_directed는 충족·미충족·근거 부족 건수와 충족률."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r.get("model") or "(비용 기록 없음)", []).append(r)
    out = {}
    for model, rs in by.items():
        n = len(rs)
        counts = {v: sum(1 for r in rs if r["self_directed"] == v) for v in VERDICTS}
        out[model] = {"generations": n,
                      "link_rate_mean": _mean([r["link_rate"] for r in rs]),
                      "all_linked_rate": round(sum(1 for r in rs if not r["unlinked"]) / n, 4),
                      "untaught_count_mean": _mean([r["untaught_count"] for r in rs]),
                      "self_directed": counts,
                      "self_directed_rate": round(counts["충족"] / n, 4)}
    return out
