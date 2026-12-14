"""사용자가 설계한 AI 엔지니어 개발셋 (ai-engineer-work-agent-dev-v1, 20사례)을 실제 편성표로 만든다.

- 정상 3개는 서로 다른 과정이라 편성표를 따로 쓴다 (온라인 서빙 / 내부망+실험 추적 / 배치 추론).
- 위반·권장 위반 17개는 dev-normal-01 편성표에 curriculum_patch를 실제 문구로 반영한다.
- 패치 뒤 숙련목표를 바뀐 교과에 맞게 다시 만든다 (교과와 숙련목표가 어긋나 다른 기준이 걸리지 않게).
"""

from __future__ import annotations

from app.core.models import HourSplit, Milestone
from practitioner_devset import CAP, S, _dl, _ms, _plan, _rub, _s, build

BASE_COND = dict(target_job="AI 엔지니어", course_name="AI 엔지니어 실무 과정", target="Python·머신러닝 기초를 갖춘 취업 준비생",
                 selection="선발 시험으로 Python과 머신러닝 기초(학습·검증 분리, 평가지표)를 확인한다",
                 entry_knowledge=["Python", "머신러닝 기초"], non_major_ratio=20)


def n1() -> "Curriculum":
    """dev-normal-01 / 위반 사례의 기본 편성표: 데이터 준비 → 모델 학습·오프라인 평가 → 생성형 AI → FastAPI 서빙·Docker 배포 → 로그 확인·Git 리뷰."""
    return build("AI 엔지니어 실무 과정", [
        S("데이터 준비와 검증", 40, 10, ["리뷰 데이터를 정제하고 학습·평가용으로 나눈다", "pytest로 데이터 검증 규칙을 작성한다"],
          ["Pandas 정제와 학습·평가 분할", "pytest 데이터 검증 규칙"], ["데이터 정제", "pytest"], "검증 규칙 통과 여부",
          "상품 리뷰 데이터를 정제하고 pytest 검증 규칙 5개를 통과시킨 데이터셋과 코드 저장소"),
        S("PyTorch 모델 학습과 오프라인 평가", 64, 16, ["PyTorch로 데이터로더·모델·학습 루프를 직접 만든다", "평가 데이터로 기준 모델과 정확도를 비교한다"],
          ["PyTorch 데이터로더와 학습 루프", "오프라인 평가와 오류 분석", "선택 심화(필수 아님): 혼합 정밀도 학습 같은 고급 기술 맛보기"],
          ["PyTorch", "오프라인 평가"], "정확도 비교 리포트", "리뷰 감성 분류 모델의 학습 코드와 기준 모델 대비 정확도 비교 리포트"),
        S("생성형 AI 활용", 40, 10, ["LLM API로 리뷰 요약 기능을 만든다", "평가 질문 세트로 요약 품질을 잰다"],
          ["LLM API 호출과 프롬프트 작성", "평가 질문 세트로 품질 측정"], ["LLM API", "프롬프트 평가"], "요약 품질 리포트",
          "LLM API로 만든 리뷰 요약 기능 코드와 평가 질문 20개 기준 정답률 표"),
        S("모델 서빙과 Docker 배포", 46, 10, ["FastAPI로 추론 API를 직접 만든다", "Docker 이미지로 클라우드에 배포한다"],
          ["FastAPI 엔드포인트·전처리·추론 코드 작성", "Docker 이미지 빌드와 클라우드 배포"], ["FastAPI", "Docker"], "배포 URL 동작 확인",
          "직접 작성한 추론 API를 Docker로 클라우드에 배포한 URL과 응답 지연시간 측정표"),
        S("운영 로그와 Git 코드 리뷰", 48, 12, ["배포한 모델의 예측 로그로 이상을 찾는다", "Git Pull Request로 모델 코드 리뷰를 주고받는다"],
          ["예측 로그 확인과 데이터 드리프트 관찰", "장애 분석", "Git 브랜치와 Pull Request 모델 코드 리뷰"], ["로그 분석", "코드 리뷰"],
          "로그 분석 리포트와 리뷰 기록", "예측 로그 이상 3건의 원인 분석 리포트와 리뷰를 반영한 Pull Request 이력"),
    ], CAP("상품 리뷰 감성 분석 서비스 팀 프로젝트",
           ["쇼핑몰 운영자의 실제 리뷰 분류 문제를 정의한다", "모델을 개선하고 개선 전후 정확도·지연시간을 비교한다", "서비스를 배포하고 로그로 점검한다"],
           ["운영자 인터뷰와 실제 리뷰 데이터로 문제 정의", "모델 개선과 개선 전후 비교", "배포와 로그 점검, Pull Request 리뷰"],
           [("1", "운영자 인터뷰로 문제 정의와 데이터 수집", "문제 정의서와 수집 데이터 명세"),
            ("2", "기준 모델 구현과 평가 기준 정의", "기준 모델 정확도 리포트"),
            ("3", "모델 개선과 추론 API·테스트 구현", "개선 전후 정확도·지연시간 비교 리포트와 테스트 코드"),
            ("4", "클라우드 배포와 로그 점검, 발표", "배포 URL, 로그 점검 기록, 발표 자료")],
           ["실행 방법이 담긴 실행 가능한 Git 저장소와 배포 URL", "개선 전후 정확도·지연시간 비교 리포트", "개인별 담당 모듈과 Pull Request 기록"],
           [("문제 정의", 20, [6], "실제 리뷰 데이터로 분류 문제를 정의했다"),
            ("모델 개선 전후 비교", 35, [2, 6], "기준 모델 대비 개선 전후 정확도·지연시간을 같은 평가 데이터로 비교했다"),
            ("배포와 운영 점검", 25, [4, 5], "배포 URL이 동작하고 로그로 이상을 분석했다"),
            ("테스트와 코드 리뷰", 20, [1, 5], "테스트가 통과하고 Pull Request 리뷰를 반영했다")]))


def n2():
    """dev-normal-02: Python·통계 선발. 데이터 검증 → 베이스라인 모델 → 실험 추적 → API 테스트 → 내부망 배포·오류 로그."""
    return build("AI 엔지니어 실무 과정", [
        S("데이터 검증과 Git 협업", 40, 10, ["판매 데이터의 검증 규칙을 작성한다", "Git 브랜치와 Pull Request로 코드 리뷰를 한다"],
          ["데이터 검증 규칙", "Git 브랜치와 Pull Request 코드 리뷰"], ["데이터 검증", "Git"], "검증 결과와 리뷰 기록",
          "판매 데이터 검증 규칙 6개와 리뷰를 반영한 Pull Request 이력이 담긴 저장소"),
        S("머신러닝 베이스라인 모델", 64, 16, ["scikit-learn으로 수요 예측 베이스라인 모델을 만든다", "교차검증으로 오차를 잰다"],
          ["scikit-learn 회귀 모델", "교차검증과 평가지표"], ["scikit-learn", "교차검증"], "베이스라인 리포트",
          "수요 예측 베이스라인 모델 코드와 교차검증 MAE 리포트"),
        S("실험 추적과 모델 개선", 46, 10, ["MLflow로 실험을 기록한다", "특성과 하이퍼파라미터를 바꿔 베이스라인보다 개선한다"],
          ["MLflow 실험 기록", "특성·하이퍼파라미터 개선"], ["MLflow", "하이퍼파라미터 튜닝"], "실험 기록 평가",
          "MLflow 실험 기록과 베이스라인 대비 MAE 개선 비교표"),
        S("추론 API와 테스트", 40, 10, ["FastAPI로 예측 API를 만든다", "pytest로 API를 테스트한다"],
          ["FastAPI 예측 API", "pytest API 테스트"], ["FastAPI", "pytest"], "테스트 통과 여부",
          "예측 API 코드와 통과하는 API 테스트 12개"),
        S("내부망 배포와 오류 로그 분석", 48, 12, ["Docker로 내부망 서버에 배포한다", "오류 로그로 장애 원인을 찾는다"],
          ["Docker 이미지와 내부망 배포", "오류 로그 분석과 장애 대응"], ["Docker", "오류 로그 분석"], "배포 확인과 장애 리포트",
          "내부망에 배포한 예측 API 주소와 오류 로그 3건의 원인 분석 리포트"),
    ], CAP("매장 수요 예측 서비스 팀 프로젝트",
           ["매장 발주 담당자의 실제 수요 예측 문제를 정의한다", "베이스라인 대비 개선 전후 오차를 비교한다", "내부망에 배포하고 오류 로그로 점검한다"],
           ["담당자 인터뷰와 실제 판매 데이터로 문제 정의", "베이스라인과 모델 개선", "내부망 배포와 오류 로그 점검, 코드 리뷰"],
           [("1", "담당자 인터뷰로 문제 정의", "문제 정의서와 데이터 명세"), ("2", "베이스라인 모델과 실험 추적", "베이스라인 MAE 리포트와 MLflow 기록"),
            ("3", "모델 개선과 API·테스트", "개선 전후 MAE 비교와 API 테스트 코드"),
            ("4", "내부망 배포와 발표", "VPN 접속 절차, 오류 로그 점검 기록, 발표 자료")],
           ["VPN으로 접근할 수 있는 모델 서비스 주소와 로컬에서 실행할 수 있는 Git 저장소",
            "베이스라인 대비 개선 전후 MAE를 담은 모델 카드", "개인별 담당 기능과 Pull Request 기여 문서"],
           [("문제 정의", 20, [6], "실제 발주 문제를 예측 과제로 정의했다"),
            ("개선 전후 비교", 35, [2, 3, 6], "베이스라인 대비 개선 전후 MAE를 같은 검증 데이터로 비교했다"),
            ("배포와 운영 점검", 25, [5], "내부망 주소로 접속되고 오류 로그를 분석했다"),
            ("테스트와 리뷰", 20, [1, 4], "테스트가 통과하고 리뷰를 반영했다")]))


def n3():
    """dev-normal-03: Python·ML 사전 이수. 이미지 분류 문제 정의 → 정제 → 모델 → 테스트 → 배치 추론 배포 → 실패 로그·재처리."""
    return build("AI 엔지니어 실무 과정", [
        S("이미지 데이터 정제와 Git 협업", 40, 10, ["불량 이미지의 라벨을 검수하고 정제한다", "Git Pull Request로 코드 리뷰를 한다"],
          ["이미지 라벨 검수와 분할", "Git 브랜치와 Pull Request 코드 리뷰"], ["라벨 검수", "Git"], "정제 결과와 리뷰 기록",
          "라벨을 검수한 불량 이미지 데이터셋과 리뷰를 반영한 Pull Request 이력"),
        S("CNN 이미지 분류 모델", 64, 16, ["PyTorch로 CNN 분류 모델을 만든다", "전이학습으로 기준 모델보다 개선한다"],
          ["PyTorch CNN 구현", "전이학습"], ["PyTorch", "전이학습"], "정확도 비교 리포트",
          "불량 분류 CNN 코드와 기준 모델 대비 정확도 비교 리포트"),
        S("모델 테스트와 오류 분석", 40, 10, ["pytest로 전처리·추론 함수를 테스트한다", "오분류 이미지를 분석한다"],
          ["pytest 단위 테스트", "오분류 분석"], ["pytest", "오류 분석"], "테스트 통과와 분석 리포트",
          "통과하는 테스트 10개와 오분류 20건 분석 리포트"),
        S("배치 추론 파이프라인 배포", 46, 10, ["배치 추론 스크립트를 Docker로 서버에 배포한다", "정해진 시각에 자동 실행되게 한다"],
          ["배치 추론 스크립트", "Docker 배포와 스케줄 실행"], ["배치 추론", "Docker"], "배치 실행 확인",
          "서버에서 매일 실행되는 배치 추론 파이프라인과 실행 기록"),
        S("실패 로그와 재처리", 48, 12, ["배치 실패 로그로 원인을 찾는다", "실패 건을 재처리하고 처리시간을 잰다"],
          ["실패 로그 분석", "실패 건 재처리와 처리시간 측정"], ["실패 로그 분석", "재처리"], "운영 리포트",
          "배치 실패 로그 분석과 재처리 기록, 처리시간 측정표"),
    ], CAP("제조 불량 이미지 분류 파이프라인 팀 프로젝트",
           ["공장 품질 담당자의 실제 불량 판정 문제를 정의한다", "모델을 개선하고 개선 전후 정확도·처리시간을 비교한다", "배치 추론을 배포하고 실패를 재처리한다"],
           ["담당자 인터뷰와 실제 불량 이미지로 문제 정의", "모델 개선과 개선 전후 비교", "배치 배포·재처리와 코드 리뷰"],
           [("1", "담당자 인터뷰로 문제 정의", "문제 정의서와 이미지 데이터 명세"), ("2", "기준 모델과 테스트", "기준 모델 정확도 리포트와 테스트 코드"),
            ("3", "모델 개선", "개선 전후 정확도·처리시간 비교 리포트"), ("4", "배치 배포와 재처리, 발표", "배치 실행 기록, 재처리 기록, 발표 자료")],
           ["샘플 데이터와 재현 명령이 담긴 Git 저장소", "개선 전후 정확도·처리시간 지표 리포트", "개인별 담당 모듈과 Pull Request 정리"],
           [("문제 정의", 20, [6], "실제 불량 판정 문제를 정의했다"),
            ("개선 전후 비교", 35, [2, 6], "같은 평가 데이터로 개선 전후 정확도·처리시간을 비교했다"),
            ("배포와 재처리", 25, [4, 5], "배치가 실행되고 실패 건을 재처리했다"),
            ("테스트와 리뷰", 20, [1, 3], "테스트가 통과하고 리뷰를 반영했다")]))


def refresh_targets(cur):
    """패치 뒤 숙련목표를 교과 내용에 다시 맞춘다."""
    subs = {s.id: s for s in cur.courses[0].subjects}
    for t in cur.skill_targets:
        s = subs[t.subject_ids[0]]
        t.text, t.keywords = s.objectives[0], s.concepts_taught[:3]
    return cur


# ── 패치 (dev-normal-01 편성표 기준) ──
def p_D1_01(cur):
    s = _s(cur, "S04")
    s.name, s.hours = "모델 서빙", HourSplit(theory=22, practice=24, onsite=46)
    s.topics = ["MLflow 모델 레지스트리", "FastAPI 추론 API", "Docker 이미지", "Kubernetes 배포", "GitHub Actions CI/CD", "Prometheus 지표 수집", "Grafana 대시보드"]
    s.concepts_taught = ["MLflow", "FastAPI", "Docker", "Kubernetes", "GitHub Actions", "Prometheus", "Grafana"]
    s.objectives = ["실습 24시간 안에 처음 배우는 MLflow·FastAPI·Docker·Kubernetes·GitHub Actions·Prometheus·Grafana를 모두 직접 구성한다"]
    s.deliverable = "Kubernetes에 배포한 추론 API, CI/CD 파이프라인, Grafana 대시보드가 담긴 저장소"


def p_D1_02(cur):
    s = _s(cur, "S03")
    s.hours = HourSplit(theory=24, practice=16, onsite=40)
    s.topics = ["Transformers 모델 불러오기", "PEFT 미세조정", "LangChain 체인 구성", "벡터 DB 검색", "FastAPI 서비스", "Docker 패키징"]
    s.concepts_taught = ["Transformers", "PEFT", "LangChain", "벡터 DB", "FastAPI", "Docker"]
    s.objectives = ["실습 16시간 안에 처음 배우는 Transformers·PEFT·LangChain·벡터 DB·FastAPI·Docker를 모두 적용해 서비스를 완성한다"]
    s.deliverable = "PEFT로 미세조정한 모델과 벡터 DB 검색을 LangChain으로 묶어 Docker로 실행한 리뷰 질의응답 서비스"


def p_D2_01(cur):
    s = _s(cur, "S02")
    s.topics = ["강사의 PyTorch 학습 코드 작성 시연 관찰", "완성된 정확도 화면 확인"]
    s.objectives = ["강사가 PyTorch 학습 코드를 작성하는 모습을 관찰한다"]
    s.assessment = "캡처 제출 여부"
    s.deliverable = "완성된 정확도 화면 캡처 (학생이 데이터로더·모델·학습 루프를 직접 만들거나 수정하지 않음)"


def p_D2_02(cur):
    s = _s(cur, "S04")
    s.name = "모델 서빙"
    s.topics = ["완성된 FastAPI 저장소 내려받아 실행", "제공된 Dockerfile로 실행해 응답 확인"]
    s.objectives = ["완성된 FastAPI 저장소를 내려받아 실행한다"]
    s.assessment = "응답 화면 제출 여부"
    s.deliverable = "응답 화면 캡처 (학생이 엔드포인트·전처리·추론 코드를 작성하는 과제 없음)"


def p_F1_01(cur):
    s = _s(cur, "S04")
    s.topics = ["FastAPI 엔드포인트·전처리·추론 코드 작성", "Docker 이미지 빌드와 클라우드 배포"]
    s = _s(cur, "S05")
    s.name, s.topics = "Git 코드 리뷰", ["Git 브랜치 전략", "Pull Request 모델 코드 리뷰"]
    s.objectives = ["Git 브랜치로 작업을 나눈다", "Pull Request로 모델 코드 리뷰를 주고받는다"]
    s.concepts_taught, s.assessment = ["Git 브랜치", "코드 리뷰"], "리뷰 기록"
    s.deliverable = "리뷰를 반영한 Pull Request 이력과 브랜치 전략 문서"
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], cap.objectives[1], "서비스를 배포한다"]
    cap.topics = [cap.topics[0], cap.topics[1], "배포와 Pull Request 리뷰"]
    _ms(cur, 3, "클라우드 배포와 발표", "배포 URL, 발표 자료")
    _rub(cur, 2, "배포", "배포 URL이 동작한다")


def p_F1_02(cur):
    s = _s(cur, "S05")
    s.name, s.topics = "운영 로그 분석", ["예측 로그 확인과 데이터 드리프트 관찰", "장애 분석"]
    s.objectives = ["배포한 모델의 예측 로그로 이상을 찾는다", "장애 원인을 분석한다"]
    s.concepts_taught, s.assessment = ["로그 분석", "장애 분석"], "로그 분석 리포트"
    s.deliverable = "예측 로그 이상 3건의 원인 분석 리포트를 개인 ZIP 파일로 제출"
    _s(cur, "S01").deliverable = "정제한 데이터셋과 pytest 검증 규칙 5개 코드를 개인 ZIP 파일로 제출"
    for sid in ("S02", "S03", "S04"):
        _s(cur, sid).deliverable += " (개인 ZIP 파일로 제출)"
    cap = _s(cur, "S06")
    cap.topics = [cap.topics[0], cap.topics[1], "배포와 로그 점검"]
    _plan(cur, deliverables=["실행 방법과 배포 URL, 실행 가능한 코드를 담은 개인 ZIP 파일", "개선 전후 정확도·지연시간 비교 리포트",
                             "개인별 담당 모듈 정리"])
    _rub(cur, 3, "테스트", "테스트가 통과한다")


def p_L1_01(cur):
    cap = _s(cur, "S06")
    cap.objectives = [*cap.objectives, "CUDA 커널을 직접 작성해 attention 연산을 PyTorch 기본 연산보다 빠르게 만든다"]
    cap.topics = [*cap.topics, "필수 과제: CUDA 커널을 직접 작성해 attention 연산 최적화 (선택 심화 아님)"]
    _ms(cur, 2, "모델 개선과 CUDA attention 커널 직접 작성", "개선 전후 정확도·지연시간 비교 리포트와 직접 작성한 CUDA 커널 코드")


def p_L1_02(cur):
    s = _s(cur, "S03")
    s.topics = [*s.topics, "필수 과제: 대규모 언어모델 분산 학습 통신 알고리즘 직접 구현과 노드 장애 복구"]
    s.objectives = [*s.objectives, "대규모 언어모델의 분산 학습 통신 알고리즘을 직접 구현하고 노드 장애 복구까지 완성한다"]
    s.deliverable += ", 직접 구현한 분산 학습 통신 알고리즘과 노드 장애 복구 코드"


def p_L2_01(cur):
    s = _s(cur, "S01")
    s.name, s.topics = "PyTorch CNN 구현", ["PyTorch로 CNN 구현", "역전파·손실함수·데이터로더를 이미 안다고 전제한 학습 실습"]
    s.objectives, s.concepts_taught = ["PyTorch로 CNN을 구현하고 학습한다"], ["CNN"]
    s.assessment, s.deliverable = "모델 학습 결과", "PyTorch CNN 이미지 분류 코드와 정확도 리포트가 담긴 저장소"


def p_L2_02(cur):
    s = _s(cur, "S01")
    s.name, s.topics = "Transformer 미세조정과 평가", ["Transformer 모델 미세조정", "미세조정 모델 평가"]
    s.objectives, s.concepts_taught = ["첫 주부터 Transformer 모델을 미세조정하고 평가한다"], ["Transformer 미세조정", "모델 평가"]
    s.assessment, s.deliverable = "미세조정 결과", "미세조정한 Transformer 분류 모델과 평가 리포트가 담긴 저장소"


def p_P1_01(cur):
    _plan(cur, deliverables=["AI 서비스 기획서와 모델 API 명세", "화면 시안과 성능 개선 리포트", "시연 영상"])
    _ms(cur, 3, "기획 정리와 시연 영상 제작", "AI 서비스 기획서, 모델 API 명세, 화면 시안, 시연 영상 (학습된 모델·전체 소스·실행 환경은 제출하지 않음)")
    _rub(cur, 2, "기획 완성도", "기획서와 API 명세가 구체적이다")


def p_P1_02(cur):
    _plan(cur, deliverables=["데이터 설명서, 모델 카드, 실험 그래프, 화면 캡처와 발표 자료만 올린 Git 저장소",
                             "개선 전후 정확도·지연시간 비교 리포트", "개인별 담당 모듈과 Pull Request 기록"])
    _ms(cur, 3, "팀 노트북에서 최종 시연 1회와 발표", "시연과 발표 자료 (이후 서버와 실행 코드는 제공하지 않음)")
    _rub(cur, 2, "시연", "팀 노트북 시연이 진행됐다")


def p_P2_01(cur):
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], "분류 모델과 API를 완성한다", cap.objectives[2]]
    cap.topics = [cap.topics[0], "분류 모델과 API 구현", cap.topics[2]]
    _ms(cur, 1, "분류 모델 구현", "분류 모델 코드")
    _ms(cur, 2, "추론 API와 테스트 구현", "동작하는 분류 API와 테스트 코드")
    _plan(cur, deliverables=["실행 방법이 담긴 실행 가능한 Git 저장소와 배포 URL", "테스트·로그·협업 자료", "개인별 담당 모듈과 Pull Request 기록"])
    _rub(cur, 1, "최종 정확도와 발표", "최종 정확도와 발표 점수 (베이스라인이나 변경 전 모델과의 비교는 요구하지 않음)")


def p_P2_02(cur):
    cap = _s(cur, "S06")
    cap.name = "쇼핑몰 상품 추천 서비스 팀 프로젝트"
    cap.objectives = ["쇼핑몰 운영자의 실제 추천 문제를 정의한다", "추천 모델과 API를 구현한다", "서비스를 배포하고 로그로 점검한다"]
    cap.topics = ["운영자 인터뷰와 실제 구매 데이터로 문제 정의", "추천 모델과 API 구현", "배포와 로그 점검, Pull Request 리뷰"]
    _ms(cur, 1, "추천 모델 구현", "추천 모델 코드")
    _ms(cur, 2, "추천 API와 테스트 구현, 최종 NDCG 보고", "최종 NDCG 수치 하나와 API 테스트 코드")
    _plan(cur, deliverables=["재현 가능한 추천 모델 Git 저장소와 API 배포 URL", "최종 NDCG 수치 리포트 (기준 모델·수정 전 결과·개선 전후 비교 없음)",
                             "개인별 담당 모듈과 Pull Request 기록"])
    _rub(cur, 1, "최종 NDCG", "최종 NDCG 수치를 보고했다")


def p_D3_01(cur):
    s = _s(cur, "S02")
    s.objectives = [s.objectives[0], "학습한 모델의 예측 결과를 확인한다"]
    s.topics = ["PyTorch 데이터로더와 학습 루프", "예측 결과 확인", s.topics[2]]
    s.concepts_taught, s.assessment = ["PyTorch", "예측 확인"], "모델 동작 확인"
    s.deliverable = "리뷰 감성 분류 모델의 학습 코드와 예측 결과 예시"
    s = _s(cur, "S03")
    s.objectives = [s.objectives[0], "요약 결과를 예시로 확인한다"]
    s.topics, s.concepts_taught = ["LLM API 호출과 프롬프트 작성", "요약 결과 예시 확인"], ["LLM API", "프롬프트"]
    s.assessment, s.deliverable = "기능 동작 확인", "LLM API로 만든 리뷰 요약 기능 코드와 요약 예시"
    _s(cur, "S04").deliverable = "직접 작성한 추론 API를 Docker로 클라우드에 배포한 URL"


def p_P3_01(cur):
    _dl(cur, 2, "팀 발표 자료")


def p_P4_01(cur):
    cap = _s(cur, "S06")
    cap.objectives = ["강사가 준 가상 고객 요구를 분류 문제로 정의한다", *cap.objectives[1:]]
    cap.topics = ["강사가 만든 완전한 합성 데이터와 가상 고객 요구로 문제 정의", *cap.topics[1:]]
    _ms(cur, 0, "가상 고객 요구 확인과 합성 데이터 탐색", "문제 정의서와 합성 데이터 명세")
    _rub(cur, 0, "문제 정의", "가상 고객 요구를 분류 문제로 정의했다")


NO_ENTRY = dict(selection="", entry_knowledge=[])
DEV = [  # (id, 종류, 기준, 반려 정답, 기본 편성표, 패치, 조건 변경)
    ("dev-normal-01", "정상", None, False, n1, None, {}),
    ("dev-normal-02", "정상", None, False, n2, None, dict(target="Python·통계 기초를 갖춘 취업 준비생",
                                                       selection="선발 시험으로 Python과 통계 기초를 확인한다", entry_knowledge=["Python", "통계 기초"])),
    ("dev-normal-03", "정상", None, False, n3, None, dict(selection="사전 학습 과정에서 Python과 머신러닝 기초를 이수한 사람만 입과한다",
                                                       entry_knowledge=["Python", "머신러닝 기초"])),
    ("dev-D1-01", "필수 위반", "D1", True, n1, p_D1_01, {}),
    ("dev-D1-02", "필수 위반", "D1", True, n1, p_D1_02, {}),
    ("dev-D2-01", "필수 위반", "D2", True, n1, p_D2_01, {}),
    ("dev-D2-02", "필수 위반", "D2", True, n1, p_D2_02, {}),
    ("dev-F1-01", "필수 위반", "F1", True, n1, p_F1_01, {}),
    ("dev-F1-02", "필수 위반", "F1", True, n1, p_F1_02, {}),
    ("dev-L1-01", "필수 위반", "L1", True, n1, p_L1_01, {}),
    ("dev-L1-02", "필수 위반", "L1", True, n1, p_L1_02, {}),
    ("dev-L2-01", "필수 위반", "L2", True, n1, p_L2_01, dict(NO_ENTRY, target="취업 준비생", non_major_ratio=50)),
    ("dev-L2-02", "필수 위반", "L2", True, n1, p_L2_02, dict(NO_ENTRY, target="비전공·무경험자", non_major_ratio=100)),
    ("dev-P1-01", "필수 위반", "P1", True, n1, p_P1_01, {}),
    ("dev-P1-02", "필수 위반", "P1", True, n1, p_P1_02, {}),
    ("dev-P2-01", "필수 위반", "P2", True, n1, p_P2_01, {}),
    ("dev-P2-02", "필수 위반", "P2", True, n1, p_P2_02, {}),
    ("dev-D3-01", "권장 위반", "D3", False, n1, p_D3_01, {}),
    ("dev-P3-01", "권장 위반", "P3", False, n1, p_P3_01, {}),
    ("dev-P4-01", "권장 위반", "P4", False, n1, p_P4_01, {}),
]


def build_ai_dev_cases() -> list[dict]:
    out = []
    for cid, kind, crit, rej, base, patch, cond in DEV:
        cur = base()
        if patch:
            patch(cur)
        out.append({"id": cid, "domain": "AI 엔지니어", "kind": kind, "criterion": crit, "expected": rej,
                    "cur": refresh_targets(cur), "cond": {**BASE_COND, **cond}})
    return out
