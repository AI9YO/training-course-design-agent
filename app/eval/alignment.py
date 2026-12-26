"""절대 평가: 교과목-학습 목표 일치도 (오프라인 평가 전용 — 생성 에이전트에 절대 보여 주지 않는다).

편성표 하나를 읽고 학습 목표마다 그 목표의 과업이 교과목의 주제·범위에 맞는지 judge가
일치 / 부분 일치 / 불일치 / 확인 불가로 판정한다. judge에게는 교과목명과 학습 목표만 보여 준다(프롬프트 그대로).
프롬프트: data/eval/alignment/ (사용자가 결과를 직접 보고 고쳐 가며 완성한다)
쓰는 곳: POST /api/eval/alignment (데모 서버, UCA_EVAL_API=1일 때만)
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DATA = Path(__file__).resolve().parents[2] / "data" / "eval" / "alignment"
LABELS = ("일치", "부분 일치", "불일치", "확인 불가")


class GoalJudgement(BaseModel):
    subject: str
    goal: str
    label: Literal["일치", "부분 일치", "불일치", "확인 불가"]
    evidence: list[str] = Field(default_factory=list)
    reason: str


class AlignmentJudgement(BaseModel):
    items: list[GoalJudgement]


def load() -> tuple[str, str]:
    return (DATA / "judge_system.md").read_text(encoding="utf-8"), (DATA / "judge_request.md").read_text(encoding="utf-8")


def goals_of(cur: dict) -> list[tuple[str, str]]:
    """(교과목명, 학습 목표) 목록 — 편성표 순서대로."""
    return [(s["name"], g) for c in cur.get("courses", []) for s in c.get("subjects", []) for g in s.get("objectives", [])]


def render(cur: dict) -> str:
    out = []
    for i, s in enumerate((s for c in cur.get("courses", []) for s in c.get("subjects", [])), 1):
        out.append("\n".join([f"{i}. 교과목명: {s['name']}", "   학습 목표:"] + [f"   - {g}" for g in s.get("objectives", [])]))
    return "\n".join(out) or "(교과목 없음)"


def _key(subject: str, goal: str) -> tuple[str, str]:
    return " ".join(subject.split()), " ".join(goal.split())


def match(cur: dict, jm: AlignmentJudgement) -> list[dict]:
    """편성표의 학습 목표마다 judge 판정을 붙인다. judge가 빠뜨린 목표는 label=None(누락)."""
    got = {_key(i.subject, i.goal): i for i in jm.items}
    rows = []
    for subj, goal in goals_of(cur):
        i = got.get(_key(subj, goal))
        rows.append({"subject": subj, "goal": goal, "label": i.label if i else None,
                     "evidence": i.evidence if i else [], "reason": i.reason if i else "judge가 판정하지 않음"})
    return rows


def summary(rows: list[dict]) -> dict:
    """라벨별 개수와 비율. 일치율 = 일치 / 판정된 목표 수 (판정 누락은 분모에서 뺀다)."""
    c = Counter(r["label"] for r in rows)
    judged = sum(c[x] for x in LABELS)
    return {"goals": len(rows), "judged": judged, "missing": c[None],
            "counts": {x: c[x] for x in LABELS},
            "rates": {x: (c[x] / judged if judged else None) for x in LABELS}}


def agreement(runs: list[list[dict]]) -> dict:
    """같은 편성표를 여러 번 판정했을 때 목표별 라벨이 모두 같았던 비율과, 흔들린 목표 목록."""
    if len(runs) < 2:
        return {"reps": len(runs), "same_label_rate": None, "unstable": []}
    unstable = []
    for k, base in enumerate(runs[0]):
        labels = [run[k]["label"] for run in runs]
        if len(set(labels)) > 1:
            unstable.append({"subject": base["subject"], "goal": base["goal"], "labels": labels})
    n = len(runs[0])
    return {"reps": len(runs), "same_label_rate": (n - len(unstable)) / n if n else None, "unstable": unstable}
