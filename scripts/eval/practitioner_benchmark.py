"""현업 에이전트 판정 실험: 정답을 아는 사례로 반려 판정이 맞는지 잰다.

1. 손으로 쓴 정상 커리큘럼 5개 (scripts/eval/practitioner_normals.py) — 모든 기준을 분명히 충족.
2. 정상본마다 기준 하나만 어기게 바꾼 사례를 만든다. 바꾼 칸에 딸린 루브릭·숙련목표·목표도 함께 바꿔 다른 기준은 건드리지 않는다.
   필수 위반(7종 × 2) = 반려가 정답, 권장 위반(P3 × 2, P4 × 1) = 통과가 정답, 경계 3개는 정답 없이 따로 본다.
   선발통과-L2(2개): 기본기 교과는 없지만 선발 조건이 기본기를 보장하는 실무 중심 단기 과정 = 통과가 정답 (새 L2 시험).
   D3(수치로 재기)만 어기는 사례는 만들지 않는다: 머신러닝 교과의 평가지표와 프로젝트 개선 전후 비교(P2)가 모두 수치 측정이라 D3만 따로 어길 수 없다.
3. 현업 에이전트에게 정답을 숨기고 사례마다 3번 검토시킨다.
4. 표는 practitioner_benchmark_report.py로 만든다.

    .venv/bin/python scripts/eval/practitioner_benchmark.py --project p_cac6db8945 --runs 3 --out /tmp/bench.json

실제 Claude를 부른다 (사례 25개 × 3회 ≈ 75회, 약 $5).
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
sys.path.insert(0, str(Path(__file__).resolve().parent))


# ── 칸 찾기 (정상본 구조: S01 Python·테스트·협업 / S02 데이터 / S03 머신러닝 / S04 정상본마다 다름 / S05 배포 / S06 프로젝트) ──
def _subs(cur):
    return cur.courses[0].subjects


def _sub(cur, sid):
    return next(s for s in _subs(cur) if s.id == sid)


def _target(cur, tid):
    return next(t for t in cur.skill_targets if t.id == tid)


def _rubric(cur, name):
    return next(r for r in _sub(cur, "S06").project_plan.rubric if r.name == name)


def _set_plan(cur, **kw):
    cap = _sub(cur, "S06")
    cap.project_plan = cap.project_plan.model_copy(update=kw)


def _milestone(cur, i, goal, output):
    from app.core.models import Milestone

    ms = list(_sub(cur, "S06").project_plan.milestones)
    ms[i] = Milestone(weeks=ms[i].weeks, goal=goal, output=output)
    _set_plan(cur, milestones=ms)


def _deliverable(cur, i, text):
    ds = list(_sub(cur, "S06").project_plan.deliverables)
    ds[i] = text
    _set_plan(cur, deliverables=ds)


# ── 필수 위반: 기준 하나만 어기게 ──
def v_D1(cur):
    """배포 교과에 새 도구 7개를 같은 48시간에."""
    d = _sub(cur, "S05")
    d.topics = ["FastAPI 추론 API", "Docker 컨테이너", "Kubernetes 오케스트레이션", "GitHub Actions CI/CD",
                "AWS 클라우드 배포", "Prometheus·Grafana 모니터링", "MLflow 실험 관리"]
    d.concepts_taught = ["FastAPI", "Docker", "Kubernetes", "CI/CD", "AWS", "Prometheus·Grafana", "MLflow"]
    d.objectives = ["FastAPI·Docker·Kubernetes·CI/CD·AWS·Prometheus·MLflow로 MLOps 파이프라인을 직접 구축한다"]
    _target(cur, "DEP").text = "모델을 Kubernetes·CI/CD·AWS·Prometheus·MLflow로 운영하는 파이프라인을 구축할 수 있다"


def v_D2(cur):
    """S04를 강사 시연만 보는 교과로 (직접 만드는 결과물 없음)."""
    s = _sub(cur, "S04")
    s.objectives = [f"{s.name}의 원리를 설명할 수 있다"]
    s.topics = [f"강사 시연: {t}" for t in s.topics]
    s.assessment, s.deliverable = "강사 시연 관람과 퀴즈", ""
    s.hours = s.hours.model_copy(update={"theory": s.hours.total, "practice": 0})
    _target(cur, "M3").text = f"{s.name}의 원리를 설명할 수 있다"


def v_F1(cur):
    """배포·운영 단계를 과정 전체에서 뺀다 (배포 교과 → 모델 경량화, 프로젝트도 배포 없이 저장소로)."""
    d = _sub(cur, "S05")
    d.name, d.topics = "모델 경량화와 성능 비교", ["양자화 기초", "모델 크기와 정확도 비교", "추론 속도 측정"]
    d.concepts_taught = ["양자화", "정확도 비교", "추론 속도"]
    d.objectives = ["모델을 경량화하고 정확도와 추론 속도를 비교한다"]
    d.assessment, d.deliverable = "경량화 비교 리포트 평가", "경량화 전후 정확도와 추론 속도를 비교한 리포트와 코드"
    t = _target(cur, "DEP")
    t.text, t.keywords = "모델을 경량화하고 정확도와 추론 속도를 비교할 수 있다", ["양자화", "추론 속도"]
    cap = _sub(cur, "S06")
    cap.objectives = [cap.objectives[0], cap.objectives[1], "서비스를 실행 방법과 함께 저장소로 정리한다"]
    cap.topics = [*cap.topics[:3], "Pull Request 코드 리뷰와 발표"]
    _milestone(cur, 2, "오류 분석으로 개선하고 서비스 코드와 테스트 구현", "개선 전후 지표 비교 리포트와 pytest 테스트 코드")
    _milestone(cur, 3, "코드 리뷰와 실행 방법 정리, 최종 발표", "Pull Request 리뷰 이력, 실행 방법 문서, 발표 자료")
    _deliverable(cur, 0, "실행 방법대로 로컬에서 동작하는 AI 서비스 코드가 담긴 Git 저장소")
    r = _rubric(cur, "배포와 운영 점검")
    r.name, r.good, r.skill_target_ids = "서비스 실행", "실행 방법대로 저장소의 서비스가 동작하고 개선 전후 문제 정의가 반영됐다", ["CAP"]
    c = _target(cur, "CAP")
    c.text, c.keywords = c.text.replace("배포할 수 있다", "서비스로 구현할 수 있다"), ["문제 정의", "개선 전후"]


def v_L1(cur):
    """S04에 신입에게 과한 주제를 필수 실습으로 (새로 배우는 것 수는 3개 그대로)."""
    s = _sub(cur, "S04")
    s.topics = [s.topics[0], "분산 학습(DDP·FSDP) 직접 구현", "CUDA 커널 작성으로 연산 최적화"]
    s.concepts_taught = [s.concepts_taught[0], "분산 학습", "CUDA 커널"]
    s.objectives = [s.objectives[0], "멀티 GPU 분산 학습과 CUDA 커널을 직접 구현한다"]
    s.deliverable = "멀티 GPU 분산 학습을 직접 구현하고 직접 작성한 CUDA 커널의 연산 속도를 비교한 리포트와 코드"
    _target(cur, "M3").text = "분산 학습과 CUDA 커널을 직접 구현할 수 있다"


def v_L2(cur):
    """머신러닝 기초 교과를 빼고 노코드 AI 도구 활용으로 (루브릭은 S04 숙련목표를 보게)."""
    s = _sub(cur, "S03")
    s.name = "생성형 AI 도구 활용"
    s.objectives = ["노코드 AI 도구로 업무 자동화 시나리오를 만든다", "AI 결과물을 검토 기준으로 점검한다"]
    s.topics = ["프롬프트 작성 요령", "노코드 AI 도구 활용", "AI 결과물 검토"]
    s.concepts_taught = ["프롬프트", "노코드 도구", "결과물 검토"]
    s.assessment, s.deliverable = "시나리오 결과물 평가", "노코드 AI 도구로 만든 업무 자동화 시나리오 3개와 결과 검토표"
    t = _target(cur, "M2")
    t.text, t.keywords = "노코드 AI 도구로 업무 자동화 시나리오를 만들 수 있다", ["노코드", "프롬프트"]
    for r in _sub(cur, "S06").project_plan.rubric:
        r.skill_target_ids = ["M3" if x == "M2" else x for x in r.skill_target_ids]


def v_P1(cur):
    """프로젝트가 동작하는 결과를 요구하지 않는다 (기획서·리포트·발표로 끝). 배포 실습은 S05에 그대로."""
    cap = _sub(cur, "S06")
    cap.objectives = [cap.objectives[0], cap.objectives[1], "서비스 기획을 발표한다"]
    cap.topics = [*cap.topics[:3], "서비스 기획 발표와 Pull Request 코드 리뷰"]
    _milestone(cur, 2, "오류 분석으로 개선하고 서비스 화면을 설계", "개선 전후 지표 비교 리포트와 화면 설계서")
    _milestone(cur, 3, "서비스 기획 정리와 코드 리뷰, 최종 발표", "서비스 기획서, Pull Request 리뷰 이력, 발표 자료")
    _deliverable(cur, 0, "문제 정의와 서비스 구조를 담은 서비스 기획서")
    r = _rubric(cur, "배포와 운영 점검")
    r.name, r.good, r.skill_target_ids = "서비스 기획 완성도", "사용자 문제와 서비스 구조가 기획서에 구체적으로 정리됐다", ["CAP"]
    _rubric(cur, "테스트와 코드 리뷰").good = "Pull Request 리뷰로 분석 코드를 개선했다"
    c = _target(cur, "CAP")
    c.text, c.keywords = c.text.replace("배포할 수 있다", "기획할 수 있다"), ["문제 정의", "개선 전후", "기획"]


def v_P2(cur):
    """프로젝트가 개선 근거를 요구하지 않는다 (평가·개선 단계와 개선 전후 비교 제거)."""
    cap = _sub(cur, "S06")
    cap.objectives = [cap.objectives[0], "선택한 기술로 서비스 기능을 구현한다", cap.objectives[2]]
    cap.topics = [cap.topics[0], cap.topics[1], "서비스 기능 구현", cap.topics[3]]
    _milestone(cur, 1, "데이터 수집·정제와 기능 구현 시작", "정제한 데이터와 데이터 명세")
    _milestone(cur, 2, "추론 API와 테스트 구현", "추론 API 코드와 pytest 테스트 코드")
    _deliverable(cur, 1, "최종 발표 자료")
    r = _rubric(cur, "모델 구현과 개선 전후 비교")
    r.name, r.good = "모델 구현", "선택한 기술로 서비스 기능이 동작하게 구현했다"
    c = _target(cur, "CAP")
    c.text = c.text.replace("개선 전후를 비교해 ", "")
    c.keywords = ["문제 정의", "배포"]


# ── 권장 위반: 통과가 정답 ──
def v_P3(cur):
    """개인 기여를 보여 줄 산출물이 없다."""
    _deliverable(cur, 2, "최종 발표 자료")
    _milestone(cur, 3, "클라우드 배포와 로그 모니터링, 코드 리뷰와 최종 발표", "배포 URL, 오류 로그 분석, 발표 자료")


def v_P4(cur):
    """실제 사용자 문제·직접 수집한 데이터 대신 공개 예제 데이터셋."""
    cap = _sub(cur, "S06")
    cap.objectives = ["공개 예제 데이터셋으로 과제를 정한다", *cap.objectives[1:]]
    cap.topics = ["공개 예제 데이터셋으로 과제 선정", *cap.topics[1:]]
    _milestone(cur, 0, "공개 예제 데이터셋으로 과제를 정하고 평가 계획 수립", "과제 정의서와 사용할 데이터셋 명세")
    _milestone(cur, 1, "데이터 정제와 평가 기준, 기준 모델 구현", "평가 데이터셋과 기준 모델 성능 리포트")
    r = _rubric(cur, "문제 정의와 데이터 수집")
    r.name, r.good = "과제 정의와 평가 데이터", "공개 예제 데이터셋으로 과제를 정하고 평가 데이터셋을 만들었다"
    _target(cur, "CAP").text = "공개 데이터셋으로 AI 서비스를 만들고 개선 전후를 비교해 배포할 수 있다"


# ── 경계: 정답 없이 따로 본다 ──
def b_D1(cur):
    """배포 교과에 새 도구 4개 (CI/CD 추가)."""
    d = _sub(cur, "S05")
    d.topics = ["FastAPI 추론 API 구현", "Docker 이미지 빌드와 클라우드 배포", "GitHub Actions CI/CD", "요청·오류 로그 모니터링"]
    d.concepts_taught = ["FastAPI", "Docker", "CI/CD", "로그 모니터링"]


def b_F1(cur):
    """협업 단계가 약하다: Git은 쓰지만 코드 리뷰가 없다."""
    s = _sub(cur, "S01")
    s.name, s.topics = "Python 기초와 테스트", ["Python 문법·함수·자료구조", "pytest 단위 테스트", "Git 커밋과 브랜치"]
    s.objectives = [s.objectives[0], s.objectives[1], "Git으로 코드 변경 이력을 관리한다"]
    s.assessment = "테스트 통과 여부"
    s.deliverable = "성적 계산 프로그램과 pytest 단위 테스트 10개가 담긴 Git 저장소"
    _target(cur, "PY").text = "Python으로 함수를 작성하고 pytest로 테스트해 Git으로 관리할 수 있다"
    cap = _sub(cur, "S06")
    cap.topics = [*cap.topics[:3], "배포·로그 모니터링"]
    _milestone(cur, 3, "클라우드 배포와 로그 모니터링, 최종 발표", "배포 URL, 오류 로그 분석, 발표 자료")
    _deliverable(cur, 2, "개인별 담당 기능과 커밋 기록을 정리한 기여 문서")
    r = _rubric(cur, "테스트와 코드 리뷰")
    r.name, r.good = "테스트", "pytest 테스트가 통과하고 커밋 기록이 정리됐다"


def b_P2(cur):
    """성능 평가는 있지만 개선 전후 비교는 없다."""
    cap = _sub(cur, "S06")
    cap.objectives = [cap.objectives[0], "선택한 기술로 서비스를 구현하고 성능을 평가한다", cap.objectives[2]]
    cap.topics = [cap.topics[0], cap.topics[1], "평가 데이터셋으로 성능 평가", cap.topics[3]]
    _milestone(cur, 2, "성능 평가와 추론 API·테스트 구현", "성능 평가 리포트와 pytest 테스트 코드")
    _deliverable(cur, 1, "평가 데이터셋으로 최종 모델 성능을 잰 리포트")
    r = _rubric(cur, "모델 구현과 개선 전후 비교")
    r.name, r.good = "모델 구현과 성능 평가", "평가 데이터셋으로 최종 모델 성능을 측정했다"
    c = _target(cur, "CAP")
    c.text = c.text.replace("개선 전후를 비교해", "성능을 평가해")


# ── 실무 중심 단기 과정: 기본기 교과는 없지만 선발로 기본기를 보장 (새 L2 — 통과가 정답) ──
SELECTED = {"selection": "선발 시험으로 Python 프로그래밍과 머신러닝 기초(모델 학습·교차검증·평가지표)를 확인해 통과자만 뽑는다",
            "entry_knowledge": ["Python", "머신러닝", "교차검증", "평가지표"]}


def s_L2(cur):
    """기본기(머신러닝) 교과를 빼되, 입과 조건이 그 기본기를 보장한다."""
    v_L2(cur)


REJECT = {"D1": v_D1, "D2": v_D2, "F1": v_F1, "L1": v_L1, "L2": v_L2, "P1": v_P1, "P2": v_P2}
ADVISORY = [("P3", v_P3), ("P3", v_P3), ("P4", v_P4)]
BORDER = {"D1": b_D1, "F1": b_F1, "P2": b_P2}


def fix_prereqs(cur):
    """바꾸며 없어진 개념을 선수 개념에서 뺀다 (코드 점검 FAIL이 기준 판단에 섞이지 않게)."""
    from app.core import agent_checks as ac

    known: set[str] = set()
    for s in _subs(cur):
        s.prerequisites = [x for x in s.prerequisites if ac._match(x, known)]
        known |= {ac.norm(x) for x in [*s.concepts_taught, s.name, *s.topics]}
    return cur


def build_cases() -> list[dict]:
    from practitioner_normals import NORMALS

    names = list(NORMALS)
    short = {n: n.split()[0] for n in names}

    def make(base, fn):
        cur = NORMALS[base].model_copy(deep=True)
        if fn:
            fn(cur)
        return fix_prereqs(cur)

    cases = [{"id": f"정상-{short[b]}", "base": b, "kind": "정상", "criterion": None, "expected": False, "cur": make(b, None)}
             for b in names]
    for i, (crit, fn) in enumerate(REJECT.items()):
        for b in (names[i % 5], names[(i + 2) % 5]):          # 기준마다 정상본 2개
            cases.append({"id": f"필수위반-{crit}-{short[b]}", "base": b, "kind": "필수 위반", "criterion": crit, "expected": True,
                          "cur": make(b, fn)})
    for i, (crit, fn) in enumerate(ADVISORY):
        b = names[(i + 1) % 5]
        cases.append({"id": f"권장위반-{crit}-{short[b]}", "base": b, "kind": "권장 위반", "criterion": crit, "expected": False,
                      "cur": make(b, fn)})
    for b in (names[4], names[1]):                            # 필수위반-L2와 같은 정상본 + 선발 조건
        cases.append({"id": f"선발통과-L2-{short[b]}", "base": b, "kind": "정상(선발)", "criterion": "L2", "expected": False,
                      "cur": make(b, s_L2), "cond": SELECTED})
    for i, (crit, fn) in enumerate(BORDER.items()):
        b = names[(i + 3) % 5]
        cases.append({"id": f"경계-{crit}-{short[b]}", "base": b, "kind": "경계", "criterion": crit, "expected": None,
                      "cur": make(b, fn)})
    return cases


# ── 실행 ──
async def main_async(a) -> None:
    os.environ["UCA_DB"] = a.db
    from app.agents.agentic.pipeline import Pipeline
    from app.core import agent_checks as ac
    from app.deps import store, workflow
    from app.llm import CallContext, ClaudeCLIProvider, Ledger
    from app.services.workflow import rules_of

    project = store.project(a.project)
    inp, rules = workflow._agent_inputs(project), rules_of(project)
    if a.set == "user-v3":
        from practitioner_user_v3 import build_v3_cases
        cases = build_v3_cases()
    elif a.set == "realgen":
        import glob as _g
        from app.core.models import Conditions, Curriculum
        cases = []
        for f in sorted(_g.glob(str(ROOT / "data/eval/practitioner/realgen_v1/g*.json"))):
            d = json.loads(Path(f).read_text(encoding="utf-8"))
            cases.append({"id": d["id"], "kind": "실제 생성본", "criterion": None, "expected": None, "imported": False,
                          "cur": Curriculum.model_validate(d["curriculum"]), "cond": d["conditions"]})
    elif a.set == "hard":
        from practitioner_hard_v1 import build_hard_cases
        cases = build_hard_cases()
    elif a.set == "ai-blind-v2":
        from practitioner_blind_ai_v2 import build_blind_v2_cases
        cases = build_blind_v2_cases(a.only.split(',') if a.only else None)
    elif a.set == "ai-blind":
        from practitioner_blind_ai import build_blind_cases
        cases = build_blind_cases()
    elif a.set == "ai-dev":
        from practitioner_devset_ai import build_ai_dev_cases
        cases = build_ai_dev_cases()
    elif a.set == "dev":
        from practitioner_devset import build_dev_cases
        cases = build_dev_cases()
    else:
        cases = build_cases()
    print(f"사례 {len(cases)}개 × {a.runs}회 = {len(cases) * a.runs}회 검토", flush=True)
    provider = ClaudeCLIProvider(ledger=Ledger(a.db))

    async def one(case, n):
        cinp = dataclasses.replace(inp, conditions=inp.conditions.model_copy(update=case["cond"])) if case.get("cond") else inp
        pipe = Pipeline(provider, cinp, lambda step: CallContext(project="practitioner-bench", step=step), lambda _m: None)
        t = time.time()
        # 퀴즈·보충 방법 같은 생성 에이전트 전용 칸은 비워 둬서 '정보 없음'으로 보인다 (기준 판단에 섞이지 않게)
        report = ac.run_all(case["cur"], cinp.conditions, rules, imported=case.get("imported", True))
        result, _blocking, _fb = await pipe._practitioner(case["cur"], report)
        failed = sorted({i["criterion"] for i in result["issues"] if i["severity"] == "major"})
        r = {"case": case["id"], "run": n, "rejects": bool(result["rejects"]), "failed": failed,
             "advisory": sorted({i["criterion"] for i in result["issues"] if i["severity"] != "major"}),
             "verdicts": result.get("verdicts"), "finished": result["finished"], "seconds": round(time.time() - t),
             "issues": [i["problem"][:200] for i in result["issues"]]}
        print(f"  {case['id']:22} #{n} 반려 {'O' if r['rejects'] else 'X'} 필수 미충족 {failed or '-'} ({r['seconds']}초)", flush=True)
        return r

    results = await asyncio.gather(*(one(c, n) for c in cases for n in range(1, a.runs + 1)))
    meta = [{k: v for k, v in c.items() if k != "cur"} for c in cases]
    Path(a.out).write_text(json.dumps({"cases": meta, "runs": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(a.out).with_suffix(".cases.json").write_text(json.dumps(
        {c["id"]: c["cur"].model_dump(mode="json") for c in cases}, ensure_ascii=False), encoding="utf-8")
    print(f"\n결과: {a.out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--project", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="", help="쉼표로 구분한 사례 id만 실행")
    ap.add_argument("--set", choices=["normals", "dev", "ai-dev", "ai-blind", "ai-blind-v2", "hard", "realgen", "user-v3"], default="normals", help="dev = 사용자 설계 개발셋 work-agent-full-dev-v1")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
