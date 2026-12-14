"""터미널에서 생성 한 번 돌리고 결과를 터미널로 받는다. 화면의 '생성' 버튼과 같은 코드(workflow.start_generation)를 부른다.

실제 Claude를 부른다 (생성 한 번에 약 $1~2, 15~20분). 과정은 3단계 조건까지 저장돼 있어야 한다.

    .venv/bin/python scripts/run_generation.py                          # 생성할 수 있는 과정 목록
    .venv/bin/python scripts/run_generation.py p_cac6db8945             # 그 과정으로 생성
    .venv/bin/python scripts/run_generation.py p_cac6db8945 --market-current   # 이번 달 공고도 채용 시장 자료로 (시험용)
    .venv/bin/python scripts/run_generation.py p_cac6db8945 --db /tmp/copy.db  # 다른 DB (복사본 권장)

--market-current: 채용 시장 자료는 원래 이번 달 1일 이전 공고만 쓴다(이번 달 공고는 직무 적합도 채점용).
  공고를 이번 달에 처음 모았다면 자료가 비어서, 시험할 때만 이 옵션으로 포함한다. 그동안 직무 적합도 점수는 믿지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?")
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--market-current", action="store_true")
    ap.add_argument("--json", help="결과 버전을 JSON 파일로도 저장")
    a = ap.parse_args()
    os.environ["UCA_DB"] = a.db                       # app.config가 import될 때 읽으므로 먼저 둔다
    if a.market_current:
        os.environ["UCA_MARKET_INCLUDE_CURRENT"] = "1"
    sys.path.insert(0, str(ROOT))

    from app.deps import store, workflow
    from app.market.trend import market_trend

    if not a.project:
        print("생성할 수 있는 과정 (3단계 조건 저장 이후):")
        for p in store.projects("live"):
            if p["status"] in ("conditions_set", "in_review", "approved"):
                print(f"  {p['id']}  {p['domain_id']:12} {p['title']}")
        return

    project = store.project(a.project)
    print(f"과정: {project['title']} · 직무 {project['domain_id']} · 파이프라인 {workflow.pipeline_of(project)}")
    m = market_trend(str(store.path), project["domain_id"])
    print("채용 시장 자료:", f"공고 {m['postings']}건 · 회사 {m['companies']}곳 ({m['period']})" if m.get("available") else m["message"])

    job = workflow.start_generation(a.project)
    jid, last, t0 = job["id"], None, time.time()
    print(f"작업 {jid} 시작\n")
    while True:
        j = store.job(jid)
        if j["progress"] != last:
            last = j["progress"]
            print(f"  [{int(time.time() - t0) // 60:02d}:{int(time.time() - t0) % 60:02d}] {last}", flush=True)
        if j["status"] in ("done", "failed", "stopped"):
            break
        time.sleep(3)
    print(f"\n상태: {j['status']}  {j.get('error') or ''}  ({(time.time() - t0) / 60:.1f}분)")
    if j["status"] != "done":
        return
    report(store.version(a.project, j["result"]["version"]), a.json)


def report(v, json_path: str | None) -> None:
    cur = v.curriculum
    print(f"\n===== 버전 {v.no} =====")
    if v.verdict:
        print(f"판정: {'통과' if v.verdict.passed else '미통과'}")
    if cur.plan:
        print(f"\n[설계 방향] {cur.plan.intent_summary}")
        for g in cur.plan.learning_goals:
            print(f"  - {g}")
    if cur.plan and cur.plan.trend_decisions:
        print("\n[채용 시장 동향 → 결정]")
        for d in cur.plan.trend_decisions:
            where = f" → {', '.join(d['subject_ids'])} ('{d.get('written_as') or d['item']}')" if d["decision"] != "반영 안 함" else ""
            print(f"  {d['decision']:6} {d['item']}{where}: {d['reason']}")
    print("\n[교과]")
    for s in cur.courses[0].subjects:
        print(f"  {s.id} {s.week_start}~{s.week_end}주 {s.hours.total:>5g}h  [{s.track}] {s.name}")
    for s in cur.courses[0].subjects:
        if s.project_plan:
            print(f"\n[팀 프로젝트: {s.name}] 공통 산출물")
            for d in s.project_plan.deliverables:
                print(f"  - {d}")
    calls = Counter(step.get("tool") for step in (v.agent_trace or []) if step.get("agent") == "생성 에이전트")
    print(f"\n[생성 에이전트가 채용 시장 자료를 봤나] get_market_trend {calls.get('get_market_trend', 0)}회 호출")
    for r in v.rejections or []:
        reasons = r.get("reasons") if isinstance(r, dict) else None
        if reasons:
            print(f"\n[반려 사유] {len(reasons)}개")
            for x in reasons[:8]:
                print(f"  - {str(x)[:160]}")
            print(f"[반드시 고칠 교과] {', '.join(f'{k}({w})' for k, w in (r.get('must_fix') or {}).items()) or '없음'}")
            outside = r.get("outside_edits") or []
            print(f"[반드시 고칠 교과 밖에서 고친 것] {len(outside)}개")
            for e in outside:
                print(f"  - {e['subject_id']} {e['name']} ({', '.join(e['fields'])}): {e['reason']}")
    if json_path:
        Path(json_path).write_text(json.dumps(v.model_dump(mode="json"), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n전체 결과: {json_path}")


if __name__ == "__main__":
    main()
