"""3.1 합격 기준 재보정 실험 (설계서 Phase 1 끝 조건, 팀원 A 2026-10-26 방법 이식).

같은 평가 명단이 (a) 정상 편성표와 (b) 순서 결함 편성표(기초 교과를 프로젝트 뒤로 보냄)를 각각 N회 평가한다.
두 평균의 중간값이 '정상과 결함을 가르는 기준' 후보다. 실제 Claude를 부르므로 구독 사용량이 든다.

사용법: python scripts/calibrate.py <DB 경로> <과정 id> [버전 번호] [반복 횟수]
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agents.design import evaluate_roster
from app.core.models import Conditions, PersonaSpec
from app.core.verdict import aggregate_persona
from app.llm import CallContext, ClaudeCLIProvider, Ledger
from app.store.db import Store


def flawed(cur):
    """선수지식 순서 결함: 기초(common) 교과를 맨 뒤로, 프로젝트를 앞으로. 시간·주차 용량은 그대로."""
    c = cur.model_copy(deep=True)
    course = c.courses[0]
    subs = sorted(course.subjects, key=lambda s: {"capstone": 0, "track": 1, "common": 2}[s.track])
    week = 1
    for s in subs:
        span = (s.week_end or 1) - (s.week_start or 1)
        s.week_start, s.week_end = week, week + span
        week += span + 1
    course.subjects = subs
    return c


def run(db: str, pid: str, no: int, runs: int) -> dict:
    store = Store(db)
    project = store.project(pid)
    v = store.version(pid, no)
    c = Conditions.model_validate(project["data"]["conditions"])
    roster = [PersonaSpec.model_validate(p) for p in project["data"]["roster"] if p.get("status") == "active"]
    ledger = Ledger(db)
    prov = ClaudeCLIProvider(ledger=ledger)
    out = {}
    for label, cur in (("정상", v.curriculum), ("순서 결함", flawed(v.curriculum))):
        raw = evaluate_roster(prov, cur, roster, c, runs, CallContext(project=pid, step="calib", run_id=f"calib-{label}"),
                              lambda m, lb=label: print(lb, m, flush=True))
        res = [aggregate_persona(p.id, p.name, raw[p.id]) for p in roster]
        out[label] = {"avg": round(statistics.mean(r.avg for r in res), 3),
                      "personas": {r.name: {"avg": r.avg, "spread": r.spread, "completion": r.completion} for r in res}}
    out["기준 후보(중간값)"] = round((out["정상"]["avg"] + out["순서 결함"]["avg"]) / 2, 2)
    out["차이"] = round(out["정상"]["avg"] - out["순서 결함"]["avg"], 3)
    calls = [x for x in ledger.calls(pid) if (x["run_id"] or "").startswith("calib-")]
    out["호출"] = len(calls)
    out["환산 비용"] = round(sum(x["cost_usd"] for x in calls), 3)
    return out


if __name__ == "__main__":
    a = sys.argv
    print(json.dumps(run(a[1], a[2], int(a[3]) if len(a) > 3 else 1, int(a[4]) if len(a) > 4 else 3),
                     ensure_ascii=False, indent=1))
