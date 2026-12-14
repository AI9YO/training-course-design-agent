"""실제 생성본에 독립 채점 에이전트(Opus)로 정답 후보를 매긴다. 현업 에이전트 프롬프트·결과는 보지 않는다.

    .venv/bin/python scripts/eval/practitioner_realgen_label.py --dir data/eval/practitioner/realgen_v1 --out data/eval/practitioner/realgen_v1_ai_labels.json
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SYSTEM = """너는 부트캠프 커리큘럼 평가 기준의 채점자다. 아래 기준 7개 각각에 대해 편성표가 충족하는지 판정한다.
편성표에 적힌 내용만 근거로 삼는다. 적혀 있지 않은 것을 좋게도 나쁘게도 추정하지 않는다.

기준 (모두 필수. 하나라도 미충족이면 반려, 모두 충족이면 통과)
- D1 한 교과에서 처음 배우는 도구·기술이 실습 시간에 비해 너무 많지 않다.
  · 새로 배우는 도구·기술 단위로 센다. 그 도구를 쓰면 자연히 딸려 오는 작업은 세지 않는다 (클라우드 배포 뒤 로그 확인 = '클라우드 배포' 하나).
  · 앞 교과에서 이미 배운 도구는 세지 않는다.
  · 참고: 실습 40시간에 FastAPI·Docker·클라우드 배포 3개는 괜찮다. 실습 24시간에 새 도구 5개 이상이면 넘는다.
- D2 핵심 기술 교과마다 학생이 직접 만들어 보는 결과물이 있다 (따라 하기·시연 관찰·퀴즈만은 안 된다).
- F1 이 직무의 실무 흐름 단계가 과정 어딘가에 실습으로 있다: 문제 정의 → 데이터·요구사항 → 구현 → 테스트·평가 → 배포 → 운영(모니터링·로그 등) → 협업(Git·코드 리뷰). 단계 이름이 달라도 같은 활동이면 있는 것이다.
- L1 신입에게 과한 주제(분산 학습 직접 구현, 커널 최적화, 논문 재현 등)가 필수 실습으로 들어가 있지 않다. 소개·맛보기·선택 과제·시연은 된다.
- L2 과정이 전제하는 기본기를 과정에서 가르치거나, 입과 조건(대상·선발·사전 학습)으로 갖추고 들어온다. 교과들이 전제하지 않는 것을 따로 요구하지 않는다.
- P1 팀 프로젝트가 동작하는 결과를 요구한다 (배포 URL, 내부망 주소+접속 절차, 실행할 수 있는 저장소, 설치 가능한 패키지 등).
- P2 팀 프로젝트가 개선 근거를 요구한다 (평가 기준을 정하고 같은 기준으로 개선 전후 또는 기존 방식 대비를 비교).

판정 값: 충족 / 미충족 / 애매 (사람마다 판단이 갈릴 만할 때만 애매).
reason은 한두 문장으로, 편성표의 어느 교과·문구를 근거로 했는지 적는다."""

V = Literal["충족", "미충족", "애매"]


class Crit(BaseModel):
    verdict: V
    reason: str


class Label(BaseModel):
    D1: Crit
    D2: Crit
    F1: Crit
    L1: Crit
    L2: Crit
    P1: Crit
    P2: Crit
    overall: Literal["통과", "반려"]
    summary: str


def render(d: dict) -> str:
    k, c = d["conditions"], d["curriculum"]
    L = [f"[과정 조건] 대상: {k['target']} / 비전공자 {k['non_major_ratio']}% / 선발: {k['selection'] or '없음'} / "
         f"입과 때 갖춘 것: {', '.join(k['entry_knowledge']) or '없음'} / {k['total_hours']}시간·{k['months']}개월 / 설계 의도: {k['design_intent']}",
         f"[과정명] {c['title']}", f"[요약] {c.get('summary', '')}",
         "[숙련목표] " + " / ".join(f"{t['id']} {t['text']}" for t in c["skill_targets"])]
    for co in c["courses"]:
        for s in co["subjects"]:
            h = s["hours"]
            L.append(f"\n## {s['id']} {s['name']} ({s['week_start']}~{s['week_end']}주, 이론 {h['theory']:g} / 실습 {h['practice']:g} / 프로젝트 {h['project']:g}시간)")
            L += [f"- 목표: {' / '.join(s['objectives'])}", f"- 학습 내용: {' / '.join(s['topics'])}",
                  f"- 새로 배우는 것: {', '.join(s['concepts_taught'])}", f"- 선수 개념: {', '.join(s['prerequisites']) or '-'}",
                  f"- 평가: {s['assessment']}", f"- 제출물: {s['deliverable'] or '-'}"]
            if s.get("rationale"):
                L.append(f"- 설계 이유: {s['rationale']}")
            pp = s.get("project_plan")
            if pp:
                L += ["- 마일스톤: " + " / ".join(f"{m['weeks']}주 {m['goal']} → {m['output']}" for m in pp["milestones"]),
                      "- 공통 산출물: " + " / ".join(pp["deliverables"]),
                      "- 루브릭: " + " / ".join(f"{r['name']} {r['points']}점: {r.get('good', '')}" for r in pp["rubric"])]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.environ["UCA_DB"] = a.db
    from app.llm import CallContext, ClaudeCLIProvider, Ledger

    provider = ClaudeCLIProvider(ledger=Ledger(a.db))
    files = sorted(glob.glob(f"{a.dir}/g*.json"))

    def one(f):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        r = provider.ask(SYSTEM, render(d), Label, tier="complex", ctx=CallContext(project="practitioner-labeler", step=d["id"]))
        print(d["id"], r.overall, {k: getattr(r, k).verdict for k in ("D1", "D2", "F1", "L1", "L2", "P1", "P2")}, flush=True)
        return d["id"], r.model_dump()

    with ThreadPoolExecutor(4) as ex:
        out = dict(ex.map(one, files))
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
