"""생성 에이전트 메타몰픽 평가 — 입력을 바꿨을 때 커리큘럼이 기대한 방향으로 바뀌는지(또는 그대로인지) 본다.

설계: Obsidian '생성 agent 평가지표' 2차 설계.
  - 평가 대상: 교과목 편성, 교과목별 학습 목표 (LLM judge, 0~4점) / 시간 분배 (코드)
  - 신뢰성: judge 반복(--judge-reps)과 생성 반복(--gen-reps)으로 평균·표준편차·통과 일치율
자료: data/eval/generator_metamorphic/ (scenarios.json, relations.json, judge_system.md, judge_request.md)

    # 무엇을 몇 번 부를지와 예상 비용만 보기 (호출 없음)
    .venv/bin/python scripts/eval/generator_metamorphic.py --plan
    # 비용 없이 배관만 시험 (시연용 가짜 생성·가짜 judge)
    .venv/bin/python scripts/eval/generator_metamorphic.py --dry-run --out <폴더>
    # 실제 실행 (기본: first_run 시나리오, 생성 1회, judge 3회)
    .venv/bin/python scripts/eval/generator_metamorphic.py --project p_cac6db8945 [--only S1,S3B-1] [--gen-reps 3]

생성은 생성 에이전트 첫 세션만 돈다 (학생·현업 검토와 반려 수정 없음). 같은 입력의 생성본은 시나리오끼리 함께 쓴다.
중간에 멈춰도 다시 실행하면 이미 만든 생성본·judge 결과는 건너뛴다 (--out 폴더 기준).
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import os
import statistics
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.eval.metamorphic import (
    COND_FIELDS,
    DATA,
    PASS_SCORE,
    Judgement,
    build_input,
    field_diff,
    input_key,
    judge,
    load,
    relations_text,
    request_text,
    score_run,
    stability,
)

GEN_COST, JUDGE_COST = 1.0, 0.1          # 예상 비용(USD): 생성 1회, judge 1회 (Opus 기준 대략)


# ── 생성 ─────────────────────────────────────────────────────

async def generate(provider, base_inp, d: dict, db: str, dry: bool) -> dict:
    from app.agents.agentic import policies as pol
    from app.agents.agentic.generator import GeneratorToolbox
    from app.agents.agentic.pipeline import GEN_MAX_TURNS, Pipeline
    from app.agents.agentic.runtime import open_session
    from app.agents.design import _prompt
    from app.core.models import Conditions
    from app.llm import CallContext
    from app.market.trend import market_trend
    from app.services.workflow import load_domain

    cond = Conditions(**{k: d[k] for k in COND_FIELDS if k in d})
    market = {"available": False, "message": "시험 실행"} if dry else market_trend(db, d["domain"])
    inp = dataclasses.replace(base_inp, conditions=cond, domain=load_domain(d["domain"]), market=market)
    pipe = Pipeline(provider, inp, lambda step: CallContext(project="generator-metamorphic", step=step), lambda _m: None)
    gen = GeneratorToolbox(inp.conditions, inp.rules, notice_summary=inp.notice_summary, criteria=inp.criteria,
                           domain=inp.domain, articles=inp.articles, announcement=inp.announcement, parent=None,
                           feedback=[], locks=[], must_fix={}, market=inp.market, roster=())
    rec = pipe._recorder("생성 에이전트", pipe.tracer, "① 생성 에이전트")
    async with open_session(provider, gen, rec, pipe.ctx("agent:generator"), system=_prompt("generator_agent"),
                            tier="generator", max_turns=GEN_MAX_TURNS, policy=pol.generator_policy(gen) if dry else None) as s:
        await s.send(pipe._kickoff(gen))
    return {"finished": gen.finished, "stop_reason": s.stop_reason, "code_fail_count": gen.report().get("fail_count"),
            "curriculum": gen.cur.model_dump(mode="json")}


# ── judge ────────────────────────────────────────────────────

def fake_judge(_step, _system, user):
    """--dry-run 전용: 교과목 이름만 읽어 정해진 점수를 돌려준다."""
    def names(block):
        return [ln.split(". ", 1)[1].rsplit(" [", 1)[0] for ln in block.splitlines() if ln[:1].isdigit() and ". " in ln]
    src = user.split("[원본 커리큘럼]")[1].split("[변형 커리큘럼]")[0]
    fu = user.split("[변형 커리큘럼]")[1]

    def roles(ns):
        return [{"name": n, "role": "프로젝트" if "프로젝트" in n else ("기초" if i == 0 else "핵심")} for i, n in enumerate(ns)]
    na = {"applicable": False, "score": None, "reason": "시험 실행"}
    return {"subject_composition": {"score": 3, "reason": "시험 실행"}, "learning_goals": {"score": 3, "reason": "시험 실행"},
            "source_intent": na, "followup_intent": na,
            "subject_roles": {"source": roles(names(src)), "followup": roles(names(fu))}}


# ── 실행 ─────────────────────────────────────────────────────

def select(sc: dict, only: str, all_: bool) -> list[dict]:
    if only:
        want = only.split(",")
        found = [s for s in sc["scenarios"] if s["id"] in want]
        missing = set(want) - {s["id"] for s in found}
        if missing:
            sys.exit(f"없는 시나리오: {sorted(missing)}")
        return found
    return sc["scenarios"] if all_ else [s for s in sc["scenarios"] if s.get("first_run")]


def jobs_of(sc: dict, chosen: list[dict], gen_reps: int) -> tuple[dict, list[dict]]:
    """생성할 (입력, 반복) 목록과 시나리오별 짝. 원본과 변형이 같은 입력이면(R0) 변형은 다른 반복 번호를 쓴다."""
    gens: dict[str, dict] = {}
    pairs = []
    for s in chosen:
        src, fu = build_input(sc["base"], s["source"]), build_input(sc["base"], s["followup"])
        ks, kf = input_key(src), input_key(fu)
        for r in range(gen_reps):
            rf = r + gen_reps if ks == kf else r
            gens[f"{ks}_r{r}"], gens[f"{kf}_r{rf}"] = src, fu
            pairs.append({"scenario": s, "rep": r, "src_in": src, "fu_in": fu, "src_gen": f"{ks}_r{r}", "fu_gen": f"{kf}_r{rf}"})
    return gens, pairs


def _curriculum_of(path: str) -> dict:
    """Postman으로 받은 버전 응답(GET /api/projects/{pid}/versions/{no}) 또는 curriculum JSON 그대로."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return d.get("curriculum", d)


def import_pair(a, sc: dict, chosen: list[dict], out: Path) -> tuple[dict, list[dict]]:
    """judge 반복 안정성: 직접 만든 편성표 한 쌍을 생성 없이 judge만 반복한다. 기대 관계·입력 변화는 --only 시나리오에서."""
    if not (a.source and a.followup) or len(chosen) != 1 or not a.only:
        sys.exit("--source와 --followup을 함께 주고, --only로 시나리오 하나를 고르세요 (예: --only S4-1)")
    s = chosen[0]
    src_in, fu_in = build_input(sc["base"], s["source"]), build_input(sc["base"], s["followup"])
    if a.plan:                                   # --plan은 아무 파일도 쓰지 않는다
        return {}, [{"scenario": s, "rep": 0}]
    (out / "gen").mkdir(parents=True, exist_ok=True)
    for key, path, inp in (("import_source", a.source, src_in), ("import_followup", a.followup, fu_in)):
        (out / "gen" / f"{key}.json").write_text(json.dumps({"key": key, "file": str(path), "input": inp,
                                                             "curriculum": _curriculum_of(path)},
                                                            ensure_ascii=False, indent=1), encoding="utf-8")
    return {}, [{"scenario": s, "rep": 0, "src_in": src_in, "fu_in": fu_in, "src_gen": "import_source", "fu_gen": "import_followup"}]


async def main_async(a) -> None:
    sc, rel, system, request = load()
    chosen = select(sc, a.only, a.all)
    out = Path(a.out)
    if a.source or a.followup:
        gens, pairs = import_pair(a, sc, chosen, out)
    else:
        gens, pairs = jobs_of(sc, chosen, a.gen_reps)
    n_judge = len(pairs) * a.judge_reps
    todo_gen = [k for k in gens if not (out / "gen" / f"{k}.json").exists()]
    print(f"시나리오 {len(chosen)}개: {', '.join(s['id'] for s in chosen)}")
    print(f"생성 {len(gens)}회 (남은 것 {len(todo_gen)}) · judge {n_judge}회 · 생성 반복 {a.gen_reps} · judge 반복 {a.judge_reps}")
    if not a.dry_run:
        print(f"예상 비용 약 ${len(todo_gen) * GEN_COST + n_judge * JUDGE_COST:.1f} (생성 ${GEN_COST:g}/회, judge ${JUDGE_COST:g}/회 가정)")
    if a.plan:
        return

    os.environ["UCA_DB"] = a.db
    from app.deps import store, workflow
    from app.llm import CallContext, ClaudeCLIProvider, Ledger, MockProvider

    if a.dry_run:
        provider = MockProvider(responses={"judge": fake_judge})
        from app.agents.agentic.pipeline import AgentInputs
        from app.demo import demo_conditions
        base_inp = AgentInputs(conditions=demo_conditions(), rules=[], roster=[], threshold=3.0)
    else:
        provider = ClaudeCLIProvider(ledger=Ledger(a.db))
        base_inp = workflow._agent_inputs(store.project(a.project))
    (out / "gen").mkdir(parents=True, exist_ok=True)
    (out / "judge").mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps({"date": date.today().isoformat(), "project": a.project, "dry_run": a.dry_run,
                                                 "scenarios": [s["id"] for s in chosen], "gen_reps": a.gen_reps,
                                                 "judge_reps": a.judge_reps, "judge_tier": a.judge_tier},
                                                ensure_ascii=False, indent=1), encoding="utf-8")

    sem = asyncio.Semaphore(a.concurrency)

    async def gen_one(key):
        path = out / "gen" / f"{key}.json"
        if path.exists():
            return
        async with sem:
            t = time.time()
            print(f"생성 시작 {key}", flush=True)
            try:
                r = await generate(provider, base_inp, gens[key], a.db, a.dry_run)
            except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 계속
                print(f"생성 실패 {key}: {e!r}", flush=True)
                return
        r = {"key": key, "input": gens[key], "seconds": round(time.time() - t), **r}
        path.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"생성 끝 {key}: 완료 {r['finished']} · 코드 FAIL {r['code_fail_count']} · {r['seconds']}초", flush=True)

    await asyncio.gather(*(gen_one(k) for k in gens))

    async def judge_one(p, j):
        s = p["scenario"]
        path = out / "judge" / f"{s['id']}_g{p['rep']}_j{j}.json"
        if path.exists():
            return
        gs, gf = out / "gen" / f"{p['src_gen']}.json", out / "gen" / f"{p['fu_gen']}.json"
        if not (gs.exists() and gf.exists()):
            print(f"judge 건너뜀 {s['id']} g{p['rep']}: 생성본 없음", flush=True)
            return
        src_cur = json.loads(gs.read_text(encoding="utf-8"))["curriculum"]
        fu_cur = json.loads(gf.read_text(encoding="utf-8"))["curriculum"]
        changed, fixed = field_diff(p["src_in"], p["fu_in"])
        user = request_text(request, f"{s['id']} {s['name']}", relations_text(rel, s["relations"]), changed, fixed,
                            src_cur, fu_cur)
        async with sem:
            try:
                res = await asyncio.to_thread(judge, provider, system, user, a.judge_tier,
                                              CallContext(project="generator-metamorphic", step="judge"))
            except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 계속
                print(f"judge 실패 {s['id']} g{p['rep']} j{j}: {e!r}", flush=True)
                return
        path.write_text(json.dumps({"scenario": s["id"], "gen_rep": p["rep"], "judge_rep": j, "src_gen": p["src_gen"],
                                    "fu_gen": p["fu_gen"], "judgement": res.model_dump(mode="json")},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"judge 끝 {s['id']} g{p['rep']} j{j}: 편성 {res.subject_composition.score} · 목표 {res.learning_goals.score}", flush=True)

    await asyncio.gather(*(judge_one(p, j) for p in pairs for j in range(a.judge_reps)))
    report(out, pairs, a.judge_reps)


# ── 보고서 ───────────────────────────────────────────────────

def report(out: Path, pairs: list[dict], judge_reps: int) -> None:
    rows, lines = [], ["# 생성 에이전트 메타몰픽 평가 결과", "",
                       f"통과 = judge 두 항목 모두 {PASS_SCORE}점 이상 + 코드 검사 모두 통과. 점수는 0~4.", ""]
    for p in pairs:
        s = p["scenario"]
        gs, gf = out / "gen" / f"{p['src_gen']}.json", out / "gen" / f"{p['fu_gen']}.json"
        js = [json.loads(f.read_text(encoding="utf-8")) for j in range(judge_reps)
              if (f := out / "judge" / f"{s['id']}_g{p['rep']}_j{j}.json").exists()]
        if not js or not (gs.exists() and gf.exists()):
            rows.append({"scenario": s["id"], "gen_rep": p["rep"], "missing": True})
            continue
        src_cur = json.loads(gs.read_text(encoding="utf-8"))["curriculum"]
        fu_cur = json.loads(gf.read_text(encoding="utf-8"))["curriculum"]
        runs = [score_run(Judgement.model_validate(jd["judgement"]), s["code_checks"], p["src_in"], p["fu_in"], src_cur, fu_cur)
                for jd in js]
        rows.append({"scenario": s["id"], "name": s["name"], "gen_rep": p["rep"], **stability(runs), "runs": runs})

    lines += ["## 시나리오별 (생성 반복 평균)", "",
              "| 시나리오 | 이름 | 생성 수 | 편성 평균 | 목표 평균 | 생성 간 편성 SD | 통과율 |", "|---|---|---:|---:|---:|---:|---:|"]
    by_sc: dict[str, list[dict]] = {}
    for r in rows:
        if not r.get("missing"):
            by_sc.setdefault(r["scenario"], []).append(r)
    for sid, rs in by_sc.items():
        cm = [r["comp_mean"] for r in rs]
        lines.append(f"| {sid} | {rs[0]['name']} | {len(rs)} | {statistics.mean(cm):.2f} | "
                     f"{statistics.mean(r['goals_mean'] for r in rs):.2f} | {(statistics.pstdev(cm) if len(cm) > 1 else 0.0):.2f} | "
                     f"{statistics.mean(r['pass_rate'] for r in rs):.0%} |")
    lines += ["", "## judge 반복 안정성 (생성본 쌍마다)", "",
              "| 시나리오 | 생성 | judge 수 | 편성 SD | 편성 최대-최소 | 목표 SD | 목표 최대-최소 | 통과 판정 일치율 |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        if r.get("missing"):
            lines.append(f"| {r['scenario']} | {r['gen_rep']} | 결과 없음 | | | | | |")
            continue
        lines.append(f"| {r['scenario']} | {r['gen_rep']} | {r['judge_n']} | {r['comp_sd']:.2f} | {r['comp_range']} | "
                     f"{r['goals_sd']:.2f} | {r['goals_range']} | {r['pass_agreement']:.0%} |")
    lines += ["", "## 상세", ""]
    for r in rows:
        if r.get("missing"):
            continue
        first = r["runs"][0]
        lines += [f"### {r['scenario']} {r['name']} (생성 {r['gen_rep']})", "",
                  f"- judge 점수: 편성 {[x['comp'] for x in r['runs']]} · 목표 {[x['goals'] for x in r['runs']]}",
                  f"- 교과목 수: {first['src_stats']['subjects']} → {first['fu_stats']['subjects']}"]
        lines += [f"- 코드 `{c['check']}`: {'통과' if c['pass'] else '실패'} — {c['value']}" for c in first["checks"]]
        lines += [f"- 편성 근거(judge 1): {first['comp_reason']}", f"- 목표 근거(judge 1): {first['goals_reason']}", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    (out / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"보고서: {out / 'report.md'}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--project", default="p_cac6db8945", help="규정·공고·규정 조문을 가져올 과정 (과정 조건은 시나리오가 정함)")
    ap.add_argument("--out", default=str(DATA / "runs" / date.today().isoformat()))
    ap.add_argument("--only", default="", help="시나리오 id (쉼표). 없으면 first_run 시나리오")
    ap.add_argument("--all", action="store_true", help="모든 시나리오")
    ap.add_argument("--gen-reps", type=int, default=1)
    ap.add_argument("--judge-reps", type=int, default=3)
    ap.add_argument("--judge-tier", default="complex", choices=["quick", "default", "complex"], help="complex = Opus")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--source", default="", help="judge만: 원본 편성표 JSON (버전 응답 그대로 저장한 파일)")
    ap.add_argument("--followup", default="", help="judge만: 변형 편성표 JSON")
    ap.add_argument("--plan", action="store_true", help="호출 없이 횟수·예상 비용만")
    ap.add_argument("--dry-run", action="store_true", help="시연용 가짜 생성·가짜 judge로 배관만 시험 (비용 없음)")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
