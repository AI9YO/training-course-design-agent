"""현업 에이전트 판정 실험용 정상 커리큘럼 5개 (손으로 쓴 것, 2026-12-13).

생성 결과를 고쳐 쓰면 어느 칸엔가 예전 내용이 남았다 (1~3차 실험). 그래서 처음부터 모든 칸이 서로 맞게 쓴다.
- 모두 AI 엔지니어, 350시간(주 40시간), 팀 프로젝트 112시간.
- 필수 기준(D1·D2·F1·L1·L2·P1·P2)과 권장 기준(D3·P3·P4)을 모두 분명히 충족한다.
  D1: 교과마다 새로 배우는 도구·개념 3개 이하 / D2: 교과마다 직접 만드는 결과물 / D3: 모델 교과는 수치로 잼
  F1: 문제 정의(프로젝트 1주) → 데이터(데이터 교과) → 구현 → 테스트(첫 교과 pytest)·평가(모델 교과) → 배포·운영(배포 교과의 로그 모니터링)
      → 협업(첫 교과 Git PR 코드 리뷰, 프로젝트 PR 리뷰)
  L1: 분산 학습·커널·논문 재현 없음 / L2: Python·데이터 처리·ML 기초가 앞에 있음
  P1: 배포 URL과 실행할 수 있는 저장소 / P2: 개선 전후 비교 / P3: 개인 기여 문서 / P4: 실제 사용자 문제와 직접 수집한 데이터
- 퀴즈·보충 방법은 넣지 않는다 (실험 기준과 무관하고 흔적이 남을 칸만 늘어난다).
- 루브릭·숙련목표는 앞 교과에서 가르친 것만 요구한다.
"""

from __future__ import annotations

from app.core.models import (Course, Curriculum, HourSplit, Milestone, ProjectPlan, RubricItem, SkillTarget, Subject)

WEEK = 40

# 모든 정상본이 같이 쓰는 첫 교과와 배포 교과 (기본기·테스트·협업 / 배포·운영)
PY = dict(name="Python 기초와 테스트·협업", track="common", hours=40, theory=10,
          objectives=["Python 함수와 자료구조로 작은 프로그램을 작성한다", "pytest로 단위 테스트를 작성한다",
                      "Git 브랜치와 Pull Request로 코드 리뷰를 주고받는다"],
          topics=["Python 문법·함수·자료구조", "pytest 단위 테스트", "Git 브랜치와 Pull Request 코드 리뷰"],
          concepts=["Python", "pytest", "Git"], assessment="테스트 통과 여부와 Pull Request 리뷰 기록",
          deliverable="성적 계산 프로그램과 pytest 단위 테스트 10개를 Pull Request로 제출하고 리뷰 의견을 반영한 Git 저장소",
          target="Python으로 함수를 작성하고 pytest로 테스트해 Git Pull Request로 협업할 수 있다",
          keywords=["Python", "pytest", "Git"])
DEPLOY = dict(name="모델 서빙과 배포", track="track", hours=48, theory=8,
              objectives=["FastAPI로 모델 추론 API를 만든다", "Docker 이미지로 API를 패키징한다",
                          "클라우드에 배포하고 배포 뒤 로그로 서비스 상태를 확인한다"],
              topics=["FastAPI 추론 API 구현", "Docker 이미지 빌드", "클라우드 배포와 배포 뒤 로그 확인"],
              concepts=["FastAPI", "Docker", "클라우드 배포"], assessment="배포 URL 동작 확인과 로그 분석 리포트",
              deliverable="Docker로 클라우드에 배포한 추론 API URL과 응답 지연시간 측정표, 오류 로그 분석 1건",
              target="모델을 FastAPI와 Docker로 배포하고 로그로 상태를 확인할 수 있다",
              keywords=["FastAPI", "Docker", "로그"])


def _capstone(domain: str, data: str, tech: str) -> dict:
    return dict(
        name=f"{domain} AI 서비스 팀 프로젝트", track="capstone", hours=112, theory=0,
        objectives=[f"{domain} 현장의 실제 사용자 문제를 정의하고 데이터를 직접 수집한다",
                    f"{tech} 중 하나를 선택해 서비스를 구현하고 개선 전후를 비교한다", "서비스를 배포하고 운영 상태를 점검한다"],
        topics=[f"{domain} 실제 사용자 문제 정의와 {data} 직접 수집", f"{tech} 중 선택 구현", "평가·오류 분석과 개선",
                "배포·로그 모니터링과 Pull Request 코드 리뷰"],
        concepts=["프로젝트 통합"], assessment="공통 산출물과 루브릭 평가",
        deliverable="",
        milestones=[("1", f"{domain} 사용자 인터뷰로 문제를 정의하고 데이터 수집 계획 수립", "문제 정의서와 수집할 원천 데이터 명세"),
                    ("2", "데이터 수집·정제와 평가 기준, 기준 모델 구현", "평가 데이터셋과 기준 모델 성능 리포트"),
                    ("3", "오류 분석으로 개선하고 추론 API와 테스트 구현", "개선 전후 지표 비교 리포트와 pytest 테스트 코드"),
                    ("4", "클라우드 배포와 로그 모니터링, 코드 리뷰와 최종 발표", "배포 URL, 오류 로그 분석, Pull Request 리뷰 이력, 발표 자료")],
        deliverables=["배포 URL로 동작하는 AI 서비스와 실행 방법이 담긴 Git 저장소",
                      "평가 데이터셋 기준으로 개선 전후 지표를 비교한 리포트",
                      "개인별 담당 기능과 Pull Request를 정리한 기여 문서"],
        target=f"{domain} 문제를 정의해 AI 서비스를 만들고 개선 전후를 비교해 배포할 수 있다",
        keywords=["문제 정의", "개선 전후", "배포"])


def _rubric(model_tid: str) -> list[tuple]:
    return [("문제 정의와 데이터 수집", 20, ["CAP"], "실제 사용자 문제를 정의하고 직접 수집한 데이터로 평가 데이터셋을 만들었다"),
            ("모델 구현과 개선 전후 비교", 35, [model_tid, "CAP"], "기준 모델 대비 개선 전후 지표를 비교하고 오류 분석으로 개선 근거를 제시했다"),
            ("배포와 운영 점검", 25, ["DEP", "CAP"], "Docker로 배포한 서비스가 배포 URL로 동작하고 로그로 오류를 분석했다"),
            ("테스트와 코드 리뷰", 20, ["PY"], "pytest 테스트가 통과하고 Pull Request 리뷰로 코드를 개선했다")]


def _subject(sid: str, spec: dict, start: float) -> tuple[Subject, float]:
    h = spec["hours"]
    hours = (HourSplit(project=h, onsite=h) if spec["track"] == "capstone"
             else HourSplit(theory=spec["theory"], practice=h - spec["theory"], onsite=h))
    end = start + h
    s = Subject(id=sid, name=spec["name"], track=spec["track"], hours=hours, objectives=spec["objectives"],
                topics=spec["topics"], concepts_taught=spec["concepts"], assessment=spec["assessment"],
                deliverable=spec["deliverable"], prerequisites=spec.get("prereq", []),
                week_start=int(start // WEEK) + 1, week_end=int((end - 0.01) // WEEK) + 1)
    if spec["track"] == "capstone":
        s.project_plan = ProjectPlan(milestones=[Milestone(weeks=w, goal=g, output=o) for w, g, o in spec["milestones"]],
                                     deliverables=spec["deliverables"])
    return s, end


def build(title: str, middle: list[dict], domain: str, data: str, tech: str) -> Curriculum:
    """첫 교과(PY) + 중간 교과들 + 배포 교과(DEPLOY) + 팀 프로젝트. 중간 교과 시간 합은 150이어야 한다 (40+150+48+112=350)."""
    assert sum(m["hours"] for m in middle) == 150, title
    specs = [("PY", PY), *[(f"M{i}", m) for i, m in enumerate(middle, 1)], ("DEP", DEPLOY), ("CAP", _capstone(domain, data, tech))]
    subs, targets, t, model_tid = [], [], 0.0, "M1"
    for i, (tid, spec) in enumerate(specs, 1):
        s, t = _subject(f"S{i:02d}", spec, t)
        subs.append(s)
        targets.append(SkillTarget(id=tid, text=spec["target"], level="독립 수행", subject_ids=[s.id], keywords=spec["keywords"]))
        if spec.get("model"):
            model_tid = tid
    cap = subs[-1]
    cap.project_plan.rubric = [RubricItem(name=n, points=p, skill_target_ids=ids, good=g) for n, p, ids, g in _rubric(model_tid)]
    for s in subs:
        s.skill_target_ids = [x.id for x in targets if s.id in x.subject_ids or (s is cap and x.id in ("PY", "DEP", model_tid))]
    return Curriculum(title=title, courses=[Course(name=title, subjects=subs)], skill_targets=targets)


def _m(name, hours, theory, objectives, topics, concepts, assessment, deliverable, target, keywords, prereq=(), model=False):
    return dict(name=name, track="common" if not model else "track", hours=hours, theory=theory, objectives=objectives,
                topics=topics, concepts=concepts, assessment=assessment, deliverable=deliverable, target=target,
                keywords=keywords, prereq=list(prereq), model=model)


DATA = _m("데이터 수집과 분석", 40, 10, ["공공 API와 CSV로 데이터를 수집한다", "Pandas로 데이터를 정제하고 탐색한다"],
          ["공공 API 데이터 수집", "Pandas 정제와 결측치 처리", "탐색적 분석과 시각화"], ["데이터 수집", "Pandas", "시각화"],
          "정제 결과와 분석 리포트 평가", "공공 API로 수집한 상권 데이터를 Pandas로 정제하고 결측치 처리 전후 건수를 정리한 분석 리포트",
          "데이터를 수집하고 Pandas로 정제·탐색할 수 있다", ["데이터 수집", "Pandas", "정제"], ["Python"])
ML = _m("머신러닝 모델링과 평가", 46, 12, ["scikit-learn으로 분류·회귀 모델을 학습한다", "교차검증과 평가지표로 모델을 비교한다"],
        ["분류·회귀 모델", "교차검증", "평가지표와 오류 분석"], ["머신러닝", "교차검증", "평가지표"],
        "모델 비교 리포트 평가", "이탈 예측 분류 모델 3개를 학습하고 교차검증 F1 점수로 비교한 리포트와 코드",
        "머신러닝 모델을 학습하고 평가지표로 비교할 수 있다", ["머신러닝", "교차검증", "평가지표"], ["Pandas"], model=True)

NORMALS = {
    "N1 균형형": build("AI 엔지니어 과정 (균형형)", [
        DATA, ML,
        _m("딥러닝과 LLM 활용", 64, 16, ["PyTorch로 신경망을 학습한다", "LLM API로 문서 요약 기능을 만든다"],
           ["PyTorch 학습 루프", "Transformer 개념", "LLM API 활용"], ["PyTorch", "Transformer", "LLM API"],
           "학습 결과와 기능 시연 평가", "PyTorch 이미지 분류 모델의 정확도 비교표와 LLM API 문서 요약 기능 코드",
           "PyTorch로 모델을 학습하고 LLM API를 활용할 수 있다", ["PyTorch", "LLM"], ["머신러닝"])],
        "소상공인", "매출·리뷰 데이터", "머신러닝, LLM"),
    "N2 LLM 서비스형": build("AI 엔지니어 과정 (LLM 서비스형)", [
        DATA, ML,
        _m("LLM 활용과 RAG", 64, 16, ["LLM API로 구조화된 출력을 받는다", "문서를 임베딩해 RAG로 근거 있는 답변을 만들고 평가한다"],
           ["LLM API와 프롬프트 설계", "임베딩과 벡터 검색", "RAG 검색 적중률 평가"], ["LLM API", "임베딩", "RAG"],
           "검색·답변 품질 평가", "사내 규정 문서 RAG 챗봇과 질문 40건 기준 검색 적중률 비교 리포트",
           "LLM API와 RAG로 기능을 만들고 검색 품질을 평가할 수 있다", ["LLM", "RAG", "임베딩"], ["머신러닝"], model=True)],
        "고객 지원", "문의·문서 데이터", "머신러닝 모델, RAG"),
    "N3 비전 산업형": build("AI 엔지니어 과정 (비전 산업형)", [
        DATA, ML,
        _m("딥러닝과 객체 탐지", 64, 16, ["PyTorch로 CNN을 학습한다", "사전학습 모델로 객체 탐지를 수행한다"],
           ["PyTorch와 CNN", "전이학습", "객체 탐지와 mAP 평가"], ["PyTorch", "CNN", "객체 탐지"],
           "탐지 성능 리포트 평가", "공장 안전모 착용 이미지로 객체 탐지 모델을 전이학습하고 mAP를 비교한 리포트와 코드",
           "PyTorch로 객체 탐지 모델을 학습하고 평가할 수 있다", ["PyTorch", "객체 탐지", "mAP"], ["머신러닝"], model=True)],
        "제조 현장 안전", "현장 이미지", "이미지 분류, 객체 탐지"),
    "N4 데이터·추천형": build("AI 엔지니어 과정 (데이터·추천형)", [
        DATA, ML,
        _m("추천 시스템", 64, 16, ["협업 필터링 추천 모델을 만든다", "추천 품질을 지표로 평가한다"],
           ["협업 필터링", "행렬 분해", "Recall@K 평가"], ["추천 시스템", "행렬 분해", "Recall@K"],
           "추천 품질 리포트 평가", "쇼핑 로그로 추천 모델 2개를 만들고 Recall@10으로 비교한 리포트와 코드",
           "추천 모델을 만들고 Recall@K로 평가할 수 있다", ["추천", "Recall@K"], ["머신러닝"], model=True)],
        "온라인 쇼핑몰", "주문·클릭 로그", "추천 모델, 머신러닝 모델"),
    "N5 검색·에이전트형": build("AI 엔지니어 과정 (검색·에이전트형)", [
        DATA, ML,
        _m("LLM 에이전트 개발", 64, 16, ["LLM 도구 호출로 에이전트를 만든다", "시나리오 테스트로 성공률을 잰다"],
           ["LLM API와 도구 호출", "에이전트 작업 흐름", "시나리오 성공률 평가"], ["LLM API", "도구 호출", "에이전트"],
           "시나리오 테스트 결과 평가", "일정 예약 업무를 도구 호출로 처리하는 에이전트와 시나리오 20개 성공률 리포트",
           "도구 호출 에이전트를 만들고 성공률을 잴 수 있다", ["에이전트", "도구 호출", "성공률"], ["머신러닝"], model=True)],
        "사내 업무 지원", "업무 요청 데이터", "머신러닝 모델, 에이전트"),
}
