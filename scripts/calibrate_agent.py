"""학습자 축 합격 기준(3.1) 재보정 실험 — 에이전트 파이프라인(학생 에이전트) 판.

scripts/calibrate.py(단발 호출 페르소나 평가)와 같은 방법을 학생 에이전트에 적용한다.
같은 평가 명단이 (a) 정상 편성표와 (b) 순서 결함 편성표를 각각 N회 수강하고, 판정과 같은 계산으로 점수를 낸다.
생성·검증 에이전트는 부르지 않는다. 실제 Claude를 부르므로 구독 사용량이 든다.

사용법: python scripts/calibrate_agent.py <DB 경로> <과정 id> <버전 번호> [반복 횟수=2] [결과 JSON 경로]
DB는 원장 기록이 쓰이므로 복사본을 넘기는 것을 권장한다.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agents.agentic.pipeline import AgentInputs, Pipeline
from app.core.models import Conditions, PersonaSpec
from app.core.verdict import DEFAULT_THRESHOLD, aggregate_learner, learner_avg, learner_weights
from app.llm import CallContext, ClaudeCLIProvider, Ledger
from app.services.workflow import base_roster, load_domain, rules_of
from app.store.db import Store

sys.path.insert(0, str(ROOT / "scripts"))
from calibrate import flawed  # 같은 결함(기초 교과를 맨 뒤로, 프로젝트를 앞으로)

U = {"상": 5, "중": 3, "하": 1}


async def students(pipe: Pipeline, cur, roster: list[PersonaSpec], runs: int, label: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {p.id: [] for p in roster}

    async def one(p: PersonaSpec, n: int):
        t = time.time()
        r = await pipe._student_run(cur, p, n)
        print(f"[{label}] {p.name} #{n} 끝 ({time.time() - t:.0f}초)", flush=True)
        out[p.id].append(r)

    await asyncio.gather(*(one(p, n) for n in range(1, runs + 1) for p in roster))
    return out


def summarize(roster, raw, weights) -> dict:
    res, detail = [], {}
    for p in roster:
        r = aggregate_learner(p.id, p.name, raw[p.id])
        valid = [x for x in raw[p.id] if x.get("finished") and not x.get("fidelity", {}).get("excluded")]
        ai = [statistics.mean(x["scores"].values()) for x in valid]
        jr = [statistics.mean(U[e["understanding"]] for e in x["journal"]) for x in valid if x["journal"]]
        detail[p.name] = {
            "점수": r.avg if r else None, "AI 부분": [round(a, 2) for a in ai], "일지 부분": [round(j, 2) for j in jr],
            "수료": r.completion if r else "판정 제외", "반복 차이": r.spread if r else None,
            "이해도 분포": [dict(sorted({k: sum(e["understanding"] == k for e in x["journal"]) for k in U}.items()))
                       for x in valid],
        }
        if r:
            res.append(r)
    return {"가중 평균": learner_avg(res, weights), "단순 평균": learner_avg(res),
            "수료 불가": [r.name for r in res if r.completion == "no"], "학생": detail}


def run(db: str, pid: str, no: int, runs: int) -> dict:
    store = Store(db)
    project = store.project(pid)
    v = store.version(pid, no)
    c = Conditions.model_validate(project["data"]["conditions"])
    # 예전 과정의 명단에는 에이전트용 칸(group·review_hours·knows)이 없어 기본값으로 채워진다.
    # 실험끼리 비교할 수 있게 같은 id의 현재 도메인 기본 페르소나를 쓴다.
    base = {p.id: p for p in base_roster(project["domain_id"])}
    roster = [base.get(p["id"]) or PersonaSpec.model_validate(p) for p in project["data"]["roster"]
              if p.get("status") == "active"]
    inp = AgentInputs(conditions=c, rules=rules_of(project), roster=roster,
                      threshold=project["data"].get("threshold", DEFAULT_THRESHOLD),
                      domain=load_domain(project["domain_id"]))
    prov = ClaudeCLIProvider(ledger=Ledger(db))
    weights = learner_weights({p.id: p.group for p in roster}, c.non_major_ratio)
    out = {"과정": project["title"], "버전": no, "반복": runs, "가중치": {p.name: round(weights[p.id], 3) for p in roster}}
    for label, cur in (("정상", v.curriculum), ("순서 결함", flawed(v.curriculum))):
        pipe = Pipeline(prov, inp, lambda step, lb=label: CallContext(project=pid, step=step, run_id=f"calib-agent-{lb}"),
                        lambda m: None)
        raw = asyncio.run(students(pipe, cur, roster, runs, label))
        out[label] = summarize(roster, raw, weights)
    g, b = out["정상"]["가중 평균"], out["순서 결함"]["가중 평균"]
    out["기준 후보(가중 평균 중간값)"] = round((g + b) / 2, 2)
    out["차이"] = round(g - b, 3)
    return out


if __name__ == "__main__":
    a = sys.argv
    result = run(a[1], a[2], int(a[3]), int(a[4]) if len(a) > 4 else 2)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    print(text)
    if len(a) > 5:
        Path(a[5]).write_text(text, encoding="utf-8")
