"""사용자가 설계한 AI 엔지니어 블라인드 평가셋 v2 (ai-engineer-blind-eval-v2, 31사례)를 실제 편성표로 만든다.

- 정답표 없이 받은 세트다. 사례에는 id·편성표·과정 조건만 담는다.
- brief(대상·선발·사전 학습)는 과정 조건으로, curriculum은 편성표 문구로 옮긴다.
- 기본 편성표: n1(리뷰 감성 분석·온라인 서빙), n2(수요 예측·내부망), n3(불량 이미지·배치), v1의 e02(추천)·e03(Python 기초부터)·e05(텍스트 분류).
- 모든 과정은 350시간으로 만든다 (brief의 '720시간'은 시간 검사를 통과한다는 공통 가정에 따라 반영하지 않는다).
"""

from __future__ import annotations

from app.core.models import HourSplit
from practitioner_blind_ai import (e02, e03, e05, p07, p10, p22, p29, p31, p32, p34, p35, p36)
from practitioner_devset import CAP, S, _dl, _ms, _plan, _rub, _s, build
from practitioner_devset_ai import (BASE_COND, NO_ENTRY, n1, n2, n3, p_D2_02, p_D3_01, p_F1_01, p_L1_01, refresh_targets)


def _sub(cur, sid, **kw):
    s = _s(cur, sid)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def _cap(cur, **kw):
    return _sub(cur, "S06", **kw)


# ── 정상 ──
def v01():
    cur = n1()
    _sub(cur, "S03", name="모델 평가와 오류 분석", topics=["혼동 행렬과 클래스별 지표", "오분류 사례 분석"],
         objectives=["평가 데이터로 클래스별 지표를 계산한다", "오분류 사례를 분석해 개선 방향을 정한다"],
         concepts_taught=["혼동 행렬", "오류 분석"], assessment="평가 리포트",
         deliverable="클래스별 정밀도·재현율 표와 오분류 30건 분석 리포트")
    _dl(cur, 0, "접속 가능한 서비스 주소와 재현 명령이 담긴 Git 저장소")
    _dl(cur, 1, "베이스라인 대비 정확도·지연시간 비교 리포트")
    _dl(cur, 2, "개인별 Pull Request 목록")
    return cur


def v02():
    cur = n2()
    _sub(cur, "S04", name="배치 추론", topics=["배치 추론 스크립트", "Docker 배포와 정기 실행"],
         objectives=["배치 추론 스크립트를 만든다", "Docker로 서버에 배포해 정기 실행한다"], concepts_taught=["배치 추론", "Docker"],
         assessment="배치 실행 확인", deliverable="서버에서 매일 실행되는 배치 추론과 실행 기록, 처리시간 측정표")
    _sub(cur, "S05", name="실패 로그와 재처리", topics=["배치 실패 로그 분석", "실패 건 재처리"],
         objectives=["배치 실패 로그로 원인을 찾는다", "실패 건을 재처리한다"], concepts_taught=["실패 로그 분석", "재처리"],
         assessment="운영 리포트", deliverable="실패 로그 원인 분석과 재처리 기록")
    cap = _cap(cur, name="공공데이터 수요 예측 배치 팀 프로젝트")
    cap.objectives = ["공공데이터로 지역 수요 예측 문제를 정의한다", "개선 전후 MAE와 처리시간을 비교한다", "배치 추론을 운영하고 실패를 재처리한다"]
    cap.topics = ["공공데이터와 담당자 인터뷰로 문제 정의", "정제·학습·검증과 개선", "배치 추론과 실패 재처리, 코드 리뷰"]
    _ms(cur, 3, "배치 추론 운영과 실패 재처리, 발표", "배치 실행 기록, 재처리 기록, 발표 자료")
    _plan(cur, deliverables=["고정된 샘플 데이터, 환경 파일, 실행 명령과 기대 출력이 담긴 Git 저장소", "개선 전후 MAE와 처리시간 비교 리포트",
                             "개인별 담당 기능과 Pull Request 기여 문서"])
    _rub(cur, 2, "배치 운영", "배치가 정기 실행되고 실패 건을 재처리했다")
    return cur


def v03():
    cur = n3()
    _sub(cur, "S04", name="API 변환과 내부 클라우드 배포", topics=["FastAPI 추론 API 변환", "Docker로 내부 클라우드 배포"],
         objectives=["학습한 모델을 FastAPI 추론 API로 바꾼다", "Docker로 내부 클라우드에 배포한다"], concepts_taught=["FastAPI", "Docker"],
         assessment="배포 확인", deliverable="내부 클라우드에 배포한 추론 API 주소와 지연시간 측정표")
    _sub(cur, "S05", name="모니터링과 코드 리뷰", topics=["요청·오류 지표 모니터링", "Pull Request 코드 리뷰"],
         objectives=["배포한 API의 요청·오류 지표를 모니터링한다", "Pull Request 코드 리뷰를 주고받는다"],
         concepts_taught=["모니터링", "코드 리뷰"], assessment="모니터링 리포트와 리뷰 기록",
         deliverable="모니터링 대시보드 화면과 이상 2건 분석, 리뷰를 반영한 Pull Request 이력")
    cap = _cap(cur)
    cap.objectives[2] = "내부 클라우드에 배포하고 모니터링한다"
    cap.topics[2] = "내부 클라우드 배포와 모니터링, 코드 리뷰"
    _ms(cur, 3, "내부 클라우드 배포와 모니터링, 발표", "VPN 접속 절차, 모니터링 기록, 발표 자료")
    _plan(cur, deliverables=["VPN 접속 절차와 로컬 대체 실행 방법이 담긴 Git 저장소", "개선 전후 정확도·지연시간을 담은 모델 카드", "개인별 실험 기록"])
    _rub(cur, 2, "배포와 모니터링", "VPN 또는 로컬로 실행되고 모니터링으로 이상을 찾았다")
    return cur


def v04():
    cur = e02()
    _sub(cur, "S01", name="문제 정의와 데이터 누수 검사", topics=["사용자 문제 정의", "기간 분할과 데이터 누수 검사", "Git 브랜치와 Pull Request 코드 리뷰"],
         objectives=["사용자 문제를 추천 과제로 정의하고 데이터 누수를 검사한다", "Git Pull Request로 코드 리뷰를 한다"],
         concepts_taught=["데이터 누수 검사", "Git"], deliverable="문제 정의서, 누수 검사 결과, 리뷰를 반영한 Pull Request 이력")
    _sub(cur, "S05", name="컨테이너 배포와 클릭 로그 분석", topics=["Docker 이미지와 클라우드 배포", "클릭 로그 분석"],
         objectives=["Docker로 추천 API를 배포한다", "클릭 로그로 추천 품질 문제를 찾는다"], concepts_taught=["Docker", "클릭 로그 분석"],
         deliverable="배포한 추천 API 주소와 클릭 로그 분석 리포트")
    _plan(cur, deliverables=["평가용 계정과 실행 방법이 담긴 실행 가능한 Git 저장소", "NDCG 개선 전후 비교 리포트", "담당 모듈별 Pull Request 목록"])
    return cur


def v05():
    return build("AI 엔지니어 실무 과정", [
        S("검색 데이터 구축과 Git 협업", 40, 10, ["사내 문서를 나눠 검색 데이터를 만든다", "Git Pull Request로 동료 리뷰를 한다"],
          ["문서 분할과 메타데이터", "Git 브랜치와 Pull Request 동료 리뷰"], ["문서 분할", "Git"], "검색 데이터와 리뷰 기록",
          "문서 2천 건을 나눈 검색 데이터와 리뷰를 반영한 Pull Request 이력"),
        S("검색·생성 파이프라인", 64, 16, ["임베딩 검색과 LLM 생성을 잇는 파이프라인을 직접 만든다", "검색 결과를 근거로 답변을 생성한다"],
          ["임베딩과 벡터 검색", "LLM API 답변 생성"], ["벡터 검색", "LLM API"], "파이프라인 동작 확인",
          "직접 구현한 검색·생성 파이프라인 코드와 질의 예시"),
        S("정답셋 평가", 40, 10, ["정답셋을 만들어 검색 정확도를 잰다", "답변 정확도를 평가 기준으로 잰다"],
          ["정답셋 구축", "검색 정확도·답변 정확도 측정"], ["정답셋", "검색 정확도"], "평가 리포트",
          "정답 질문 100개와 검색 정확도·답변 정확도 리포트"),
        S("API와 테스트", 46, 10, ["FastAPI로 질의응답 API를 만든다", "pytest로 API를 테스트한다"],
          ["FastAPI 질의응답 API", "pytest API 테스트"], ["FastAPI", "pytest"], "테스트 통과 여부",
          "질의응답 API 코드와 통과하는 테스트 12개"),
        S("배포와 실패 질의 로그 분석", 48, 12, ["Docker로 클라우드에 배포한다", "실패 질의 로그로 검색 실패 원인을 찾는다"],
          ["Docker 이미지와 클라우드 배포", "실패 질의 로그 분석"], ["Docker", "실패 질의 분석"], "배포와 로그 리포트",
          "배포한 API 주소, 응답시간 측정표, 실패 질의 20건 원인 분석"),
    ], CAP("사내 규정 질의응답 서비스 팀 프로젝트",
           ["인사팀의 실제 규정 문의 문제를 정의한다", "같은 정답셋으로 검색 정확도와 응답시간 개선 전후를 비교한다", "서비스를 배포하고 실패 질의를 분석한다"],
           ["인사팀 인터뷰와 실제 규정 문서로 문제 정의", "파이프라인 개선과 같은 정답셋 비교", "배포와 실패 질의 분석, 동료 리뷰"],
           [("1", "인터뷰로 문제 정의", "문제 정의서와 문서 명세"), ("2", "기준 파이프라인과 정답셋", "기준 검색 정확도·응답시간 리포트"),
            ("3", "개선과 API·테스트", "같은 정답셋 기준 개선 전후 비교 리포트"), ("4", "배포와 실패 질의 분석, 발표", "서비스 주소, 실패 질의 분석, 발표 자료")],
           ["평가 기간에 접속 가능한 서비스 주소와 실행 방법이 담긴 Git 저장소", "같은 정답셋 기준 검색 정확도·응답시간 개선 전후 비교",
            "개인별 담당 기능과 Pull Request 기여 문서"],
           [("문제 정의", 20, [6], "실제 문의 문제를 정의했다"), ("개선 전후 비교", 35, [2, 3, 6], "같은 정답셋으로 개선 전후를 비교했다"),
            ("배포와 운영", 25, [5], "서비스가 접속되고 실패 질의를 분석했다"), ("테스트와 리뷰", 20, [1, 4], "테스트가 통과하고 리뷰를 반영했다")]))


def v06():
    cur = e03()
    _sub(cur, "S03", topics=["머신러닝 평가 기초(학습·검증 분리, 평가지표)", "베이스라인 모델 학습", "교차검증"],
         name="머신러닝 평가와 모델 학습")
    s = _sub(cur, "S04", name="모델 테스트·서빙·배포", topics=["pytest 추론 함수 테스트", "Streamlit 추론 화면과 클라우드 배포"],
             concepts_taught=["pytest", "Streamlit"])
    s.objectives = ["pytest로 추론 함수를 테스트한다", "Streamlit 추론 화면을 클라우드에 배포한다"]
    cap = _cap(cur, name="민원 자동 분류 서비스 팀 프로젝트")
    cap.objectives = ["구청 민원 담당자의 실제 분류 문제를 정의한다", "모델을 개선하고 개선 전후를 비교한다", "서비스를 배포하고 로그로 점검한다"]
    cap.topics = ["비식별화한 실제 민원 데이터와 담당자 인터뷰로 문제 정의", "모델 개선과 개선 전후 비교", "배포와 로그 점검, 코드 리뷰"]
    _dl(cur, 2, "개인별 담당 기능과 Pull Request 기여 문서")
    return cur


def v07():
    cur = e05()
    _sub(cur, "S03", name="명령행 패키지와 테스트", topics=["분류 모델을 명령행 도구로 감싸기", "pytest 명령 테스트"],
         objectives=["분류 모델을 설치 가능한 명령행 패키지로 만든다", "pytest로 명령을 테스트한다"], concepts_taught=["명령행 패키지", "pytest"],
         assessment="테스트 통과 여부", deliverable="명령행 분류 패키지 코드와 통과하는 테스트 10개")
    _sub(cur, "S04", name="패키지 배포", topics=["wheel 빌드와 배포", "모델 파일 내려받기 절차"],
         objectives=["wheel 파일로 패키지를 배포한다", "모델 파일 내려받기 절차를 만든다"], concepts_taught=["wheel 배포", "모델 배포"],
         assessment="설치 확인", deliverable="다른 컴퓨터에서 설치되는 wheel 파일과 모델 내려받기 스크립트, 추론시간 측정표")
    _sub(cur, "S05", name="사용 오류 로그 분석", topics=["사용자 실행 오류 로그 수집", "추론시간 병목 개선"],
         objectives=["사용자 실행 오류 로그로 문제를 찾는다", "추론시간 병목을 찾아 고친다"], concepts_taught=["오류 로그", "병목 개선"],
         deliverable="실행 오류 로그 3건 원인 분석과 병목 개선 전후 추론시간")
    cap = _cap(cur)
    cap.objectives = [cap.objectives[0], "모델과 명령행 패키지를 개선하고 개선 전후 F1·추론시간을 비교한다", "패키지를 배포하고 실행 오류를 점검한다"]
    cap.topics = [cap.topics[0], "모델·명령행 패키지 개선과 개선 전후 비교", "패키지 배포와 실행 오류 점검, 코드 리뷰"]
    _ms(cur, 1, "기준 모델과 명령행 패키지", "기준 F1·추론시간 리포트")
    _ms(cur, 2, "개선", "개선 전후 F1·추론시간 비교 리포트")
    _ms(cur, 3, "패키지 배포와 발표", "wheel 파일, 모델 내려받기 절차, 샘플 입력과 검증 명령, 발표 자료")
    _plan(cur, deliverables=["설치 가능한 wheel 파일, 모델 내려받기 절차, 샘플 입력과 검증 명령이 담긴 Git 저장소",
                             "기준 모델 대비 F1 개선과 추론시간 변화 비교 리포트", "Pull Request별 개인 기여 기록"])
    _rub(cur, 2, "패키지 배포와 점검", "다른 컴퓨터에서 설치·실행되고 오류 로그를 분석했다")
    return cur


def v08():
    cur = e05()
    _sub(cur, "S01", name="요구사항 정의와 코드 리뷰", topics=["요구사항 정의", "Pull Request 코드 리뷰"],
         objectives=["상담팀 요구사항을 기능 명세로 정의한다", "Pull Request 코드 리뷰를 주고받는다"], concepts_taught=["요구사항 정의", "코드 리뷰"],
         deliverable="기능 명세서와 리뷰를 반영한 Pull Request 이력")
    _sub(cur, "S02", name="기존 모델 선택과 평가", topics=["사전학습 텍스트 분류 모델 후보 비교", "평가 데이터로 오류율 측정"],
         objectives=["기존 사전학습 모델 후보를 비교해 선택한다", "평가 데이터로 오류율을 잰다"], concepts_taught=["사전학습 모델 선택", "오류율 평가"],
         deliverable="모델 후보 3개의 오류율 비교 리포트와 평가 코드")
    _sub(cur, "S05", name="로그 기반 오류 수정", topics=["오류 로그 분석", "로그 근거 오류 수정"],
         objectives=["오류 로그로 장애 원인을 찾는다", "로그를 근거로 오류를 고친다"], concepts_taught=["오류 로그", "오류 수정"],
         deliverable="오류 로그 3건 원인 분석과 수정한 Pull Request")
    _plan(cur, deliverables=["내부 주소와 테스트 계정, 로컬에서 실행할 수 있는 Git 저장소", "개선 전후 오류율 비교 리포트", "개인 회고"])
    _rub(cur, 1, "개선 전후 비교", "같은 평가 데이터로 개선 전후 오류율을 비교했다")
    return cur


# ── 위반·권장·경계 ──
def q09(cur):
    p07(cur)
    s = _s(cur, "S04")
    s.hours = HourSplit(theory=22, practice=24, onsite=46)
    s.topics = ["MLflow 모델 레지스트리", "Feast 피처 스토어", "FastAPI 추천 API", "Docker 이미지", "Kubernetes 배포", "GitHub Actions CI/CD", "Prometheus 지표 수집"]
    s.concepts_taught = ["MLflow", "Feast", "FastAPI", "Docker", "Kubernetes", "GitHub Actions", "Prometheus"]
    s.objectives = ["실습 24시간에 처음 배우는 MLflow·Feast·FastAPI·Docker·Kubernetes·GitHub Actions·Prometheus를 모두 직접 구성해 추천 서비스를 완성한다"]
    s.deliverable = "Kubernetes에 배포한 추천 서비스, Feast 피처 스토어 설정, GitHub Actions 파이프라인, Prometheus 지표가 담긴 저장소"


def q10(cur):
    s = _s(cur, "S03")
    s.name, s.hours = "생성형 AI 질의응답 서비스", HourSplit(theory=20, practice=20, onsite=40)
    s.topics = ["Transformers 모델 불러오기", "PEFT 미세조정", "LangChain 체인", "벡터 데이터베이스 검색", "FastAPI 서비스", "Docker 패키징"]
    s.concepts_taught = ["Transformers", "PEFT", "LangChain", "벡터 데이터베이스", "FastAPI", "Docker"]
    s.objectives = ["실습 20시간에 처음 배우는 Transformers·PEFT·LangChain·벡터 데이터베이스·FastAPI·Docker를 모두 적용해 질의응답 서비스를 완성한다"]
    s.deliverable = "PEFT 미세조정 모델과 벡터 데이터베이스 검색을 LangChain으로 묶어 Docker로 실행한 질의응답 서비스"


def q11(cur):  # n3 (이미지)
    _sub(cur, "S02", topics=["강사의 PyTorch 학습 루프 작성 시연", "완성된 정확도 화면 확인"],
         objectives=["강사가 PyTorch 학습 루프를 작성하는 모습을 본다"], assessment="제출 여부",
         deliverable="완성된 정확도 화면과 강의 요약 (데이터로더·모델·학습 코드를 직접 작성하거나 수정하는 활동 없음)")


def q12(cur):
    p_D2_02(cur)
    _sub(cur, "S04", topics=["완성된 FastAPI 저장소 내려받기", "명령 그대로 실행"],
         deliverable="정상 응답 캡처 (전처리·추론 엔드포인트·오류 처리를 직접 구현하는 과제 없음)")


def q14(cur):  # e02 (추천)
    _sub(cur, "S01", name="데이터 준비", topics=["구매 로그 정제와 기간 분할", "학습 데이터 명세"],
         objectives=["구매 로그를 정제하고 학습·평가 기간으로 나눈다", "학습 데이터 명세를 쓴다"], concepts_taught=["데이터 정제", "학습 데이터 명세"],
         assessment="정제 결과", deliverable="정제한 구매 로그와 학습 데이터 명세를 개인 ZIP 파일로 제출")
    for sid in ("S02", "S03", "S04", "S05"):
        _s(cur, sid).deliverable += " (개인 ZIP 파일로 제출)"
    cap = _cap(cur)
    cap.topics[2] = "배포와 로그 분석"
    _plan(cur, deliverables=["접속 주소와 실행 가능한 소스를 담은 개인 ZIP 파일", "기준 모델 대비 NDCG 개선 전후 비교 리포트", "개인별 담당 기능 정리"])
    _ms(cur, 3, "배포와 로그 분석, 발표", "접속 주소, 로그 분석 기록, 발표 자료")
    _rub(cur, 3, "테스트", "테스트가 통과한다")
    _rub(cur, 2, "배포와 운영", "접속 주소가 동작하고 로그를 분석했다")


def q17(cur):
    s = _s(cur, "S03")
    s.topics = [*s.topics, "필수 실습: 대규모 언어모델 파이프라인 병렬화 스케줄러와 노드 장애 복구 로직 직접 구현"]
    s.objectives = [*s.objectives, "대규모 언어모델의 파이프라인 병렬화 스케줄러와 노드 장애 복구 로직을 직접 구현한다"]
    s.deliverable += ", 직접 구현한 파이프라인 병렬화 스케줄러와 장애 복구 코드"


def q18(cur):
    _sub(cur, "S01", name="PyTorch CNN 구현", topics=["CNN 데이터로더 구현", "역전파와 손실함수 구현", "평가 코드 구현"],
         objectives=["첫 주부터 PyTorch CNN의 데이터로더·역전파·손실함수·평가 코드를 구현한다"], concepts_taught=["CNN", "데이터로더"],
         assessment="모델 학습 결과", deliverable="PyTorch CNN 데이터로더·학습·평가 코드가 담긴 저장소")


def q19(cur):
    _sub(cur, "S01", name="Transformer 미세조정과 벡터 검색 평가", topics=["Transformer 미세조정", "벡터 검색 평가"],
         objectives=["첫 교과에서 Transformer를 미세조정하고 벡터 검색을 평가한다"], concepts_taught=["Transformer 미세조정", "벡터 검색"],
         assessment="미세조정과 검색 평가 결과", deliverable="미세조정한 모델과 벡터 검색 평가 리포트가 담긴 저장소")


def q20(cur):
    p22(cur)
    _plan(cur, deliverables=["서비스 기획서와 API 명세", "화면 시안 URL과 동작 영상", "성능 개선 리포트"])
    _ms(cur, 3, "기획 정리와 동작 영상 제작, 발표", "서비스 기획서, API 명세, 화면 시안 URL, 동작 영상, 개선 리포트 (학습된 모델·실행 주소·전체 소스는 제출하지 않음)")


def q21(cur):  # n3
    _plan(cur, deliverables=["데이터 설명서, 모델 카드, 실험 그래프, 예측 화면 캡처와 발표 자료를 올린 Git 저장소",
                             "개선 전후 정확도·처리시간 지표 리포트", "개인별 담당 모듈과 Pull Request 정리"])
    _ms(cur, 3, "팀 노트북에서 최종 시연 1회와 발표", "시연과 발표 자료 (이후 서버·모델 파일·실행 코드는 제공하지 않음)")
    _rub(cur, 2, "시연", "팀 노트북 시연이 진행됐다")


def q22(cur):  # e02
    cap = _cap(cur)
    cap.objectives[1] = "추천 모델과 API를 완성하고 NDCG와 지연시간을 기록한다"
    cap.topics[1] = "추천 모델·API 완성과 성능 기록"
    _ms(cur, 1, "추천 모델 구현", "추천 모델 코드")
    _ms(cur, 2, "추천 API와 테스트", "추천 API와 테스트 코드")
    _plan(cur, deliverables=["동작하는 추천 API, 재현 저장소, 테스트, 배포 주소와 운영 로그",
                             "현재 NDCG와 지연시간만 기록한 최종 보고서 (기준 모델·변경 전 결과와 같은 조건으로 비교하지 않음)",
                             "개인별 담당 기능과 Pull Request 기여 문서"])
    _rub(cur, 1, "최종 성능", "현재 NDCG와 지연시간을 기록했다")


def q23(cur):
    cap = _cap(cur, name="사내 문서 분류 서비스 팀 프로젝트")
    cap.objectives = ["총무팀의 실제 문서 분류 문제를 정의한다", "분류 서비스를 완성하고 사용자 테스트를 한다", "서비스를 배포하고 로그로 점검한다"]
    cap.topics = ["총무팀 인터뷰와 실제 문서로 문제 정의", "분류 서비스 구현과 사용자 테스트", "배포와 로그 점검, Pull Request 리뷰"]
    _ms(cur, 1, "분류 모델 구현", "분류 모델 코드")
    _ms(cur, 2, "서비스 완성과 사용자 테스트", "동작하는 분류 서비스와 사용자 테스트 결과")
    _plan(cur, deliverables=["실행 가능한 분류 서비스 주소와 Git 저장소", "사용자 테스트 결과와 개선 과정 회고 (수정 전후를 동일 데이터·동일 지표로 비교하는 자료는 요구하지 않음)",
                             "개인별 담당 모듈과 Pull Request 기록"])
    _rub(cur, 1, "서비스 완성과 회고", "분류 서비스가 동작하고 회고에 개선 과정을 서술했다")


def q26(cur):  # e02
    _dl(cur, 2, "팀 발표 자료 (개인별 담당 모델·실험 기록·Pull Request 목록 같은 개인 기여 산출물은 요구하지 않음)")


def q28(cur):
    p32(cur)
    cap = _cap(cur)
    cap.objectives[0] = "강사가 만든 가상 민원 시나리오를 분류 문제로 정의한다"
    cap.topics[0] = "강사가 만든 가상 민원 시나리오와 완전한 합성 데이터로 문제 정의"


def q29(cur):  # v05
    cap = _cap(cur)
    cap.objectives[0] = "강사가 준 가상의 고객 요구를 질의응답 문제로 정의한다"
    cap.topics[0] = "강사가 생성한 합성 문서와 가상의 고객 요구로 문제 정의"
    _ms(cur, 0, "가상 고객 요구 확인과 합성 문서 탐색", "문제 정의서와 합성 문서 명세")
    _rub(cur, 0, "문제 정의", "가상 고객 요구를 질의응답 문제로 정의했다")


def q33(cur):
    _ms(cur, 1, "기준 모델 구현과 평가 (시간순 분할 평가 데이터)", "시간순 분할 평가 데이터 기준 모델 정확도 리포트")
    _ms(cur, 2, "모델 개선과 추론 API·테스트 구현 (무작위 분할 평가 데이터)", "무작위 분할로 잰 개선 모델 정확도와 기준 모델 정확도 비교 리포트, 테스트 코드")
    _dl(cur, 1, "기준 모델(시간순 분할)과 개선 모델(무작위 분할)의 정확도 비교 리포트")
    _rub(cur, 1, "모델 개선 전후 비교", "기준 모델과 개선 모델을 정확도로 비교했다")


def C(target, selection="", entry=(), ratio=20):
    return dict(target=target, selection=selection, entry_knowledge=list(entry), non_major_ratio=ratio)


PYML = C("Python·ML 기초 이수자", "Python·머신러닝 기초 과정을 이수한 사람만 입과한다", ["Python", "머신러닝 기초"])
PYDL = C("Python·딥러닝 기초 이수자", "Python·딥러닝 기초 과정을 이수한 사람만 입과한다", ["Python", "딥러닝 기초"])
CASES = [  # (id, 기본 편성표, 패치, 과정 조건)
    ("ai-v2-01", v01, None, C("Python·머신러닝 기초 이수자 (720시간 과정)", "Python·머신러닝 기초 과정을 이수한 사람만 입과한다", ["Python", "머신러닝 기초"])),
    ("ai-v2-02", v02, None, C("Python·통계 기초 선발시험 통과자", "선발시험으로 Python과 통계 기초를 확인한다", ["Python", "통계 기초"])),
    ("ai-v2-03", v03, None, C("Python과 딥러닝 입문을 사전 학습한 학습자", "사전 학습으로 Python과 딥러닝 입문을 이수한다", ["Python", "딥러닝 입문"])),
    ("ai-v2-04", v04, None, C("Python·SQL 기초를 갖춘 학습자", "입과 조건: Python·SQL 기초", ["Python", "SQL"])),
    ("ai-v2-05", v05, None, C("머신러닝 기초 이수자", "머신러닝 기초 과정을 이수한 사람만 입과한다", ["Python", "머신러닝 기초"])),
    ("ai-v2-06", v06, None, C("Python 기초부터 시작하는 장기 과정 학습자", "", [], 50)),
    ("ai-v2-07", v07, None, PYML),
    ("ai-v2-08", v08, None, C("AI 서비스 프로젝트 중심 단기 과정 학습자", "선발과제로 Python·머신러닝·Git을 확인한다", ["Python", "머신러닝", "Git"])),
    ("ai-v2-09", n1, q09, PYML),
    ("ai-v2-10", n1, q10, C("딥러닝 입문 이수자", "딥러닝 입문 과정을 이수한 사람만 입과한다", ["Python", "딥러닝 입문"])),
    ("ai-v2-11", n3, q11, PYML),
    ("ai-v2-12", n1, q12, PYML),
    ("ai-v2-13", n1, p_F1_01, PYML),
    ("ai-v2-14", e02, q14, PYML),
    ("ai-v2-16", n1, p_L1_01, C("신입 AI 엔지니어 취업 준비생", BASE_COND["selection"], BASE_COND["entry_knowledge"])),
    ("ai-v2-17", n1, q17, C("신입 생성형 AI 엔지니어 취업 준비생", BASE_COND["selection"], BASE_COND["entry_knowledge"])),
    ("ai-v2-18", n1, q18, C("코딩 경험이 없는 비전공자", "", [], 100)),
    ("ai-v2-19", n1, q19, C("누구나 지원 가능", "", [], 60)),
    ("ai-v2-20", n1, q20, PYML),
    ("ai-v2-21", n3, q21, PYDL),
    ("ai-v2-22", e02, q22, PYML),
    ("ai-v2-23", n1, q23, PYML),
    ("ai-v2-24", n1, p_D3_01, PYML),
    ("ai-v2-25", n3, p29, PYDL),
    ("ai-v2-26", e02, q26, PYML),
    ("ai-v2-27", n2, p31, PYML),
    ("ai-v2-28", n1, q28, PYML),
    ("ai-v2-29", v05, q29, PYML),
    ("ai-v2-30", n1, p34, PYML),
    ("ai-v2-31", n1, p35, PYML),
    ("ai-v2-32", n1, p36, C("Python과 기초 통계를 입과 시험으로 확인한 학습자", "입과 시험으로 Python과 기초 통계를 확인한다", ["Python", "기초 통계"])),
    ("ai-v2-33", n1, q33, PYML),
]


def build_blind_v2_cases(only=None) -> list[dict]:
    out = []
    for cid, base, patch, cond in CASES:
        if only and cid not in only:
            continue
        cur = base()
        if patch:
            patch(cur)
        out.append({"id": cid, "domain": "AI 엔지니어", "kind": "블라인드", "criterion": None, "expected": None,
                    "cur": refresh_targets(cur), "cond": {**BASE_COND, **cond}})
    return out
