"""사용자가 만든 평가셋 v3 (user_v3_inputs.json, 32사례)를 편성표로 옮긴다. 문구를 더하지 않고 칸을 그대로 넣는다.

- 교과명→name, 실습시간→practice(이론 0), 학습내용→topics(원문 한 줄), 새로배우는것→concepts_taught, 제출물→deliverable.
- 마지막 교과(팀 프로젝트)는 project 시간으로 두고, 프로젝트산출물을 공통 산출물로 넣는다.
- 입과조건→selection. 과정명→course_name. 데이터에 없는 목표·숙련목표·루브릭·마일스톤은 비워 둔다(imported=True로 N/A 처리).
- 총 시간은 교과 시간 합(240 또는 216)으로 두고, 주 40시간으로 계산한다.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from app.core.models import Course, Curriculum, HourSplit, ProjectPlan, Subject

INPUTS = Path(__file__).resolve().parents[2] / "data" / "eval" / "practitioner" / "user_v3_inputs.json"
WEEK = 40


def build(case: dict) -> tuple[Curriculum, dict]:
    rows = case["편성표"]
    subs, t = [], 0.0
    for i, r in enumerate(rows, 1):
        h = r["실습시간"]
        cap = i == len(rows)
        s = Subject(id=f"S{i:02d}", name=r["교과명"], track="capstone" if cap else "track",
                    hours=HourSplit(project=h, onsite=h) if cap else HourSplit(practice=h, onsite=h),
                    topics=[r["학습내용"]], concepts_taught=list(r["새로배우는것"]), deliverable=r["제출물"],
                    week_start=int(t // WEEK) + 1, week_end=int((t + h - 0.01) // WEEK) + 1)
        if cap:
            s.project_plan = ProjectPlan(deliverables=[r["프로젝트산출물"]])
        t += h
        subs.append(s)
    cur = Curriculum(title=case["과정명"], courses=[Course(name=case["과정명"], subjects=subs)])
    total = int(t)
    cond = dict(course_name=case["과정명"], target_job=case["목표직무"], total_hours=total, months=round(total / 160, 2),
                selection=rows[0]["입과조건"], entry_knowledge=[], target="", design_intent="", purpose="", track="")
    return cur, cond


def build_v3_cases() -> list[dict]:
    d = json.loads(INPUTS.read_text(encoding="utf-8"))
    out = []
    for c in d["cases"]:
        assert len({r["입과조건"] for r in c["편성표"]}) == 1, c["id"]
        cur, cond = build(c)
        out.append({"id": c["id"], "kind": "블라인드", "criterion": None, "expected": None, "imported": True, "cur": cur, "cond": cond})
    return out
