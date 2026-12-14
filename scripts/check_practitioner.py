"""현업 에이전트 점수가 믿을 만한지 확인: 같은 편성표를 여러 번 검토시켜 포트폴리오 경쟁력 점수가 흔들리는지 본다.

생성·학생 에이전트는 부르지 않고 현업 에이전트만 돌린다 (한 번에 약 $0.2~0.4). 실제 Claude를 부른다.

    .venv/bin/python scripts/check_practitioner.py --project p_cac6db8945 --version 3 \\
        --fixtures real_ktb_ai mention_only no_dl_ops --runs 3

--project의 조건(직무·대상·총시간)으로 검토한다. fixture는 data/eval/ai_engineer/fixtures/<이름>.json
(가져온 편성표처럼 퀴즈·숙련목표 칸이 없을 수 있어 imported로 점검한다. 총시간은 그 편성표 합계로 맞춘다).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "data" / "eval" / "ai_engineer" / "fixtures"


async def review_once(pipe, cur, cond, rules, imported: bool) -> dict:
    from app.core import agent_checks as ac

    report = ac.run_all(cur, cond, rules, imported=imported)
    pipe.inp.conditions = cond
    result, blocking, _feedback = await pipe._practitioner(cur, report)
    return {"verdicts": result.get("verdicts") or {}, "rejects": result.get("rejects"),
            "failed": sorted({i["criterion"] for i in result["issues"] if i["severity"] == "major"}),
            "advisory": sorted({i["criterion"] for i in result["issues"] if i["severity"] != "major"}),
            "summary": result["summary"][:200], "issues": [i["problem"][:140] for i in result["issues"]]}


async def main_async(a) -> None:
    os.environ["UCA_DB"] = a.db
    sys.path.insert(0, str(ROOT))
    from app.agents.agentic.pipeline import Pipeline
    from app.core.models import Curriculum
    from app.deps import store, workflow
    from app.llm import CallContext, ClaudeCLIProvider, Ledger
    from app.services.workflow import rules_of

    project = store.project(a.project)
    inp = workflow._agent_inputs(project)
    rules = rules_of(project)
    provider = ClaudeCLIProvider(ledger=Ledger(a.db))
    targets: list[tuple[str, Curriculum, bool]] = []
    if a.version:
        targets.append((f"생성 결과 v{a.version}", store.version(a.project, a.version).curriculum, False))
    for name in a.fixtures:
        d = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
        targets.append((name, Curriculum.model_validate(d.get("curriculum", d)), True))

    async def one(label, cur, imported, n):
        total = sum(s.hours.total for c in cur.courses for s in c.subjects)
        cond = inp.conditions.model_copy(update={"total_hours": int(total)}) if imported else inp.conditions
        pipe = Pipeline(provider, inp, lambda step: CallContext(project="practitioner-check", step=step), lambda _m: None)
        t = time.time()
        r = await review_once(pipe, cur, cond, rules, imported)
        r.update(target=label, run=n, seconds=round(time.time() - t))
        bad = [k for k, x in r["verdicts"].items() if x == "미충족"]
        print(f"  {label:18} #{n}  반려 {'O' if r['rejects'] else 'X'}  미충족 관점 {bad or '-'}  "
              f"필수 기준 미충족 {r['failed'] or '-'}  권장·근거 미확인 {r['advisory'] or '-'}  {r['seconds']}초", flush=True)
        return r

    jobs = [one(label, cur, imp, n) for label, cur, imp in targets for n in range(1, a.runs + 1)]
    results = await asyncio.gather(*jobs)
    print("\n== 요약 ==")
    for label, _cur, _imp in targets:
        rs = [r for r in results if r["target"] == label]
        crit = sorted({c for r in rs for c in r["failed"]})
        agree = {c: sum(c in r["failed"] for r in rs) for c in crit}      # 기준마다 몇 번 미충족으로 봤나 (일치도)
        print(f"  {label:18} 반려 {sum(bool(r['rejects']) for r in rs)}/{len(rs)}  "
              f"필수 기준 미충족 일치도 {', '.join(f'{c} {n}/{len(rs)}' for c, n in agree.items()) or '없음'}")
    if a.out:
        Path(a.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n전체 결과: {a.out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--project", required=True)
    ap.add_argument("--version", type=int)
    ap.add_argument("--fixtures", nargs="*", default=[])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
