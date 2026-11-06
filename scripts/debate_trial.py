"""§4.3 d3 토론 1건 완주 실험 (Phase 2 끝 조건). 실제 Claude 호출. 흐름은 workflow.start_debate와 같다."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agents.debate_agents import dump, moderate, speak
from app.core.debate import MAX_ROUNDS, MIN_ROUNDS, add_comment, apply_flags, close, consensus, new_thread
from app.llm import CallContext, ClaudeCLIProvider, Ledger

ISSUE = {"id": "trial", "subject": "C# 프로그래밍과 자료구조 기초", "trigger": "direction"}
POOL = [
    "C# 프로그래밍과 자료구조 기초: 3~5주차, 이론 40 · 실습 80 · 프로젝트 0시간",
    "C# 기초의 진도가 비전공자에게 빠르다 (완전 비전공자, 타 전공 + 코딩 입문)",
    "C# 기초 실습을 8시간 늘리고 AI 코딩 보조 이론에서 8시간을 가져온다",
    "C# 기초가 전공자에게는 길어 지루하다 (컴퓨터공학 전공자)",
    "C# 기초 이론을 8시간 줄이고 Unity 엔진 실습에 배정한다",
    "규정: 총 훈련시간 920시간 유지, 프로젝트 비율 30% 이상",
]
PEOPLE = [
    {"id": "nonmajor", "name": "완전 비전공자", "profile": "인문계 졸업, 코딩 경험 없음. 게임 회사 취업 목표.", "side": "늘리기·앞당기기"},
    {"id": "beginner", "name": "타 전공 + 코딩 입문", "profile": "경영학 전공, Python 조금. 개발자로 전환.", "side": "늘리기·앞당기기"},
    {"id": "csmajor", "name": "컴퓨터공학 전공자", "profile": "자료구조·C 기초 탄탄, 게임 엔진은 처음.", "side": "줄이기·미루기"},
]


def main(db: str) -> None:
    led = Ledger(db)
    prov = ClaudeCLIProvider(ledger=led)
    th = new_thread(ISSUE, PEOPLE)
    agreed, mediation, t0 = None, "", time.time()
    for rnd in range(1, MAX_ROUNDS + 1):
        th["round"] = rnd
        for who in th["participants"]:
            t = speak(prov, who, ISSUE, POOL, th["comments"], rnd, CallContext(project="trial", step="debate", run_id="trial"))
            c = add_comment(th, who["name"], who["id"], who["side"], dump(t), POOL)
            print(f"#{c['no']} R{rnd} {who['name']} {c['kind']} valid={c['valid']} {c['text'][:70]}", flush=True)
        m = moderate(prov, ISSUE, POOL, th["comments"], CallContext(project="trial", step="moderator", run_id="trial"))
        apply_flags(th, [f.model_dump() for f in m.flags])
        print(f"  사회자 flags={[(f.comment_no, f.kind) for f in m.flags]} mediation={m.mediation_needed}", flush=True)
        th["round"] = rnd + 1
        if rnd >= MIN_ROUNDS and (agreed := consensus(th, [p["id"] for p in PEOPLE])):
            break
        if m.mediation_needed and rnd >= MIN_ROUNDS:
            mediation = m.mediation_issue
            break
    close(th, agreed, mediation)
    calls = [x for x in led.calls("trial") if x["run_id"] == "trial"]
    print(json.dumps({"status": th["status"], "result": th["result"], "comments": len(th["comments"]),
                      "invalid": sum(1 for c in th["comments"] if not c["valid"]), "calls": len(calls),
                      "cost_usd": round(sum(x["cost_usd"] for x in calls), 4), "seconds": round(time.time() - t0)},
                     ensure_ascii=False, indent=1))
    Path(db).with_suffix(".thread.json").write_text(json.dumps(th, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
