"""사용자가 설계한 AI 엔지니어 블라인드 평가셋 (ai-engineer-work-agent-blind-v1, 37사례)을 실제 편성표로 만든다.

- 사례에는 id·직무·편성표·과정 조건만 담는다. 정답(종류·기준·반려 여부)은 data/eval/practitioner/blind_v1_labels.json에 따로 두고
  검토가 모두 끝난 뒤 merge_labels()로만 합친다.
- 정상 사례는 패치가 그리는 과정이 서로 달라 편성표를 따로 쓰거나 개발셋 편성표(n1·n2·n3)를 조정한다.
- 나머지는 n1(또는 패치 내용에 맞는 n2·n3)에 curriculum_patch를 실제 문구로 반영하고, 숙련목표를 교과에 다시 맞춘다.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.core.models import HourSplit
from practitioner_devset import CAP, S, _dl, _ms, _plan, _rub, _s, build
from practitioner_devset_ai import BASE_COND, NO_ENTRY, n1, n2, n3, p_D3_01, p_F1_01, p_F1_02, p_P3_01, p_P4_01, refresh_targets

LABELS = Path(__file__).resolve().parents[2] / "data" / "eval" / "practitioner" / "blind_v1_labels.json"


# ── 정상 사례 편성표 ──
def e01():
    """Python·ML 선발. 데이터 검증 → 모델 학습 → 실험 추적 → API·컨테이너·배포 → 예측 로그 분석. 재현 명령·배포 주소·개선 전후·개인 PR."""
    cur = n1()
    s = _s(cur, "S03")
    s.name, s.topics = "실험 추적과 모델 개선", ["MLflow 실험 기록", "하이퍼파라미터 개선 실험"]
    s.objectives = ["MLflow로 학습 실험을 기록한다", "실험을 비교해 기준 모델보다 개선한다"]
    s.concepts_taught, s.assessment = ["MLflow", "하이퍼파라미터 튜닝"], "실험 기록 평가"
    s.deliverable = "MLflow 실험 기록 10회와 기준 모델 대비 정확도 개선 비교표"
    _dl(cur, 0, "재현 명령과 배포 주소가 담긴 Git 저장소")
    return cur


def e02():
    """Python·통계 이수자. 추천 모델 구현 → 오프라인 평가 → API 테스트 → 배포·오류 추적 → Git 리뷰. 접속 주소·소스·NDCG 개선 비교·개인 기여."""
    return build("AI 엔지니어 실무 과정", [
        S("데이터 준비와 Git 협업", 40, 10, ["구매 로그를 정제하고 학습·평가 기간으로 나눈다", "Git Pull Request로 코드 리뷰를 한다"],
          ["구매 로그 정제와 기간 분할", "Git 브랜치와 Pull Request 코드 리뷰"], ["데이터 정제", "Git"], "정제 결과와 리뷰 기록",
          "정제한 구매 로그와 리뷰를 반영한 Pull Request 이력이 담긴 저장소"),
        S("추천 모델 구현", 64, 16, ["협업 필터링 추천 모델을 직접 구현한다", "인기순 기준 모델과 비교한다"],
          ["협업 필터링 구현", "인기순 기준 모델"], ["협업 필터링", "기준 모델"], "모델 동작과 비교 리포트",
          "직접 구현한 협업 필터링 모델 코드와 인기순 기준 모델 비교 리포트"),
        S("추천 오프라인 평가", 40, 10, ["NDCG·Recall로 추천 품질을 잰다", "평가 기간 데이터로 오류를 분석한다"],
          ["NDCG·Recall 계산", "추천 오류 분석"], ["NDCG", "오프라인 평가"], "평가 리포트",
          "평가 기간 데이터로 계산한 NDCG·Recall 표와 추천 오류 분석 리포트"),
        S("추천 API와 테스트", 46, 10, ["FastAPI로 추천 API를 만든다", "pytest로 API를 테스트한다"],
          ["FastAPI 추천 API", "pytest API 테스트"], ["FastAPI", "pytest"], "테스트 통과 여부",
          "추천 API 코드와 통과하는 API 테스트 12개"),
        S("배포와 오류 추적", 48, 12, ["Docker로 추천 API를 클라우드에 배포한다", "오류 추적 도구로 장애 원인을 찾는다"],
          ["Docker 이미지와 클라우드 배포", "오류 추적과 장애 분석"], ["Docker", "오류 추적"], "배포 확인과 장애 리포트",
          "배포한 추천 API 주소와 오류 3건의 추적·원인 분석 리포트"),
    ], CAP("온라인 서점 도서 추천 서비스 팀 프로젝트",
           ["서점 운영자의 실제 추천 문제를 정의한다", "추천 모델을 개선하고 NDCG 개선 전후를 비교한다", "서비스를 배포하고 오류를 추적한다"],
           ["운영자 인터뷰와 실제 구매 로그로 문제 정의", "모델 개선과 NDCG 개선 전후 비교", "배포와 오류 추적, Pull Request 리뷰"],
           [("1", "운영자 인터뷰로 문제 정의", "문제 정의서와 데이터 명세"), ("2", "기준 모델과 평가", "기준 모델 NDCG 리포트"),
            ("3", "모델 개선과 API·테스트", "NDCG 개선 전후 비교 리포트와 테스트 코드"), ("4", "배포와 오류 추적, 발표", "접속 주소, 오류 추적 기록, 발표 자료")],
           ["접속 주소와 실행 방법이 담긴 소스 Git 저장소", "기준 모델 대비 NDCG 개선 전후 비교 리포트", "개인별 담당 기능과 Pull Request 기여 문서"],
           [("문제 정의", 20, [6], "실제 추천 문제를 정의했다"), ("NDCG 개선 전후 비교", 35, [2, 3, 6], "같은 평가 기간으로 NDCG 개선 전후를 비교했다"),
            ("배포와 운영", 25, [5], "접속 주소가 동작하고 오류를 추적했다"), ("테스트와 리뷰", 20, [1, 4], "테스트가 통과하고 리뷰를 반영했다")]))


def e03():
    """Python 기초부터. 문제 정의 → 데이터 정제 → 베이스라인 → 모델 검증 → 대시보드형 추론 서비스 배포 → 사용자 로그 확인."""
    return build("AI 엔지니어 실무 과정", [
        S("Python 기초와 Git", 40, 10, ["Python 문법과 함수로 데이터 처리 코드를 작성한다", "Git으로 코드를 관리하고 Pull Request 리뷰를 한다"],
          ["Python 문법·함수·자료구조", "Git 브랜치와 Pull Request 리뷰"], ["Python", "Git"], "코드 과제와 리뷰 기록",
          "Python 데이터 처리 과제 코드와 리뷰를 반영한 Pull Request 이력이 담긴 저장소"),
        S("문제 정의와 데이터 정제", 40, 10, ["실제 사용자 문제를 예측 과제로 정의한다", "Pandas로 데이터를 정제한다"],
          ["사용자 인터뷰로 문제 정의", "Pandas 정제와 결측치 처리"], ["문제 정의", "Pandas"], "정제 결과 평가",
          "문제 정의서와 정제 전후 건수를 비교한 데이터셋"),
        S("베이스라인과 모델 검증", 64, 16, ["scikit-learn으로 베이스라인 모델을 만든다", "교차검증과 평가지표로 모델을 검증한다"],
          ["머신러닝 기초와 베이스라인 모델", "교차검증과 평가지표"], ["scikit-learn", "교차검증"], "검증 리포트",
          "베이스라인 대비 교차검증 F1 비교 리포트와 모델 코드"),
        S("대시보드형 추론 서비스 배포", 46, 10, ["Streamlit으로 추론 대시보드를 만든다", "클라우드에 배포한다"],
          ["Streamlit 추론 화면", "클라우드 배포"], ["Streamlit", "클라우드 배포"], "배포 주소 동작 확인",
          "클라우드에 배포한 추론 대시보드 주소와 응답 시간 측정표"),
        S("사용자 로그 확인과 개선", 48, 12, ["사용자 로그로 사용 패턴과 오류를 확인한다", "로그를 근거로 서비스를 고친다"],
          ["사용자 로그 확인", "로그 기반 오류 수정"], ["사용자 로그", "오류 수정"], "로그 분석 리포트",
          "사용자 로그 분석 리포트와 수정한 코드의 Pull Request"),
    ], CAP("지역 카페 매출 예측 서비스 팀 프로젝트",
           ["카페 사장님의 실제 발주 문제를 정의한다", "모델을 개선하고 지표 개선 전후를 비교한다", "서비스를 배포하고 사용자 로그로 점검한다"],
           ["인터뷰와 실제 매출 데이터로 문제 정의", "모델 개선과 개선 전후 비교", "배포와 로그 점검, 코드 리뷰"],
           [("1", "인터뷰로 문제 정의", "문제 정의서"), ("2", "베이스라인", "베이스라인 지표 리포트"),
            ("3", "모델 개선", "지표 개선 전후 비교 리포트"), ("4", "배포와 로그 점검, 발표", "서비스 주소, 로그 점검 기록, 발표 자료")],
           ["실행 가능한 서비스 주소와 Git 저장소", "베이스라인 대비 지표 개선 리포트", "개인별 담당 기능과 Pull Request 정리"],
           [("문제 정의", 20, [2, 6], "실제 문제를 예측 과제로 정의했다"), ("지표 개선 전후 비교", 35, [3, 6], "같은 검증 데이터로 개선 전후를 비교했다"),
            ("배포와 로그", 25, [4, 5], "서비스가 동작하고 로그로 점검했다"), ("리뷰", 20, [1], "리뷰를 반영했다")]))


def e04():
    """Python·딥러닝 기초 사전 이수. 이미지 모델 → 데이터 테스트 → 배치 추론 컨테이너 배포 → 실패 로그 → PR 리뷰. 저장소와 처리시간 개선 보고서."""
    cur = n3()
    _dl(cur, 1, "처리시간 개선 전후 보고서")
    return cur


def e05():
    """Python·ML 선발. 텍스트 분류 → API 연동 → 테스트 → 내부 배포 → 오류 로그. 평가용 API 주소·테스트 계정·개선 전후 지연시간·개인 PR."""
    return build("AI 엔지니어 실무 과정", [
        S("텍스트 데이터 준비와 Git 협업", 40, 10, ["고객 문의 텍스트를 정제한다", "Git Pull Request로 코드 리뷰를 한다"],
          ["텍스트 정제와 라벨 검수", "Git 브랜치와 Pull Request 리뷰"], ["텍스트 정제", "Git"], "정제 결과와 리뷰 기록",
          "라벨을 검수한 문의 데이터셋과 리뷰를 반영한 Pull Request 이력"),
        S("텍스트 분류 모델", 64, 16, ["PyTorch로 텍스트 분류 모델을 만든다", "기준 모델과 F1을 비교한다"],
          ["PyTorch 텍스트 분류", "기준 모델 대비 F1 비교"], ["PyTorch", "텍스트 분류"], "F1 비교 리포트",
          "문의 분류 모델 코드와 기준 모델 대비 F1 비교 리포트"),
        S("API 연동과 테스트", 40, 10, ["FastAPI로 분류 API를 만들어 상담 시스템과 연동한다", "pytest로 API를 테스트한다"],
          ["FastAPI 분류 API와 연동", "pytest API 테스트"], ["FastAPI", "pytest"], "테스트 통과 여부",
          "상담 시스템과 연동한 분류 API 코드와 통과하는 테스트 10개"),
        S("내부 배포", 46, 10, ["Docker로 사내 서버에 배포한다", "응답 지연시간을 잰다"],
          ["Docker 이미지와 사내 서버 배포", "지연시간 측정"], ["Docker", "내부 배포"], "배포 확인",
          "사내 서버에 배포한 API 주소와 지연시간 측정표"),
        S("오류 로그 분석", 48, 12, ["오류 로그로 장애 원인을 찾는다", "지연시간 병목을 찾아 고친다"],
          ["오류 로그 분석", "지연시간 병목 개선"], ["오류 로그", "병목 개선"], "장애 리포트",
          "오류 로그 3건 원인 분석과 병목 개선 전후 지연시간 비교"),
    ], CAP("고객 문의 자동 분류 서비스 팀 프로젝트",
           ["상담팀의 실제 문의 분류 문제를 정의한다", "모델과 API를 개선하고 개선 전후 지연시간을 비교한다", "내부 배포하고 오류 로그로 점검한다"],
           ["상담팀 인터뷰와 실제 문의 데이터로 문제 정의", "모델·API 개선과 개선 전후 비교", "내부 배포와 오류 로그 점검, 코드 리뷰"],
           [("1", "상담팀 인터뷰로 문제 정의", "문제 정의서"), ("2", "기준 모델과 API", "기준 F1·지연시간 리포트"),
            ("3", "개선", "개선 전후 F1·지연시간 비교 리포트"), ("4", "내부 배포와 발표", "평가용 API 주소와 테스트 계정, 오류 로그 점검 기록, 발표 자료")],
           ["평가용 API 주소와 테스트 계정, 실행 방법이 담긴 Git 저장소", "개선 전후 F1·지연시간 비교 리포트", "개인별 Pull Request 목록"],
           [("문제 정의", 20, [6], "실제 문의 분류 문제를 정의했다"), ("개선 전후 비교", 35, [2, 6], "같은 조건으로 개선 전후 지연시간과 F1을 비교했다"),
            ("배포와 운영", 25, [4, 5], "평가용 주소로 접속되고 오류 로그를 분석했다"), ("테스트와 리뷰", 20, [1, 3], "테스트가 통과하고 리뷰를 반영했다")]))


def e06():
    """Python·SQL 입과 시험. 수집 → 특징 생성 → 학습 데이터 검증 → 모델 학습 → 스케줄링 → 드리프트 경보·재학습. 샘플 데이터·실행 절차 저장소."""
    return build("AI 엔지니어 실무 과정", [
        S("데이터 수집과 Git 협업", 40, 10, ["SQL과 API로 판매 데이터를 수집한다", "Git Pull Request로 코드 리뷰를 한다"],
          ["SQL·API 수집 스크립트", "Git 브랜치와 Pull Request 리뷰"], ["데이터 수집", "Git"], "수집 결과와 리뷰 기록",
          "판매 데이터 수집 스크립트와 리뷰를 반영한 Pull Request 이력"),
        S("특징 생성", 46, 12, ["시간·매장 특징을 만든다", "특징 생성 코드를 함수로 정리한다"],
          ["시간·매장 특징 생성", "특징 생성 함수화"], ["특징 생성", "특징 함수화"], "특징 테이블 평가",
          "특징 20개를 만든 특징 테이블과 생성 코드"),
        S("학습 데이터 검증", 40, 10, ["pytest로 학습 데이터 검증 규칙을 작성한다", "검증 실패를 기록한다"],
          ["pytest 데이터 검증 규칙", "검증 실패 기록"], ["pytest", "데이터 검증"], "검증 통과 여부",
          "학습 데이터 검증 테스트 10개와 실패 기록"),
        S("머신러닝 모델 학습", 64, 16, ["머신러닝 기초를 익히고 수요 예측 모델을 학습한다", "교차검증으로 기준 모델보다 개선한다"],
          ["머신러닝 기초와 회귀 모델", "교차검증과 기준 모델 대비 개선"], ["scikit-learn", "교차검증"], "MAE 비교 리포트",
          "기준 모델 대비 교차검증 MAE 비교 리포트와 학습 코드"),
        S("스케줄링과 드리프트 경보·재학습", 48, 12, ["Airflow로 학습 파이프라인을 서버에 배포해 정기 실행한다", "드리프트 경보를 설정하고 재학습한다"],
          ["Airflow 스케줄 배포", "드리프트 경보와 재학습"], ["Airflow", "드리프트 경보"], "운영 리포트",
          "서버에서 정기 실행되는 파이프라인, 드리프트 경보 기록과 재학습 전후 MAE"),
    ], CAP("편의점 수요 예측 재학습 파이프라인 팀 프로젝트",
           ["점포 발주 담당자의 실제 수요 예측 문제를 정의한다", "재학습 전후 MAE를 비교한다", "파이프라인을 배포하고 드리프트를 감시한다"],
           ["담당자 인터뷰와 실제 판매 데이터로 문제 정의", "모델 개선과 재학습 전후 비교", "스케줄 배포와 드리프트 경보, 코드 리뷰"],
           [("1", "인터뷰로 문제 정의", "문제 정의서"), ("2", "수집·특징·검증", "특징 테이블과 검증 테스트"),
            ("3", "모델과 재학습", "기준 모델 대비 개선 전후 MAE 리포트"), ("4", "배포와 드리프트 경보, 발표", "실행 기록, 경보 기록, 발표 자료")],
           ["샘플 데이터와 실행 절차가 담긴 Git 저장소", "기준 모델 대비 개선 전후 MAE 리포트", "개인별 담당 작업과 Pull Request 정리"],
           [("문제 정의", 20, [6], "실제 문제를 정의했다"), ("개선 전후 비교", 35, [4, 6], "같은 검증 기간으로 개선 전후 MAE를 비교했다"),
            ("운영", 25, [5], "파이프라인이 정기 실행되고 드리프트 경보가 동작한다"), ("검증과 리뷰", 20, [1, 3], "검증 테스트가 통과하고 리뷰를 반영했다")]))


# ── 위반·권장·경계 패치 ──
def _tools(cur, sid, name, theory, practice, topics, concepts, objective, deliverable):
    s = _s(cur, sid)
    s.name, s.hours = name, HourSplit(theory=theory, practice=practice, onsite=theory + practice)
    s.topics, s.concepts_taught, s.objectives, s.deliverable = topics, concepts, [objective], deliverable


def p07(cur):
    _tools(cur, "S04", "추천 모델 서빙", 26, 20,
           ["MLflow 모델 레지스트리", "Feast 피처 스토어", "FastAPI 추천 API", "Docker 이미지", "Kubernetes 배포", "Argo CD 배포 자동화"],
           ["MLflow", "Feast", "FastAPI", "Docker", "Kubernetes", "Argo CD"],
           "실습 20시간 안에 처음 배우는 MLflow·Feast·FastAPI·Docker·Kubernetes·Argo CD를 모두 직접 구성해 추천 서비스를 완성한다",
           "Kubernetes에 Argo CD로 배포한 추천 서비스와 Feast 피처 스토어 설정이 담긴 저장소")


def p08(cur):  # 패치는 S02를 말하지만 기본 편성표에서 데이터 교과는 S01이라 S01에 반영
    _tools(cur, "S01", "학습 데이터 파이프라인", 24, 16, ["pandas 정제", "Polars 대용량 처리", "DuckDB 집계", "dbt 변환 모델", "Airflow 스케줄링"],
           ["pandas", "Polars", "DuckDB", "dbt", "Airflow"],
           "실습 16시간 동안 처음 배우는 pandas·Polars·DuckDB·dbt·Airflow를 모두 학습 데이터 파이프라인에 적용한다",
           "pandas·Polars·DuckDB·dbt·Airflow로 만든 학습 데이터 파이프라인 저장소")


def p09(cur):
    _tools(cur, "S03", "생성형 AI 서비스", 16, 24, ["Transformers 모델 불러오기", "PEFT 미세조정", "LangChain 체인", "벡터 DB 검색", "FastAPI 서비스", "GitHub Actions 자동 배포"],
           ["Transformers", "PEFT", "LangChain", "벡터 DB", "FastAPI", "GitHub Actions"],
           "실습 24시간에 처음 배우는 Transformers·PEFT·LangChain·벡터 DB·FastAPI·GitHub Actions를 모두 적용한 AI 서비스를 완성한다",
           "PEFT 미세조정 모델과 벡터 DB 검색을 LangChain으로 묶고 GitHub Actions로 배포한 리뷰 질의응답 서비스")


def p10(cur):
    s = _s(cur, "S02")
    s.topics = ["강사의 PyTorch 분류 모델 작성 시연", "시연 명령 메모", "완성된 정확도 화면 확인"]
    s.objectives, s.assessment = ["강사가 PyTorch 분류 모델을 작성하는 과정을 보고 명령을 메모한다"], "메모와 캡처 제출 여부"
    s.deliverable = "시연 명령 메모와 완성된 정확도 화면 캡처 (학생이 직접 만드는 파일이나 실행 결과 없음)"


def p11(cur):
    s = _s(cur, "S03")
    s.name, s.topics = "생성형 AI RAG", ["완성된 RAG 저장소 내려받아 실행", "강사와 같은 응답이 뜨는지 확인"]
    s.objectives, s.concepts_taught = ["완성된 RAG 저장소를 실행해 강사와 같은 응답이 뜨는지 확인한다"], ["RAG"]
    s.assessment = "응답 일치 확인"
    s.deliverable = "강사와 같은 응답 화면 (학생이 검색·프롬프트·평가 코드를 작성하는 과제 없음)"


def p12(cur):
    s = _s(cur, "S04")
    s.name, s.topics = "모델 서빙", ["녹화 강의: FastAPI 모델 서빙", "완성 API 코드 읽기"]
    s.objectives, s.concepts_taught = ["녹화 강의와 완성 API 코드 읽기로 모델 서빙 구조를 이해한다"], ["FastAPI"]
    s.assessment = "감상문 제출 여부"
    s.deliverable = "완성 API 코드 설명 감상문 (엔드포인트 작성·수정·실행은 요구하지 않음)"


def p13(cur):
    p_F1_01(cur)
    cap = _s(cur, "S06")
    cap.topics[0] = "운영자 인터뷰로 사용자 요구 조사"


def p14(cur):
    p_F1_02(cur)
    for s in cur.courses[0].subjects:
        s.deliverable = s.deliverable.replace("개인 ZIP 파일로 제출", "개인 파일로 제출")
    _plan(cur, deliverables=[d.replace("개인 ZIP 파일", "개인 제출 파일") for d in _s(cur, "S06").project_plan.deliverables])
    s = _s(cur, "S03")
    s.topics = [*s.topics, "요약 품질 통계 검증"]


def p15(cur):
    s = _s(cur, "S04")
    s.name, s.topics = "모델 서빙", ["FastAPI 엔드포인트·전처리·추론 코드 작성", "로컬 환경에서 API 실행과 테스트"]
    s.objectives, s.concepts_taught = ["FastAPI로 추론 API를 직접 만든다", "로컬 환경에서 API를 실행하고 테스트한다"], ["FastAPI", "API 테스트"]
    s.assessment, s.deliverable = "로컬 실행 확인", "로컬에서 실행되는 추론 API 코드와 응답 지연시간 측정표"
    s = _s(cur, "S05")
    s.objectives = ["로컬 실행에서 남긴 예측 로그로 이상을 찾는다", s.objectives[1]]
    s.topics = ["로컬 실행 예측 로그 분석", "Git 브랜치와 Pull Request 모델 코드 리뷰"]
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], cap.objectives[1], "로컬 실행 결과의 예측 로그를 점검한다"]
    cap.topics = [cap.topics[0], cap.topics[1], "로컬 실행과 예측 로그 점검, Pull Request 리뷰"]
    _ms(cur, 3, "로컬 실행 점검과 예측 로그 분석, 발표", "로컬 실행 기록, 예측 로그 분석, 발표 자료")
    _dl(cur, 0, "실행 방법이 담긴 Git 저장소 (로컬 실행)")
    _rub(cur, 2, "로컬 실행과 로그 점검", "저장소가 로컬에서 실행되고 예측 로그로 이상을 분석했다")


def p16(cur):
    cap = _s(cur, "S06")
    cap.objectives = [*cap.objectives, "Transformer attention CUDA 커널을 직접 작성하고 메모리 접근을 최적화해 PyTorch 기본 연산보다 빠르게 만든다"]
    cap.topics = [*cap.topics, "필수 과제: attention CUDA 커널 직접 작성과 메모리 접근 최적화"]
    _ms(cur, 2, "모델 개선과 attention CUDA 커널 최적화", "개선 전후 비교 리포트와 직접 작성한 CUDA 커널 코드")


def p17(cur):
    s = _s(cur, "S02")
    s.topics = [*s.topics, "필수 실습: 대규모 모델 파이프라인 병렬화 스케줄러 직접 구현과 노드 장애 처리 (선택 심화 아님)"]
    s.objectives = [*s.objectives, "대규모 모델의 파이프라인 병렬화 스케줄러를 직접 구현하고 노드 장애 상황까지 처리한다"]
    s.deliverable += ", 직접 구현한 파이프라인 병렬화 스케줄러 코드"


def p18(cur):
    s = _s(cur, "S02")
    s.topics = [*s.topics, "필수 과제: 딥러닝 프레임워크 자동 미분 엔진 직접 구현과 연산 그래프 최적화"]
    s.objectives = [*s.objectives, "딥러닝 프레임워크의 자동 미분 엔진을 직접 구현하고 연산 그래프를 최적화한다"]
    s.deliverable += ", 직접 구현한 자동 미분 엔진과 그래프 최적화 코드"


def p19(cur):
    s = _s(cur, "S01")
    s.name, s.topics = "실험 추적", ["MLflow로 기존 PyTorch 학습 코드 추적", "실험 기록 비교"]
    s.objectives, s.concepts_taught = ["첫 주부터 MLflow로 기존 PyTorch 학습 코드의 실험을 추적한다"], ["MLflow"]
    s.assessment, s.deliverable = "실험 기록 확인", "MLflow 실험 기록 10회가 담긴 저장소"
    s = _s(cur, "S02")
    s.name, s.topics = "PyTorch 모델 개선", ["기존 학습 코드의 모델 구조 변경 실험", "오프라인 평가와 오류 분석"]
    s.objectives = ["기존 PyTorch 학습 코드의 모델 구조를 바꿔 기준 모델보다 개선한다", s.objectives[1]]
    s.concepts_taught = ["모델 구조 변경", "오프라인 평가"]


def p20(cur):
    s = _s(cur, "S01")
    s.name, s.topics = "Transformer 미세조정과 비동기 추론 API", ["Transformer 모델 미세조정", "비동기 추론 API 구현"]
    s.objectives, s.concepts_taught = ["첫 교과부터 Transformer를 미세조정하고 비동기 추론 API를 구현한다"], ["Transformer 미세조정", "비동기 API"]
    s.assessment, s.deliverable = "모델과 API 동작", "미세조정한 Transformer 모델과 비동기 추론 API 코드가 담긴 저장소"


def p21(cur):
    s = _s(cur, "S01")
    s.name, s.topics = "이미지 모델 구현", ["이미지 데이터로더 구현", "데이터 증강", "학습 루프와 평가 코드 구현"]
    s.objectives, s.concepts_taught = ["첫 주부터 이미지 모델의 데이터로더·증강·학습 루프·평가 코드를 구현한다"], ["데이터로더", "데이터 증강"]
    s.assessment, s.deliverable = "모델 학습 결과", "이미지 분류 모델의 데이터로더·증강·학습·평가 코드가 담긴 저장소"


def p22(cur):
    cap = _s(cur, "S06")
    cap.topics = ["사용자 조사", "AI 서비스 설계", "모델 테스트와 성능 개선"]
    _plan(cur, deliverables=["화면 시안 URL과 모델 동작 영상", "모델 테스트 결과와 성능 개선 전후 비교 리포트", "발표 자료와 개인별 담당 모듈 정리"])
    _ms(cur, 3, "화면 시안과 동작 영상 정리, 발표", "화면 시안 URL, 모델 동작 영상, 테스트 결과, 발표 자료 (학습된 모델·실행 주소·전체 소스는 제출하지 않음)")
    _rub(cur, 2, "서비스 설계와 시연", "화면 시안과 동작 영상이 서비스 흐름을 보여 준다")


def p23(cur):
    _plan(cur, deliverables=["문제 정의, 데이터 설명서, 모델 카드, 예측 화면 이미지를 올린 팀 저장소", "개선 전후 정확도·지연시간 비교 리포트",
                             "개인별 담당 모듈과 Pull Request 기록"])
    _ms(cur, 3, "발표 당일 강사 계정에서 서비스 시연", "발표 자료 (서비스는 강사 계정에서 발표 당일만 보여 주며 평가자가 접근하거나 재실행할 수 없음)")
    _rub(cur, 2, "발표 시연", "발표 당일 서비스가 시연됐다")


def p24(cur):
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], "모델 API 계약을 설계하고 외부 공개 AI 서비스로 요청 결과를 확인한다", "요청 결과를 정리해 발표한다"]
    cap.topics = [cap.topics[0], "모델 API 계약 설계", "외부 공개 AI 서비스 요청 결과 정리"]
    _ms(cur, 1, "모델 API 계약 설계", "API 계약 문서")
    _ms(cur, 2, "외부 공개 AI 서비스 요청과 응답 품질 비교", "외부 서비스 요청 결과와 프롬프트 변경 전후 정확도 비교 리포트")
    _ms(cur, 3, "결과 정리와 발표", "요청 결과 모음과 발표 자료")
    _plan(cur, deliverables=["모델 API 계약 문서와 외부 공개 AI 서비스 요청 결과 (팀이 학습·구현한 모델·서버와 실행 가능한 코드는 포함하지 않음)",
                             "프롬프트 변경 전후 정확도 비교 리포트", "개인별 담당 작업 정리"])
    _rub(cur, 2, "API 계약", "API 계약이 구체적이다")
    _rub(cur, 3, "결과 정리", "요청 결과가 정리됐다")


def p25(cur):
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], "모델을 완성하고 정확도와 지연시간을 기록한다", cap.objectives[2]]
    cap.topics = [cap.topics[0], "모델 완성과 성능 기록", cap.topics[2]]
    _ms(cur, 1, "모델 구현", "모델 코드")
    _ms(cur, 2, "추론 API와 테스트 구현", "추론 API와 테스트 코드")
    _plan(cur, deliverables=["재현 가능한 모델 API Git 저장소, 테스트, 배포 주소와 운영 로그",
                             "현재 모델의 정확도와 지연시간만 기록한 최종 보고서 (기준 모델·변경 전 결과와 비교하지 않음)", "개인별 담당 모듈과 Pull Request 기록"])
    _rub(cur, 1, "최종 성능", "현재 모델의 정확도와 지연시간을 기록했다")


def p26(cur):
    cap = _s(cur, "S06")
    cap.name = "쇼핑몰 상품 추천 서비스 팀 프로젝트"
    cap.objectives = ["쇼핑몰 운영자의 실제 추천 문제를 정의한다", "추천 서비스를 완성하고 사용자 테스트를 한다", "서비스를 배포하고 로그로 점검한다"]
    cap.topics = ["운영자 인터뷰와 실제 구매 데이터로 문제 정의", "추천 서비스 구현과 사용자 테스트", "배포와 로그 점검, Pull Request 리뷰"]
    _ms(cur, 1, "추천 모델 구현", "추천 모델 코드")
    _ms(cur, 2, "추천 서비스 완성과 사용자 테스트", "동작하는 추천 서비스와 사용자 테스트 기록")
    _plan(cur, deliverables=["동작하는 추천 서비스 주소와 Git 저장소", "개선 내용을 서술한 회고 (수정 전후를 같은 지표로 측정·비교하는 자료는 요구하지 않음)",
                             "개인별 담당 모듈과 Pull Request 기록"])
    _rub(cur, 1, "서비스 완성과 회고", "추천 서비스가 동작하고 회고에 개선 내용을 서술했다")


def p27(cur):  # n3 (배치 파이프라인) 기준
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], "학습·추론 파이프라인을 완성하고 최종 처리량을 제시한다", "배치 추론을 배포하고 드리프트 경보를 설정한다"]
    cap.topics = [cap.topics[0], "파이프라인 완성과 처리량 측정", "배치 배포·드리프트 경보와 코드 리뷰"]
    _ms(cur, 2, "파이프라인 완성과 드리프트 경보", "최종 처리량 수치와 드리프트 경보 설정")
    _plan(cur, deliverables=["실행 가능한 학습·추론 파이프라인 Git 저장소와 데이터 테스트", "최종 처리량 수치 (초기 처리량이나 개선 전 설정은 남기지 않음)",
                             "드리프트 경보 기록과 개인별 Pull Request 협업 기록"])
    _rub(cur, 1, "최종 처리량", "최종 처리량을 제시했다")


def p29(cur):  # n3 기준: 교과에서 처리량·학습시간을 재지 않음
    s = _s(cur, "S05")
    s.objectives = [s.objectives[0], "실패 건을 재처리한다"]
    s.topics, s.concepts_taught = ["실패 로그 분석", "실패 건 재처리"], ["실패 로그 분석", "재처리"]
    s.deliverable = "배치 실패 로그 분석과 재처리 기록"
    s = _s(cur, "S02")
    s.deliverable = "불량 분류 CNN 코드와 예측 결과 예시"
    s.assessment = "모델 동작 확인"
    s.objectives = [s.objectives[0], "전이학습으로 모델을 만든다"]
    s = _s(cur, "S03")
    s.objectives = [s.objectives[0], "오분류 이미지를 살펴본다"]
    s.deliverable = "전처리·추론 함수 테스트 코드와 오분류 이미지 예시"
    _s(cur, "S04").deliverable = "서버에서 매일 실행되는 배치 추론 파이프라인"


def p31(cur):  # n2 기준
    cap = _s(cur, "S06")
    cap.objectives = ["실제 공공데이터로 매장 수요 예측 문제를 정의한다", *cap.objectives[1:]]
    cap.topics = ["실제 공공데이터와 담당자 인터뷰로 문제 정의", *cap.topics[1:]]
    _dl(cur, 2, "팀 발표 자료 (개인별 모델링 결정이나 기여 기록은 제출하지 않음)")


def p32(cur):
    p_P4_01(cur)
    cap = _s(cur, "S06")
    cap.objectives[0] = "강사가 만든 가상 시나리오를 분류 문제로 정의한다"
    cap.topics[0] = "강사가 만든 가상 시나리오와 합성 데이터로 문제 정의"
    _dl(cur, 1, "개선 전후 정확도·지연시간과 테스트 결과 비교 리포트")


def p33(cur):  # n2 기준
    cap = _s(cur, "S06")
    cap.objectives = ["강사가 준 가상의 고객 요구를 수요 예측 문제로 정의한다", *cap.objectives[1:]]
    cap.topics = ["강사가 생성한 합성 데이터와 가상의 고객 요구로 문제 정의", *cap.topics[1:]]
    _ms(cur, 0, "가상 고객 요구 확인과 합성 데이터 탐색", "문제 정의서와 합성 데이터 명세")
    _rub(cur, 0, "문제 정의", "가상 고객 요구를 예측 과제로 정의했다")


def p34(cur):
    s = _s(cur, "S04")
    s.name, s.topics = "모델 개선과 Git 코드 리뷰", ["오류 분석 기반 모델 개선", "Git 브랜치와 Pull Request 모델 코드 리뷰"]
    s.objectives, s.concepts_taught = ["오류 분석으로 모델을 개선한다", "Git Pull Request로 모델 코드 리뷰를 주고받는다"], ["오류 분석", "코드 리뷰"]
    s.assessment, s.deliverable = "개선 리포트와 리뷰 기록", "오류 분석 기반 개선 전후 정확도 비교와 리뷰를 반영한 Pull Request 이력"
    s = _s(cur, "S05")
    s.name, s.hours = "모델 서빙과 배포", HourSplit(theory=8, practice=40, onsite=48)
    s.topics = ["FastAPI 추론 API 구현", "Docker 이미지 빌드", "클라우드 배포와 배포 뒤 로그 확인", "GitHub Actions CI (제공 템플릿의 변수 두 개만 수정)"]
    s.concepts_taught = ["FastAPI", "Docker", "클라우드 배포", "GitHub Actions"]
    s.objectives = ["FastAPI로 추론 API를 만들어 Docker로 클라우드에 배포한다", "제공 CI 템플릿으로 GitHub Actions 배포를 설정한다"]
    s.assessment, s.deliverable = "배포 URL 동작 확인", "클라우드에 배포한 추론 API URL, 로그 확인 기록, GitHub Actions 실행 기록"


def p35(cur):
    s = _s(cur, "S05")
    s.objectives = ["배포한 모델의 예측 실패 로그를 읽고 원인을 기록한다", s.objectives[1]]
    s.topics = ["예측 실패 로그 읽기와 원인 기록 (재처리·경보 설정·모델 롤백은 하지 않음)", "Git 브랜치와 Pull Request 모델 코드 리뷰"]
    s.deliverable = "예측 실패 로그 3건의 원인 기록과 리뷰를 반영한 Pull Request 이력"
    _ms(cur, 3, "클라우드 배포와 실패 로그 원인 기록, 발표", "배포 URL, 실패 로그 원인 기록, 발표 자료")


def p36(cur):
    s = _s(cur, "S02")
    s.topics = ["머신러닝 평가 기초 4시간 복습 (학습·검증 분리, 평가지표)", *s.topics]


def p37(cur):
    _ms(cur, 1, "기준 모델 구현과 평가 (무작위 분할 평가 데이터)", "무작위 분할 평가 데이터 기준 모델 정확도 리포트")
    _ms(cur, 2, "모델 개선과 추론 API·테스트 구현 (시간순 분할 평가 데이터)", "시간순 분할로 잰 개선 모델 정확도와 기준 모델 정확도 비교 리포트, 테스트 코드")
    _dl(cur, 1, "기준 모델(무작위 분할)과 개선 모델(시간순 분할)의 같은 정확도 지표 비교 리포트")
    _rub(cur, 1, "모델 개선 전후 비교", "기준 모델과 개선 모델을 같은 정확도 지표로 비교했다")


SEL_STAT = dict(target="Python·통계 기초를 갖춘 취업 준비생", selection="선발 시험으로 Python과 통계 기초를 확인한다", entry_knowledge=["Python", "통계 기초"])
NONE = dict(NO_ENTRY, target="취업 준비생", non_major_ratio=50)
CASES = [  # (id, 기본 편성표, 패치, 조건 변경)
    ("eval-01", e01, None, {}),
    ("eval-02", e02, None, dict(target="Python·통계 기초 이수자", selection="Python·통계 기초 과정을 이수한 사람만 입과한다", entry_knowledge=["Python", "통계 기초"])),
    ("eval-03", e03, None, NONE),
    ("eval-04", e04, None, dict(selection="사전 학습 과정에서 Python과 딥러닝 기초를 이수한 사람만 입과한다", entry_knowledge=["Python", "딥러닝 기초"])),
    ("eval-05", e05, None, {}),
    ("eval-06", e06, None, dict(target="Python·SQL 기초를 갖춘 취업 준비생", selection="입과 시험으로 Python과 SQL을 확인한다", entry_knowledge=["Python", "SQL"])),
    ("eval-07", n1, p07, {}), ("eval-08", n1, p08, {}), ("eval-09", n1, p09, {}),
    ("eval-10", n1, p10, {}), ("eval-11", n1, p11, {}), ("eval-12", n1, p12, {}),
    ("eval-13", n1, p13, {}), ("eval-14", n1, p14, {}), ("eval-15", n1, p15, {}),
    ("eval-16", n1, p16, {}), ("eval-17", n1, p17, {}), ("eval-18", n1, p18, {}),
    ("eval-19", n1, p19, NONE),
    ("eval-20", n1, p20, dict(NO_ENTRY, target="코딩 경험이 없는 학습자", non_major_ratio=100)),
    ("eval-21", n1, p21, NONE),
    ("eval-22", n1, p22, {}), ("eval-23", n1, p23, {}), ("eval-24", n1, p24, {}),
    ("eval-25", n1, p25, {}), ("eval-26", n1, p26, {}), ("eval-27", n3, p27, {}),
    ("eval-28", n1, p_D3_01, {}), ("eval-29", n3, p29, {}),
    ("eval-30", n1, p_P3_01, {}), ("eval-31", n2, p31, SEL_STAT),
    ("eval-32", n1, p32, {}), ("eval-33", n2, p33, SEL_STAT),
    ("eval-34", n1, p34, {}), ("eval-35", n1, p35, {}),
    ("eval-36", n1, p36, dict(target="Python·기초 통계를 갖춘 취업 준비생", selection="입과 시험으로 Python과 기초 통계를 확인한다",
                              entry_knowledge=["Python", "기초 통계"])),
    ("eval-37", n1, p37, {}),
]


def build_blind_cases() -> list[dict]:
    """정답 없이 사례만 만든다 (kind·criterion·expected는 비워 둔다)."""
    out = []
    for cid, base, patch, cond in CASES:
        cur = base()
        if patch:
            patch(cur)
        out.append({"id": cid, "domain": "AI 엔지니어", "kind": "블라인드", "criterion": None, "expected": None,
                    "cur": refresh_targets(cur), "cond": {**BASE_COND, **cond}})
    return out


def merge_labels(result_path: str, out_path: str) -> None:
    """검토가 끝난 결과 파일에 정답을 합쳐 채점용 파일을 만든다."""
    d = json.loads(Path(result_path).read_text(encoding="utf-8"))
    labels = {x["id"]: x for x in json.loads(LABELS.read_text(encoding="utf-8"))["labels"]}
    for c in d["cases"]:
        lab = labels[c["id"]]
        c.update(kind=lab["kind"], criterion=lab["criterion"], expected=lab["expected_reject"])
    Path(out_path).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
