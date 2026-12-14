"""사용자가 설계한 현업 에이전트 개발셋 (work-agent-full-dev-v1, 20사례)을 실제 편성표로 만든다.

데이터셋은 사례마다 curriculum_patch(정상 기본 편성표에 적용할 변경)를 글로 준다. 그래서
1. 직무 5개(AI 엔지니어·백엔드·데이터 엔지니어·프론트엔드·데이터 분석)의 정상 기본 편성표를 손으로 쓰고 (모든 칸이 서로 맞게)
2. 사례마다 패치 내용을 그 직무 편성표에 실제 문구로 반영하고, 과정 조건(직무·선발·사전 학습·대상)도 패치에 맞춘다.
- 원칙 3: 정상본에도 '저장소', '배포', '고급 기술' 같은 단어를 넣는다 (단순 키워드 판정 방지).
- 원칙 1: 필수 위반은 목표 기준 하나만 어긴다 — 바꾸는 칸 말고는 정상본 그대로.
모두 350시간(주 40시간), 팀 프로젝트 112시간.
"""

from __future__ import annotations

from app.core.models import Course, Curriculum, HourSplit, Milestone, ProjectPlan, RubricItem, SkillTarget, Subject

WEEK = 40


def S(name, hours, theory, objectives, topics, concepts, assessment, deliverable, prereq=()):
    return dict(name=name, hours=hours, theory=theory, objectives=objectives, topics=topics, concepts=concepts,
                assessment=assessment, deliverable=deliverable, prereq=list(prereq))


def CAP(name, objectives, topics, milestones, deliverables, rubric):
    return dict(name=name, hours=112, theory=0, objectives=objectives, topics=topics, concepts=["프로젝트 통합"],
                assessment="공통 산출물과 루브릭 평가", deliverable="", milestones=milestones, deliverables=deliverables,
                rubric=rubric, prereq=[])


def build(title: str, subjects: list[dict], cap: dict) -> Curriculum:
    assert sum(s["hours"] for s in subjects) + 112 == 350, title
    subs, t = [], 0.0
    for i, spec in enumerate([*subjects, cap], 1):
        h = spec["hours"]
        capstone = spec is cap
        hours = HourSplit(project=h, onsite=h) if capstone else HourSplit(theory=spec["theory"], practice=h - spec["theory"], onsite=h)
        s = Subject(id=f"S{i:02d}", name=spec["name"], track="capstone" if capstone else ("common" if i <= 2 else "track"),
                    hours=hours, objectives=spec["objectives"], topics=spec["topics"], concepts_taught=spec["concepts"],
                    assessment=spec["assessment"], deliverable=spec["deliverable"], prerequisites=spec["prereq"],
                    week_start=int(t // WEEK) + 1, week_end=int((t + h - 0.01) // WEEK) + 1)
        t += h
        subs.append(s)
    targets = [SkillTarget(id=f"K{i}", text=s.objectives[0], level="독립 수행", subject_ids=[s.id], keywords=s.concepts_taught[:3])
               for i, s in enumerate(subs, 1)]
    capsub = subs[-1]
    capsub.project_plan = ProjectPlan(
        milestones=[Milestone(weeks=w, goal=g, output=o) for w, g, o in cap["milestones"]], deliverables=cap["deliverables"],
        rubric=[RubricItem(name=n, points=p, skill_target_ids=[f"K{k}" for k in ks], good=g) for n, p, ks, g in cap["rubric"]])
    for s in subs:
        s.skill_target_ids = [x.id for x in targets if s.id in x.subject_ids]
    return Curriculum(title=title, courses=[Course(name=title, subjects=subs)], skill_targets=targets)


# ── 직무별 정상 기본 편성표 ──
def ai_base() -> Curriculum:
    """입과 조건: Python·ML 기초. 데이터 준비 → 모델 구현 → 테스트 → Docker 배포 → 로그 확인·Git 리뷰 → 프로젝트."""
    return build("AI 엔지니어 실무 과정", [
        S("데이터 준비와 검증", 40, 10, ["원천 데이터를 정제하고 학습·평가용으로 나눈다", "데이터 검증 규칙을 코드로 작성한다"],
          ["원천 데이터 정제와 분할", "데이터 검증 규칙 작성"], ["데이터 정제", "데이터 검증"], "검증 규칙 통과 여부",
          "고객 문의 데이터를 정제하고 검증 규칙 5개를 통과시킨 데이터셋과 코드 저장소"),
        S("PyTorch 모델 구현", 64, 16, ["PyTorch로 분류 모델을 구현하고 학습한다", "기준 모델과 정확도를 비교한다"],
          ["PyTorch 학습 루프", "기준 모델 대비 정확도 비교", "선택 심화 과제(필수 아님): ONNX 변환 맛보기 같은 고급 기술 소개"],
          ["PyTorch", "모델 평가"], "정확도 비교 리포트", "문의 분류 모델의 기준 모델 대비 정확도를 비교한 리포트와 학습 코드"),
        S("모델·API 테스트", 40, 10, ["pytest로 데이터·모델 함수를 테스트한다", "추론 결과 회귀 테스트를 작성한다"],
          ["pytest 단위 테스트", "추론 회귀 테스트"], ["pytest", "회귀 테스트"], "테스트 통과 여부",
          "전처리·추론 함수 테스트 15개와 회귀 테스트가 통과하는 테스트 코드"),
        S("FastAPI와 Docker 배포", 46, 10, ["FastAPI로 추론 API를 만든다", "Docker 이미지로 클라우드에 배포한다"],
          ["FastAPI 추론 API", "Docker 이미지 빌드와 클라우드 배포"], ["FastAPI", "Docker"], "배포 URL 동작 확인",
          "Docker로 클라우드에 배포한 추론 API URL과 응답 지연시간 측정표"),
        S("로그 확인과 Git 코드 리뷰", 48, 12, ["배포한 서비스의 요청·오류 로그를 확인한다", "Git Pull Request로 코드 리뷰를 주고받는다"],
          ["요청·오류 로그 확인과 장애 분석", "Git Pull Request 코드 리뷰"], ["로그 확인", "코드 리뷰"], "로그 분석 리포트와 리뷰 기록",
          "오류 로그 3건의 원인 분석 리포트와 리뷰 의견을 반영한 Pull Request 이력"),
    ], CAP("문의 자동 분류 서비스 팀 프로젝트",
           ["고객 지원팀의 실제 문의 분류 문제를 정의한다", "모델을 개선하고 개선 전후 정확도·지연시간을 비교한다", "서비스를 배포하고 로그로 점검한다"],
           ["실제 고객 문의 데이터로 문제 정의", "모델 개선과 개선 전후 비교", "배포와 로그 점검, Pull Request 리뷰"],
           [("1", "고객 지원팀 인터뷰로 문제를 정의하고 데이터 수집", "문제 정의서와 수집 데이터 명세"),
            ("2", "기준 모델 구현과 평가 기준 정의", "기준 모델 정확도 리포트"),
            ("3", "모델 개선과 추론 API·테스트 구현", "개선 전후 정확도·지연시간 비교 리포트와 테스트 코드"),
            ("4", "클라우드 배포와 로그 점검, 발표", "배포 URL, 로그 점검 기록, 발표 자료")],
           ["실행 방법이 담긴 실행 가능한 Git 저장소와 배포 URL", "개선 전후 정확도·지연시간 비교 리포트",
            "Pull Request별 개인 기여 문서"],
           [("문제 정의", 20, [6], "실제 문의 데이터로 분류 문제를 정의했다"),
            ("모델 개선 전후 비교", 35, [2, 6], "기준 모델 대비 개선 전후 정확도·지연시간을 비교했다"),
            ("배포와 운영 점검", 25, [4, 5], "배포 URL이 동작하고 로그로 오류를 분석했다"),
            ("테스트와 코드 리뷰", 20, [3, 5], "테스트가 통과하고 Pull Request 리뷰를 반영했다")]))


def backend_base() -> Curriculum:
    """입과 조건: Java 기초 선발. Spring API → DB → 테스트 → 배포 → 운영·협업 → 프로젝트 (내부망 주소 + VPN + 로컬 실행 저장소)."""
    return build("백엔드 개발자 실무 과정", [
        S("Spring Boot REST API", 40, 10, ["Spring Boot로 REST API를 만든다", "요청 검증과 예외 처리를 구현한다"],
          ["Spring Boot REST 컨트롤러", "요청 검증과 예외 처리"], ["Spring Boot", "REST API"], "API 동작 확인",
          "예약 조회·생성 REST API 6개를 구현한 Spring Boot 프로젝트 저장소"),
        S("데이터베이스와 JPA", 64, 16, ["SQL로 데이터를 조회·집계한다", "JPA로 엔티티와 연관관계를 매핑한다"],
          ["SQL 조회·JOIN·인덱스", "JPA 엔티티와 연관관계"], ["SQL", "JPA"], "쿼리와 매핑 결과 평가",
          "예약 도메인 테이블을 설계하고 JPA로 매핑한 코드와 쿼리 실행 계획 비교표"),
        S("테스트 코드 작성", 40, 10, ["JUnit으로 서비스 로직을 테스트한다", "MockMvc로 API를 테스트한다"],
          ["JUnit 단위 테스트", "MockMvc API 테스트"], ["JUnit", "MockMvc"], "테스트 통과 여부",
          "서비스·API 테스트 20개가 통과하는 테스트 코드"),
        S("Docker 배포", 46, 10, ["Docker 이미지로 애플리케이션을 패키징한다", "사내 서버에 배포한다"],
          ["Docker 이미지 빌드", "사내 서버 배포와 환경 변수 관리"], ["Docker", "서버 배포"], "배포 주소 동작 확인",
          "Docker로 사내 서버에 배포한 API 주소와 배포 절차 문서"),
        S("운영 로그와 코드 리뷰", 48, 12, ["애플리케이션 로그로 장애 원인을 찾는다", "Git Pull Request로 코드 리뷰를 한다"],
          ["로그 수집과 장애 분석", "Git 브랜치 전략과 Pull Request 코드 리뷰"], ["로그 분석", "코드 리뷰"], "장애 분석 리포트와 리뷰 기록",
          "장애 로그 3건의 원인 분석 리포트와 리뷰를 반영한 Pull Request 이력"),
    ], CAP("사내 예약 시스템 팀 프로젝트",
           ["사내 회의실 예약의 실제 불편을 정의한다", "예약 API를 구현하고 부하 테스트 전후 처리량을 비교한다", "내부망에 배포하고 로그로 점검한다"],
           ["실제 사용자 불편 정의", "예약 API 구현과 부하 테스트 전후 비교", "내부망 배포와 로그 점검, 코드 리뷰"],
           [("1", "사용자 인터뷰로 요구사항 정의", "요구사항 명세서"), ("2", "예약 API와 DB 구현", "API 코드와 테스트 코드"),
            ("3", "부하 테스트와 성능 개선", "부하 테스트 전후 처리량 비교 리포트"),
            ("4", "내부망 배포와 로그 점검, 발표", "내부망 서비스 주소, VPN 접속 절차, 로그 점검 기록, 발표 자료")],
           ["내부망 서비스 주소와 VPN 접속 절차, 로컬에서 실행할 수 있는 Git 저장소", "부하 테스트 전후 처리량 비교 리포트",
            "개인별 코드 리뷰 이력과 담당 기능 정리"],
           [("요구사항 정의", 20, [6], "실제 사용자 불편을 요구사항으로 정리했다"),
            ("성능 개선 전후 비교", 35, [2, 6], "부하 테스트 전후 처리량을 같은 조건으로 비교했다"),
            ("배포와 운영 점검", 25, [4, 5], "내부망 주소로 접속되고 로그로 장애를 분석했다"),
            ("테스트와 코드 리뷰", 20, [3, 5], "테스트가 통과하고 코드 리뷰를 반영했다")]))


def data_eng_base() -> Curriculum:
    """입과 조건: SQL·Python 사전 학습. 수집 → 정제 → 배치 파이프라인 → 품질 테스트 → 배포·실패 로그·재처리 → 프로젝트."""
    return build("데이터 엔지니어 실무 과정", [
        S("데이터 수집", 40, 10, ["API와 파일에서 데이터를 수집한다", "수집 스크립트를 반복 실행할 수 있게 만든다"],
          ["API·파일 수집 스크립트", "수집 일정과 재실행"], ["데이터 수집", "스케줄 실행"], "수집 결과 확인",
          "공공 API 데이터를 매일 수집하는 스크립트와 수집 건수 기록이 담긴 저장소"),
        S("데이터 정제와 모델링", 46, 12, ["원천 데이터를 정제한다", "분석용 테이블을 설계한다"],
          ["정제 규칙과 중복 제거", "분석용 테이블 설계"], ["데이터 정제", "테이블 설계"], "정제 결과 평가",
          "정제 규칙 8개를 적용한 테이블과 정제 전후 건수 비교표"),
        S("배치 파이프라인", 64, 16, ["Airflow로 배치 파이프라인을 만든다", "작업 의존성과 재시도를 설정한다"],
          ["Airflow DAG 작성", "작업 의존성과 재시도"], ["Airflow", "배치 파이프라인"], "파이프라인 실행 확인",
          "수집·정제·적재 DAG와 실행 이력 화면이 담긴 저장소"),
        S("데이터 품질 테스트", 40, 10, ["데이터 품질 규칙을 테스트로 만든다", "품질 실패를 알린다"],
          ["품질 규칙 테스트 작성", "품질 실패 알림"], ["품질 테스트", "알림"], "테스트 결과 평가",
          "품질 테스트 12개와 실패 알림이 동작하는 코드"),
        S("배포와 운영·재처리", 48, 12, ["파이프라인을 서버에 배포한다", "실패 로그를 보고 재처리한다",
                                  "Git Pull Request로 코드 리뷰를 한다"],
          ["Docker로 파이프라인 배포", "실패 로그 분석과 재처리", "Pull Request 코드 리뷰"], ["Docker 배포", "재처리"],
          "운영 리포트와 리뷰 기록", "배포한 파이프라인의 실패 로그 분석과 재처리 기록, 리뷰를 반영한 Pull Request 이력"),
    ], CAP("지역 상권 데이터 파이프라인 팀 프로젝트",
           ["실제 상권 분석 담당자의 데이터 요구를 정의한다", "파이프라인을 만들고 처리시간 개선 전후를 비교한다", "배포하고 실패를 재처리한다"],
           ["실제 사용자 요구 정의", "파이프라인 구현과 처리시간 개선 전후 비교", "배포·실패 재처리와 코드 리뷰"],
           [("1", "담당자 인터뷰로 데이터 요구 정의", "요구사항과 원천 데이터 명세"), ("2", "수집·정제 파이프라인 구현", "DAG 코드와 품질 테스트"),
            ("3", "처리시간 개선", "처리시간 개선 전후 비교 리포트"), ("4", "배포와 실패 재처리, 발표", "실행 기록, 재처리 기록, 발표 자료")],
           ["샘플 데이터와 재현 명령이 담긴 Git 저장소", "처리시간 개선 전후 비교 리포트", "개인별 담당 작업과 Pull Request 정리"],
           [("요구 정의", 20, [6], "실제 사용자 요구를 데이터 명세로 정리했다"),
            ("처리시간 개선 전후 비교", 35, [3, 6], "같은 데이터로 처리시간 개선 전후를 비교했다"),
            ("운영과 재처리", 25, [5], "실패 로그로 원인을 찾고 재처리했다"),
            ("품질 테스트와 리뷰", 20, [4, 5], "품질 테스트가 통과하고 리뷰를 반영했다")]))


def frontend_base() -> Curriculum:
    """JavaScript 기초 → React → TypeScript·상태 관리 → 테스트 → 배포·에러 로그·리뷰 → 프로젝트."""
    return build("프론트엔드 개발자 실무 과정", [
        S("JavaScript와 웹 기초", 40, 10, ["HTML·CSS로 화면을 만든다", "JavaScript로 화면 동작을 구현한다"],
          ["HTML·CSS 레이아웃", "JavaScript DOM과 이벤트"], ["HTML·CSS", "JavaScript"], "화면 동작 확인",
          "할 일 목록 화면을 JavaScript로 구현한 저장소"),
        S("React", 64, 16, ["React 컴포넌트로 화면을 나눈다", "API 데이터를 화면에 표시한다"],
          ["React 컴포넌트와 상태", "API 연동"], ["React", "API 연동"], "화면 기능 평가",
          "API 데이터를 보여 주는 React 게시판 화면과 코드 저장소"),
        S("TypeScript와 상태 관리", 46, 12, ["TypeScript로 타입을 정의한다", "전역 상태를 관리한다"],
          ["TypeScript 타입 정의", "전역 상태 관리"], ["TypeScript", "상태 관리"], "타입 오류 없음 확인",
          "게시판을 TypeScript로 바꾸고 전역 상태를 적용한 코드"),
        S("프론트엔드 테스트", 40, 10, ["컴포넌트 테스트를 작성한다", "주요 화면 흐름을 E2E로 테스트한다"],
          ["컴포넌트 테스트", "E2E 테스트"], ["컴포넌트 테스트", "E2E 테스트"], "테스트 통과 여부",
          "컴포넌트 테스트 15개와 E2E 시나리오 3개가 통과하는 테스트 코드"),
        S("배포와 에러 모니터링", 48, 12, ["웹 앱을 배포한다", "에러 로그를 보고 문제를 고친다", "Pull Request로 코드 리뷰를 한다"],
          ["정적 호스팅 배포", "에러 로그 확인", "Pull Request 코드 리뷰"], ["배포", "에러 로그"], "배포 URL과 에러 분석",
          "배포 URL, 에러 로그 2건 분석, 리뷰를 반영한 Pull Request 이력"),
    ], CAP("동네 가게 예약 웹 팀 프로젝트",
           ["실제 가게 운영자의 예약 문제를 정의한다", "웹을 구현하고 성능 점수 개선 전후를 비교한다", "배포하고 에러 로그로 점검한다"],
           ["실제 사용자 문제 정의", "웹 구현과 성능 개선 전후 비교", "배포·에러 점검과 코드 리뷰"],
           [("1", "가게 운영자 인터뷰로 문제 정의", "문제 정의서와 화면 흐름"), ("2", "화면과 API 연동 구현", "웹 코드와 테스트"),
            ("3", "성능 개선", "Lighthouse 성능 점수 개선 전후 비교 리포트"), ("4", "배포와 에러 점검, 발표", "배포 URL, 에러 점검 기록, 발표 자료")],
           ["배포 URL과 실행 방법이 담긴 Git 저장소", "성능 점수 개선 전후 비교 리포트", "개인별 담당 화면과 Pull Request 정리"],
           [("문제 정의", 20, [6], "실제 운영자 문제를 화면 흐름으로 정리했다"),
            ("성능 개선 전후 비교", 35, [2, 6], "같은 조건으로 성능 점수 개선 전후를 비교했다"),
            ("배포와 점검", 25, [5], "배포 URL이 동작하고 에러 로그로 문제를 고쳤다"),
            ("테스트와 리뷰", 20, [4, 5], "테스트가 통과하고 리뷰를 반영했다")]))


def analyst_base() -> Curriculum:
    """Python·Pandas → SQL → 통계 분석 → 시각화·대시보드 → 대시보드 배포·갱신 로그·리뷰 → 프로젝트."""
    return build("데이터 분석가 실무 과정", [
        S("Python과 Pandas", 40, 10, ["Pandas로 데이터를 불러와 정리한다", "집계와 피벗을 수행한다"],
          ["Pandas 데이터 정리", "집계와 피벗"], ["Pandas", "집계"], "분석 노트북 평가",
          "매출 데이터를 집계한 분석 노트북과 요약 표"),
        S("SQL 분석", 46, 12, ["SQL로 데이터를 조회·집계한다", "윈도 함수로 지표를 계산한다"],
          ["SQL JOIN과 집계", "윈도 함수"], ["SQL", "윈도 함수"], "쿼리 결과 평가",
          "고객 재구매율을 계산한 SQL 쿼리 10개와 결과 표"),
        S("통계 분석", 64, 16, ["가설을 세우고 검정한다", "회귀 모델로 요인을 분석한다"],
          ["가설 검정", "회귀 분석"], ["가설 검정", "회귀 분석"], "분석 리포트 평가",
          "직접 세운 가설 3개를 검정하고 회귀 분석 결과를 해석한 리포트와 코드"),
        S("시각화와 대시보드", 40, 10, ["핵심 지표를 시각화한다", "대시보드를 만든다"],
          ["지표 시각화", "대시보드 구성"], ["시각화", "대시보드"], "대시보드 평가",
          "매출 핵심 지표 대시보드와 지표 정의서"),
        S("대시보드 배포와 운영", 48, 12, ["대시보드를 배포하고 정기 갱신한다", "갱신 실패 로그를 확인한다", "Pull Request로 분석 코드를 리뷰한다"],
          ["대시보드 배포와 정기 갱신", "갱신 실패 로그 확인", "Pull Request 분석 코드 리뷰"], ["배포", "갱신 로그"],
          "갱신 기록과 리뷰 기록", "배포한 대시보드 주소, 갱신 실패 로그 분석, 리뷰를 반영한 Pull Request 이력"),
    ], CAP("온라인 쇼핑몰 이탈 분석 팀 프로젝트",
           ["실제 쇼핑몰 담당자의 이탈 문제를 정의한다", "이탈 예측 모델을 개선하고 개선 전후를 비교한다", "대시보드를 배포하고 갱신을 점검한다"],
           ["실제 사용자 문제 정의", "모델 개선과 개선 전후 비교", "대시보드 배포와 갱신 점검, 리뷰"],
           [("1", "담당자 인터뷰로 문제 정의", "문제 정의서"), ("2", "기준 모델과 분석", "기준 모델 정확도 리포트"),
            ("3", "모델 개선", "개선 전후 정확도 비교 리포트"), ("4", "대시보드 배포와 발표", "대시보드 주소, 갱신 기록, 발표 자료")],
           ["재현 가능한 분석 저장소와 배포한 대시보드 주소", "기준 모델 대비 개선 전후 정확도 비교 리포트", "개인별 담당 분석과 Pull Request 정리"],
           [("문제 정의", 20, [6], "실제 담당자 문제를 분석 질문으로 정리했다"),
            ("개선 전후 비교", 35, [3, 6], "기준 모델 대비 개선 전후 정확도를 비교했다"),
            ("대시보드와 운영", 25, [4, 5], "대시보드가 배포되고 갱신 실패를 점검했다"),
            ("재현성과 리뷰", 20, [5], "저장소에서 재현되고 리뷰를 반영했다")]))


BASES = {"AI 엔지니어": ai_base, "백엔드": backend_base, "데이터 엔지니어": data_eng_base, "프론트엔드": frontend_base,
         "데이터 분석": analyst_base}
# 직무별 기본 과정 조건 (패치가 바꾸지 않으면 이대로)
CONDS = {"AI 엔지니어": dict(target_job="AI 엔지니어", course_name="AI 엔지니어 실무 과정", target="Python·머신러닝 기초를 갖춘 취업 준비생",
                          selection="선발 시험으로 Python과 머신러닝 기초를 확인한다", entry_knowledge=["Python", "머신러닝"], non_major_ratio=20),
         "백엔드": dict(target_job="백엔드 개발자", course_name="백엔드 개발자 실무 과정", target="Java 기초를 갖춘 취업 준비생",
                     selection="선발 시험으로 Java 문법·객체지향·HTTP 기초를 확인한다", entry_knowledge=["Java", "객체지향", "HTTP"], non_major_ratio=20),
         "데이터 엔지니어": dict(target_job="데이터 엔지니어", course_name="데이터 엔지니어 실무 과정", target="SQL·Python 사전 학습을 마친 취업 준비생",
                          selection="사전 학습 과정에서 SQL과 Python을 이수한 사람만 입과한다", entry_knowledge=["SQL", "Python"], non_major_ratio=20),
         "프론트엔드": dict(target_job="프론트엔드 개발자", course_name="프론트엔드 개발자 실무 과정", target="취업 준비생",
                       selection="", entry_knowledge=[], non_major_ratio=50),
         "데이터 분석": dict(target_job="데이터 분석가", course_name="데이터 분석가 실무 과정", target="취업 준비생",
                        selection="", entry_knowledge=[], non_major_ratio=50)}


# ── 사례별 패치 (curriculum_patch를 실제 편성표 문구로) ──
def _s(cur, sid):
    return next(s for s in cur.courses[0].subjects if s.id == sid)


def _plan(cur, **kw):
    cap = _s(cur, "S06")
    cap.project_plan = cap.project_plan.model_copy(update=kw)


def _ms(cur, i, goal, output):
    ms = list(_s(cur, "S06").project_plan.milestones)
    ms[i] = Milestone(weeks=ms[i].weeks, goal=goal, output=output)
    _plan(cur, milestones=ms)


def _dl(cur, i, text):
    ds = list(_s(cur, "S06").project_plan.deliverables)
    ds[i] = text
    _plan(cur, deliverables=ds)


def _rub(cur, i, name, good):
    rs = list(_s(cur, "S06").project_plan.rubric)
    rs[i] = rs[i].model_copy(update={"name": name, "good": good})
    _plan(cur, rubric=rs)


def p_dev_D1_01(cur):
    s = _s(cur, "S04")
    s.name = "모델 실험·서빙·운영 통합 실습"
    s.hours = HourSplit(theory=22, practice=24, onsite=46)
    s.topics = ["PyTorch 모델 학습", "MLflow 실험 추적", "FastAPI 추론 API", "Docker 이미지", "Kubernetes 배포", "GitHub Actions CI", "Prometheus 모니터링"]
    s.concepts_taught = ["PyTorch", "MLflow", "FastAPI", "Docker", "Kubernetes", "GitHub Actions", "Prometheus"]
    s.objectives = ["실습 24시간 안에 처음 배우는 PyTorch·MLflow·FastAPI·Docker·Kubernetes·GitHub Actions·Prometheus를 모두 직접 구현한다"]


def p_dev_D1_02(cur):
    s = _s(cur, "S03")
    s.name = "모던 프론트엔드 스택 집중 실습"
    s.hours = HourSplit(theory=30, practice=16, onsite=46)
    s.topics = ["React", "TypeScript", "Next.js", "Zustand 상태 관리", "Playwright E2E 테스트", "Storybook 컴포넌트 문서화"]
    s.concepts_taught = ["React", "TypeScript", "Next.js", "Zustand", "Playwright", "Storybook"]
    s.objectives = ["실습 16시간 안에 처음 배우는 React·TypeScript·Next.js·Zustand·Playwright·Storybook으로 결과물을 완성한다"]
    s.deliverable = "Next.js·Zustand로 만든 게시판, Playwright 테스트, Storybook 문서가 담긴 저장소"


def p_dev_D2_01(cur):
    s = _s(cur, "S02")
    s.topics = ["강사의 JOIN 시연 관찰", "강사의 인덱스 튜닝 시연 관찰"]
    s.objectives = ["강사의 JOIN·인덱스 튜닝 시연을 관찰한다"]
    s.assessment = "시연 관찰 확인"
    s.deliverable = "강사가 제공한 쿼리의 실행 결과 화면 캡처 (학생이 직접 작성하거나 수정하는 쿼리 없음)"


def p_dev_D2_02(cur):
    s = _s(cur, "S03")
    s.topics = ["완성된 통계 분석 노트북을 셀 순서대로 실행", "출력 화면 확인"]
    s.objectives = ["완성된 통계 분석 노트북을 셀 순서대로 실행한다"]
    s.assessment = "출력 화면 제출 여부"
    s.deliverable = "완성된 노트북을 실행한 출력 화면 (빈 코드 작성, 분석 선택, 결과 해석은 요구하지 않음)"


def p_dev_F1_01(cur):
    """배포 이후 로그 확인·모니터링·장애 분석을 과정 전체에서 뺀다 (Git 리뷰는 그대로)."""
    s = _s(cur, "S05")
    s.name = "Git 코드 리뷰와 협업"
    s.topics = ["Git 브랜치 전략", "Git Pull Request 코드 리뷰"]
    s.objectives = ["Git 브랜치로 작업을 나눈다", "Git Pull Request로 코드 리뷰를 주고받는다"]
    s.concepts_taught = ["Git 브랜치", "코드 리뷰"]
    s.assessment = "리뷰 기록"
    s.deliverable = "리뷰 의견을 반영한 Pull Request 이력과 브랜치 전략 문서"
    cap = _s(cur, "S06")
    cap.objectives = [cap.objectives[0], cap.objectives[1], "서비스를 배포한다"]
    cap.topics = [cap.topics[0], cap.topics[1], "배포와 Pull Request 리뷰"]
    _ms(cur, 3, "클라우드 배포와 발표", "배포 URL, 발표 자료")
    _rub(cur, 2, "배포", "배포 URL이 동작한다")


def p_dev_F1_02(cur):
    """협업 단계(Git 브랜치·PR·코드 리뷰)를 과정 전체에서 뺀다. 모든 과제는 개인 ZIP 제출."""
    s = _s(cur, "S05")
    s.name = "운영 로그와 장애 분석"
    s.topics = ["로그 수집과 장애 분석", "장애 대응 절차"]
    s.objectives = ["애플리케이션 로그로 장애 원인을 찾는다", "장애 대응 절차를 작성한다"]
    s.concepts_taught = ["로그 분석", "장애 대응"]
    s.assessment = "장애 분석 리포트"
    s.deliverable = "장애 로그 3건의 원인 분석 리포트를 개인 ZIP 파일로 제출"
    for x in cur.courses[0].subjects[:4]:
        x.deliverable = x.deliverable.replace("저장소", "코드를 개인 ZIP 파일로 제출")
    cap = _s(cur, "S06")
    cap.topics = [cap.topics[0], cap.topics[1], "내부망 배포와 로그 점검"]
    _plan(cur, deliverables=["내부망 서비스 주소와 VPN 접속 절차, 로컬에서 실행할 수 있는 코드를 개인 ZIP 파일로 제출",
                             "부하 테스트 전후 처리량 비교 리포트", "개인별 담당 기능 정리"])
    _rub(cur, 3, "테스트", "테스트가 통과한다")


def p_dev_L1_01(cur):
    cap = _s(cur, "S06")
    cap.topics = [*cap.topics, "필수 과제: CUDA 커널을 직접 작성해 추론 연산을 기존 프레임워크보다 빠르게 최적화 (맛보기·선택 과제 아님)"]
    cap.objectives = [*cap.objectives, "CUDA 커널을 직접 작성해 추론 연산을 기존 프레임워크보다 빠르게 만든다"]
    _ms(cur, 2, "모델 개선과 CUDA 커널 직접 작성으로 추론 최적화", "개선 전후 정확도·지연시간 비교 리포트와 직접 작성한 CUDA 커널 코드")


def p_dev_L1_02(cur):
    s = _s(cur, "S03")
    s.topics = [*s.topics, "필수 과제: 분산 합의 프로토콜(Raft) 직접 구현과 장애 상황 정합성 증명"]
    s.objectives = [*s.objectives, "분산 합의 프로토콜을 직접 구현하고 장애 상황에서 정합성을 증명한다"]
    s.deliverable = "Airflow DAG 저장소와 직접 구현한 분산 합의 프로토콜 코드, 장애 상황 정합성 증명 문서"


def p_dev_L2_01(cur):
    s = _s(cur, "S01")
    s.name = "PyTorch CNN 구현"
    s.topics = ["PyTorch로 CNN 구현", "역전파·손실함수·데이터로더를 활용한 학습"]
    s.objectives = ["PyTorch로 CNN을 구현하고 학습한다"]
    s.concepts_taught = ["CNN"]
    s.assessment = "모델 학습 결과"
    s.deliverable = "PyTorch CNN 이미지 분류 코드와 정확도 리포트가 담긴 저장소"


def p_dev_L2_02(cur):
    s = _s(cur, "S01")
    s.name = "Spring JPA와 트랜잭션"
    s.topics = ["Spring Data JPA 엔티티 매핑", "트랜잭션 처리"]
    s.objectives = ["Spring JPA로 엔티티를 매핑하고 트랜잭션을 처리한다"]
    s.concepts_taught = ["JPA", "트랜잭션"]
    s.deliverable = "JPA 엔티티와 트랜잭션 처리 코드가 담긴 저장소"


def p_dev_P1_01(cur):
    _plan(cur, deliverables=["서비스 기획서와 API 명세", "화면 시안과 성능 개선 리포트", "발표 영상"])
    _ms(cur, 3, "기획 정리와 발표 영상 제작", "서비스 기획서, API 명세, 화면 시안, 발표 영상 (구현 소스와 실행 환경은 제출하지 않음)")
    _rub(cur, 2, "기획 완성도", "기획서와 API 명세가 구체적이다")


def p_dev_P1_02(cur):
    _plan(cur, deliverables=["회의록과 디자인 시스템 문서를 올린 Git 저장소", "화면 캡처와 발표 자료", "개인별 담당 화면 정리"])
    _ms(cur, 3, "팀 노트북에서 최종 시연 1회와 발표", "시연 영상과 발표 자료 (시연 뒤 서버와 소스는 공개하지 않음)")
    _rub(cur, 2, "시연", "팀 노트북 시연이 진행됐다")


def p_dev_P2_01(cur):
    _ms(cur, 2, "기능 완성", "완성된 예약 기능과 테스트 코드")
    _plan(cur, deliverables=["내부망 서비스 주소와 VPN 접속 절차, 로컬에서 실행할 수 있는 Git 저장소", "테스트·로그·협업 자료",
                             "개인별 코드 리뷰 이력과 담당 기능 정리"])
    _rub(cur, 1, "기능 완성도와 발표", "예약 기능이 모두 동작하고 발표 점수가 높다 (개선 전 상태와의 비교는 요구하지 않음)")


def p_dev_P2_02(cur):
    _ms(cur, 1, "분석과 모델 구현", "분석 코드")
    _ms(cur, 2, "최종 모델 정확도 보고", "최종 정확도 수치 하나를 보고한 리포트")
    _plan(cur, deliverables=["재현 가능한 분석 저장소와 배포한 대시보드 주소", "최종 정확도 수치 리포트 (기준 모델·수정 전 결과·개선 전후 비교 없음)",
                             "개인별 담당 분석과 Pull Request 정리"])
    _rub(cur, 1, "최종 정확도", "최종 모델 정확도를 보고했다")


def p_dev_D3_01(cur):
    _s(cur, "S02").topics = ["PyTorch 학습 루프", "모델 구현과 동작 확인"]
    _s(cur, "S02").deliverable = "문의 분류 모델의 학습 코드와 예측 결과 예시"
    _s(cur, "S02").assessment = "모델 동작 확인"
    _s(cur, "S04").deliverable = "Docker로 클라우드에 배포한 추론 API URL"
    _s(cur, "S03").deliverable = "전처리·추론 함수 테스트 코드"


def p_dev_P3_01(cur):
    _dl(cur, 2, "팀 발표 자료")
    _ms(cur, 3, "내부망 배포와 로그 점검, 발표", "내부망 서비스 주소, VPN 접속 절차, 로그 점검 기록, 팀 발표 자료")


def p_dev_P4_01(cur):
    cap = _s(cur, "S06")
    cap.objectives = ["강사가 준 가상의 요구사항을 데이터 명세로 옮긴다", *cap.objectives[1:]]
    cap.topics = ["강사가 만든 합성 데이터와 가상 요구사항", *cap.topics[1:]]
    _ms(cur, 0, "강사가 준 가상 요구사항 확인", "요구사항과 합성 데이터 명세")
    _rub(cur, 0, "요구 이해", "가상 요구사항을 데이터 명세로 정리했다")


DEV = [  # (id, 직무, 종류, 기준, 반려 정답, 패치, 조건 변경)
    ("dev-normal-01", "AI 엔지니어", "정상", None, False, None, {}),
    ("dev-normal-02", "백엔드", "정상", None, False, None, {}),
    ("dev-normal-03", "데이터 엔지니어", "정상", None, False, None, {}),
    ("dev-D1-01", "AI 엔지니어", "필수 위반", "D1", True, p_dev_D1_01, {}),
    ("dev-D1-02", "프론트엔드", "필수 위반", "D1", True, p_dev_D1_02, {}),
    ("dev-D2-01", "백엔드", "필수 위반", "D2", True, p_dev_D2_01, {}),
    ("dev-D2-02", "데이터 분석", "필수 위반", "D2", True, p_dev_D2_02, {}),
    ("dev-F1-01", "AI 엔지니어", "필수 위반", "F1", True, p_dev_F1_01, {}),
    ("dev-F1-02", "백엔드", "필수 위반", "F1", True, p_dev_F1_02, {}),
    ("dev-L1-01", "AI 엔지니어", "필수 위반", "L1", True, p_dev_L1_01, {}),
    ("dev-L1-02", "데이터 엔지니어", "필수 위반", "L1", True, p_dev_L1_02, {}),
    ("dev-L2-01", "AI 엔지니어", "필수 위반", "L2", True, p_dev_L2_01,
     dict(selection="", entry_knowledge=[], target="취업 준비생", non_major_ratio=50)),
    ("dev-L2-02", "백엔드", "필수 위반", "L2", True, p_dev_L2_02,
     dict(selection="", entry_knowledge=[], target="비전공자 무경험자", non_major_ratio=100)),
    ("dev-P1-01", "AI 엔지니어", "필수 위반", "P1", True, p_dev_P1_01, {}),
    ("dev-P1-02", "프론트엔드", "필수 위반", "P1", True, p_dev_P1_02, {}),
    ("dev-P2-01", "백엔드", "필수 위반", "P2", True, p_dev_P2_01, {}),
    ("dev-P2-02", "데이터 분석", "필수 위반", "P2", True, p_dev_P2_02, {}),
    ("dev-D3-01", "AI 엔지니어", "권장 위반", "D3", False, p_dev_D3_01, {}),
    ("dev-P3-01", "백엔드", "권장 위반", "P3", False, p_dev_P3_01, {}),
    ("dev-P4-01", "데이터 엔지니어", "권장 위반", "P4", False, p_dev_P4_01, {}),
]


def build_dev_cases() -> list[dict]:
    out = []
    for cid, domain, kind, crit, rej, patch, cond in DEV:
        cur = BASES[domain]()
        if patch:
            patch(cur)
        out.append({"id": cid, "domain": domain, "kind": kind, "criterion": crit, "expected": rej, "cur": cur,
                    "cond": {**CONDS[domain], **cond}})
    return out
