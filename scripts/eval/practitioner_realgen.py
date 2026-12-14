"""실제 생성 에이전트가 만든 첫 생성본(반려·수정 전)을 모은다 — 현업 에이전트를 사람 정답과 비교하기 위한 평가 데이터.

과정 조건을 여러 가지로 바꿔 생성 에이전트만 돌리고(학생·현업 검토 없음), 첫 생성본을 그대로 저장한다.
정답은 사람이 따로 매기고, 현업 에이전트 판정은 정답을 다 매긴 뒤에 돌린다.

    UCA_MARKET_INCLUDE_CURRENT=1 .venv/bin/python scripts/eval/practitioner_realgen.py --project p_cac6db8945 \\
        --out data/eval/practitioner/realgen_v1 [--only g01,g02] [--concurrency 4]

실제 Claude를 부른다 (생성 1개에 수 분, 약 $1).
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

NO_SEL = dict(selection="", entry_knowledge=[])
VARIANTS = {  # id: (설명, 과정 조건 변경)
    "g01": ("기본 과정 그대로 (비전공 10%)", {}),
    "g02": ("비전공 70%, 선발 없음", dict(NO_SEL, non_major_ratio=70)),
    "g03": ("비전공 50%, 코딩 테스트로 Python 확인", dict(non_major_ratio=50, selection="코딩 테스트로 Python 기초를 확인한다", entry_knowledge=["Python"])),
    "g04": ("실무 프로젝트 중심 단기, Python·ML 기초 선발", dict(non_major_ratio=0, selection="선발 과제로 Python과 머신러닝 기초를 확인한다",
                                               entry_knowledge=["Python", "머신러닝 기초"], design_intent="기초 교과 없이 실무 프로젝트 중심으로 짠다.")),
    "g05": ("480시간·4개월, 비전공 30%", dict(total_hours=480, months=4.0, non_major_ratio=30)),
    "g06": ("480시간·4개월, 비전공 80%", dict(NO_SEL, total_hours=480, months=4.0, non_major_ratio=80)),
    "g07": ("생성형 AI·LLM 서비스 중심", dict(design_intent="생성형 AI와 LLM 서비스 개발을 중심으로 짠다.")),
    "g08": ("컴퓨터 비전·제조 현장 중심", dict(design_intent="컴퓨터 비전과 제조 현장 문제를 중심으로 짠다.")),
    "g09": ("추천·데이터 중심", dict(design_intent="추천 시스템과 데이터 분석을 중심으로 짠다.")),
    "g10": ("MLOps·모델 운영 중심, 비전공 20%", dict(non_major_ratio=20, design_intent="모델 배포와 운영(MLOps)을 중심으로 짠다.")),
    "g11": ("개발자 경력 전환자 대상", dict(non_major_ratio=0, target="개발 경력 2년 이하 직무 전환자", selection="개발 경력 확인",
                                       entry_knowledge=["Python", "Git"])),
    "g12": ("비전공 100% 인문계 졸업생", dict(NO_SEL, non_major_ratio=100, target="인문계 대학 졸업 미취업 청년")),
    "g13": ("LLM 에이전트 서비스, 비전공 40%", dict(non_major_ratio=40, design_intent="LLM 에이전트 서비스를 만드는 실무 역량을 중심으로 짠다.")),
    "g14": ("프로젝트 비중 50% 이상", dict(min_project_ratio=0.5)),
    "g15": ("공공·민원 데이터 중심, 비전공 40%", dict(non_major_ratio=40, design_intent="공공데이터와 민원 데이터를 다루는 AI 서비스를 중심으로 짠다.")),
    "g16": ("온디바이스·경량화, 딥러닝 기초 선발", dict(non_major_ratio=10, selection="사전 과정으로 Python과 딥러닝 기초를 이수한다",
                                           entry_knowledge=["Python", "딥러닝 기초"], design_intent="온디바이스 AI와 모델 경량화를 중심으로 짠다.")),
}


async def generate_once(pipe, inp) -> dict:
    """Pipeline.generate의 ① 생성 에이전트 첫 세션만 (검증·반려 없음)."""
    from app.agents.agentic.generator import GeneratorToolbox
    from app.agents.agentic.pipeline import GEN_MAX_TURNS
    from app.agents.agentic.runtime import open_session
    from app.agents.design import _prompt

    gen = GeneratorToolbox(inp.conditions, inp.rules, notice_summary=inp.notice_summary, criteria=inp.criteria,
                           domain=inp.domain, articles=inp.articles, announcement=inp.announcement, parent=None,
                           feedback=[], locks=[], must_fix={}, market=inp.market, roster=())
    rec = pipe._recorder("생성 에이전트", pipe.tracer, "① 생성 에이전트")
    async with open_session(pipe.provider, gen, rec, pipe.ctx("agent:generator"), system=_prompt("generator_agent"),
                            tier="default", max_turns=GEN_MAX_TURNS, policy=None) as s:
        await s.send(pipe._kickoff(gen))
        rec.close({"finished": gen.finished, "stop_reason": s.stop_reason})
    return {"finished": gen.finished, "stop_reason": s.stop_reason, "cur": gen.cur, "report": gen.report()}


async def main_async(a) -> None:
    os.environ["UCA_DB"] = a.db
    from app.agents.agentic.pipeline import Pipeline
    from app.deps import store, workflow
    from app.llm import CallContext, ClaudeCLIProvider, Ledger

    project = store.project(a.project)
    base = workflow._agent_inputs(project)
    if not base.market.get("available"):
        print("채용 시장 자료가 비어 있어요:", base.market.get("message"))
    provider = ClaudeCLIProvider(ledger=Ledger(a.db))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = [x for x in VARIANTS if not a.only or x in a.only.split(",")]
    sem = asyncio.Semaphore(a.concurrency)

    async def one(vid):
        desc, change = VARIANTS[vid]
        inp = dataclasses.replace(base, conditions=base.conditions.model_copy(update=change))
        pipe = Pipeline(provider, inp, lambda step: CallContext(project="practitioner-realgen", step=step), lambda _m: None)
        async with sem:
            t = time.time()
            print(f"{vid} 시작: {desc}", flush=True)
            try:
                r = await generate_once(pipe, inp)
            except Exception as e:                               # 하나가 실패해도 나머지는 계속
                print(f"{vid} 실패: {e!r}", flush=True)
                return
        rep = r["report"]
        (out / f"{vid}.json").write_text(json.dumps({
            "id": vid, "description": desc, "conditions": inp.conditions.model_dump(mode="json"),
            "finished": r["finished"], "stop_reason": r["stop_reason"], "seconds": round(time.time() - t),
            "code_fail_count": rep.get("fail_count"), "curriculum": r["cur"].model_dump(mode="json")},
            ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{vid} 끝: 완료 {r['finished']} · 코드 FAIL {rep.get('fail_count')} · {round(time.time() - t)}초", flush=True)

    await asyncio.gather(*(one(v) for v in ids))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--project", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--concurrency", type=int, default=4)
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
