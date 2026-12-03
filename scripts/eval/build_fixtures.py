"""직무 적합도 지표 검증용 편성표 묶음.

- good:          AI 엔지니어 과정을 제대로 짠 편성표 (기준 상한선. 이름표를 본 사람이 만들었으므로 '잘 나와야 정상'인 기준일 뿐이다)
- mention_only:  good과 같은 교과·내용이지만 실습·프로젝트 0, 평가·퀴즈·숙련목표 없음 → 깊이가 '언급'으로 떨어져야 한다
- no_dl_ops:     good에서 딥러닝·서빙·MLOps 교과를 뺀 편성표 → 핵심·일반 기술 누락으로 크게 떨어져야 한다
- web_fullstack: 같은 시간의 웹 풀스택 과정 (다른 직무) → 낮아야 한다
- game_dev:      실제 에이전트가 만든 게임 프로그래머 편성표 (live run, 있으면) → 낮아야 한다

    python scripts/eval/build_fixtures.py [live.db 경로]
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.core.models import Curriculum

OUT = ROOT / "data" / "eval" / "ai_engineer" / "fixtures"


def subj(i, name, track, theory, practice, project, topics, objectives, assessment, quiz_topics=(), skills=(), deliverable="", plan=None):
    return {"id": f"S{i:02d}", "name": name, "track": track,
            "hours": {"theory": theory, "practice": practice, "project": project},
            "topics": topics, "objectives": objectives, "assessment": assessment, "concepts_taught": topics[:3],
            "quiz": [{"question": f"{name}: {t}에 대한 설명으로 옳은 것은?", "choices": [f"{t}의 핵심 개념", "무관 1", "무관 2", "무관 3"],
                      "answer": 1} for t in quiz_topics],
            "skill_target_ids": list(skills), "deliverable": deliverable, "project_plan": plan}


GOOD = [
    subj(1, "Python 프로그래밍과 자료구조", "common", 24, 40, 0,
         ["Python 문법", "자료구조와 알고리즘 기초", "Git과 GitHub 협업", "Linux 셸 기초"],
         ["Python으로 데이터 처리 스크립트를 작성한다", "Git으로 협업한다"], "코딩 과제 평가: Python 자료구조 구현",
         ["Python 문법", "자료구조"], ["K1"],
         deliverable="Python으로 구현한 자료구조 과제 코드를 Git 저장소에 올리고 팀원 코드 리뷰를 반영한 기록"),
    subj(2, "데이터 분석과 통계 기초", "common", 24, 40, 0,
         ["pandas·numpy 데이터 전처리", "기초 통계와 확률 분포", "가설 검정과 A/B 테스트", "SQL 데이터 추출"],
         ["데이터를 정제하고 탐색한다", "통계로 실험 결과를 해석한다"], "과제: SQL로 추출한 데이터의 전처리와 통계 분석 보고서",
         ["기초 통계", "SQL"], ["K1"],
         deliverable="SQL로 추출한 데이터를 pandas로 전처리하고 A/B 테스트 결과를 가설 검정으로 해석한 분석 보고서"),
    subj(3, "머신러닝 모델링과 평가", "track", 30, 50, 0,
         ["지도학습 회귀·분류 모델", "scikit-learn·XGBoost", "교차 검증과 평가 지표", "피처 엔지니어링과 데이터 누수"],
         ["문제에 맞는 머신러닝 모델을 고르고 평가한다"], "실습 평가: scikit-learn 모델 학습과 교차 검증 결과 보고",
         ["교차 검증", "회귀"], ["K2"],
         deliverable="scikit-learn·XGBoost 모델을 교차 검증으로 비교하고 피처 엔지니어링 전후 성능을 정리한 노트북"),
    subj(4, "딥러닝과 PyTorch", "track", 30, 60, 0,
         ["신경망과 역전파", "PyTorch 모델 구현과 학습 루프", "CNN 이미지 분류 컴퓨터 비전", "실험 관리 wandb"],
         ["PyTorch로 딥러닝 모델을 설계·학습한다"], "실습 평가: PyTorch CNN 모델 학습과 성능 개선",
         ["PyTorch", "역전파"], ["K2"],
         deliverable="PyTorch로 CNN 이미지 분류 모델을 학습하고 wandb로 실험을 기록해 성능을 개선한 코드"),
    subj(5, "Transformer와 LLM 이해", "track", 24, 40, 0,
         ["Transformer와 셀프 어텐션", "Hugging Face로 사전학습 모델 활용", "LLM 구조와 토크나이저", "LoRA 파인튜닝"],
         ["LLM의 동작 원리를 이해하고 파인튜닝한다"], "실습 평가: Hugging Face LoRA 파인튜닝 결과",
         ["Transformer", "LoRA 파인튜닝"], ["K3"],
         deliverable="Hugging Face 사전학습 모델을 LoRA로 파인튜닝하고 파인튜닝 전후 결과를 비교한 노트북"),
    subj(6, "LLM 애플리케이션: RAG와 에이전트", "track", 20, 56, 0,
         ["LLM API 활용과 프롬프트 엔지니어링", "임베딩과 벡터 DB", "RAG 파이프라인", "도구 호출 AI 에이전트", "LLM 평가셋과 LLM 판정"],
         ["RAG와 에이전트로 LLM 서비스를 만든다", "평가셋으로 품질을 검증한다"], "실습 평가: RAG 챗봇의 LLM 평가셋 결과",
         ["RAG", "에이전트"], ["K3"],
         deliverable="벡터 DB 기반 RAG 챗봇과 도구 호출 에이전트를 구현하고 LLM 평가셋으로 검증한 코드와 평가 리포트"),
    subj(7, "모델 서빙과 API 개발", "track", 16, 48, 0,
         ["FastAPI 추론 API", "Docker 컨테이너", "모델 서빙과 vLLM", "ONNX 추론 최적화"],
         ["학습한 모델을 API로 서빙한다"], "실습 평가: Docker로 모델 서빙 API 배포",
         ["모델 서빙", "Docker"], ["K4"],
         deliverable="학습한 모델을 FastAPI 추론 API로 만들고 Docker 이미지로 배포한 서비스 코드"),
    subj(8, "MLOps와 클라우드", "track", 16, 48, 0,
         ["AWS 클라우드 배포", "Kubernetes 기초", "MLflow 실험 관리와 모델 버전 관리", "Airflow 데이터 파이프라인", "모니터링"],
         ["클라우드에서 ML 파이프라인을 운영한다"], "실습 평가: MLOps 파이프라인 구축",
         ["MLOps", "Kubernetes"], ["K4"],
         deliverable="AWS에 MLflow 실험 관리와 Airflow 학습 파이프라인을 구성하고 모니터링 대시보드를 붙인 저장소"),
    subj(9, "기업 연계 팀 프로젝트", "capstone", 0, 0, 240,
         ["PyTorch 모델 학습", "RAG·에이전트 서비스", "FastAPI·Docker 모델 서빙", "A/B 테스트와 모델 평가"],
         ["팀으로 AI 서비스를 기획·구현·배포한다"], "프로젝트 평가: 모델 성능, 서빙, 평가셋 결과 발표",
         plan={"deliverables": ["PyTorch 또는 RAG 기반 모델과 평가셋, 실험 기록", "FastAPI·Docker로 배포한 서비스 URL과 README",
                                "A/B 테스트 또는 오프라인 평가 결과를 담은 최종 발표 자료"],
               "milestones": [{"weeks": "1", "goal": "기획", "output": "기획서와 데이터·평가셋 초안"},
                              {"weeks": "2~4", "goal": "모델 구현", "output": "베이스라인 모델과 실험 기록표"},
                              {"weeks": "5~6", "goal": "배포·평가", "output": "배포한 API와 평가 리포트"}]}),
]
GOOD_TARGETS = [
    {"id": "K1", "text": "Python과 SQL로 데이터를 전처리하고 통계로 해석한다", "level": "독립 수행", "subject_ids": ["S01", "S02"]},
    {"id": "K2", "text": "scikit-learn과 PyTorch로 모델을 학습하고 교차 검증으로 평가한다", "level": "독립 수행", "subject_ids": ["S03", "S04"]},
    {"id": "K3", "text": "Transformer 기반 LLM을 파인튜닝하고 RAG·에이전트 서비스를 만들어 평가셋으로 검증한다", "level": "응용", "subject_ids": ["S05", "S06"]},
    {"id": "K4", "text": "FastAPI와 Docker로 모델 서빙을 배포하고 MLOps 파이프라인과 Kubernetes를 운영한다", "level": "응용", "subject_ids": ["S07", "S08"]},
]

WEB = [
    subj(1, "HTML·CSS·JavaScript", "common", 30, 60, 0, ["HTML 구조", "CSS 레이아웃", "JavaScript 문법"], ["웹 페이지를 만든다"], "과제", ["JavaScript"], deliverable="JavaScript로 동작하는 반응형 웹 페이지"),
    subj(2, "React 프론트엔드", "track", 30, 70, 0, ["React 컴포넌트", "상태 관리", "라우팅"], ["SPA를 만든다"], "과제", ["React"], deliverable="React로 만든 SPA 화면과 상태 관리 코드"),
    subj(3, "Spring Boot 백엔드", "track", 30, 70, 0, ["Java", "Spring Boot REST API", "JPA"], ["REST API 서버를 만든다"], "과제", ["Spring"], deliverable="Spring Boot로 구현한 REST API 서버 코드"),
    subj(4, "데이터베이스와 SQL", "track", 20, 40, 0, ["MySQL", "SQL 질의", "인덱스"], ["DB를 설계한다"], "과제", ["SQL"], deliverable="MySQL 테이블 설계서와 SQL 질의 모음"),
    subj(5, "배포와 DevOps", "track", 16, 48, 0, ["Linux", "Docker", "AWS EC2 배포", "GitHub Actions CI/CD"], ["서비스를 배포한다"], "과제", ["Docker"], deliverable="Docker로 AWS EC2에 배포하고 GitHub Actions CI/CD를 붙인 저장소"),
    subj(6, "웹 서비스 팀 프로젝트", "capstone", 0, 0, 300, ["React", "Spring Boot", "AWS 배포"], ["웹 서비스를 완성한다"], "발표",
         plan={"deliverables": ["배포된 웹 서비스 URL과 README"], "milestones": []}),
]


def curriculum(title, subjects, targets=()):
    return Curriculum.model_validate({"title": title, "courses": [{"name": title, "subjects": subjects}],
                                      "skill_targets": list(targets)})


def mention_only() -> Curriculum:
    subs = []
    for s in json.loads(json.dumps(GOOD)):
        h = s["hours"]
        s["hours"] = {"theory": h["theory"] + h["practice"] + h["project"], "practice": 0, "project": 0}
        s["track"] = "track" if s["track"] == "capstone" else s["track"]
        s |= {"assessment": "", "quiz": [], "skill_target_ids": [], "deliverable": "", "project_plan": None}
        subs.append(s)
    return curriculum("AI 엔지니어 (이론 강의만)", subs)


def no_dl_ops() -> Curriculum:
    drop = {"S04", "S05", "S07", "S08"}
    subs = [s for s in json.loads(json.dumps(GOOD)) if s["id"] not in drop]
    cap = subs[-1]
    cap |= {"topics": ["데이터 분석 서비스 기획", "머신러닝 모델 평가", "A/B 테스트"],
            "concepts_taught": ["데이터 분석 서비스 기획", "머신러닝 모델 평가"],
            "objectives": ["팀으로 데이터 분석 서비스를 기획·구현한다"], "assessment": "프로젝트 평가: 모델 성능 발표",
            "project_plan": {"deliverables": ["scikit-learn 모델의 성능 평가 보고서와 A/B 테스트 결과를 정리한 데이터 분석 서비스 기획서"], "milestones": []}}
    targets = [t for t in GOOD_TARGETS if t["id"] == "K1"] + [
        {"id": "K2", "text": "scikit-learn으로 모델을 학습하고 교차 검증으로 평가한다", "level": "독립 수행", "subject_ids": ["S03"]}]
    return curriculum("AI 엔지니어 (딥러닝·서빙·MLOps 없음)", subs, targets)


def game_dev(db: Path) -> Curriculum | None:
    if not db.exists():
        return None
    con = sqlite3.connect(db)
    row = con.execute("select data from versions order by created_at desc limit 1").fetchone()
    return Curriculum.model_validate(json.loads(row[0])["curriculum"]) if row else None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sets = {"good": curriculum("AI 엔지니어 (기준)", GOOD, GOOD_TARGETS), "mention_only": mention_only(),
            "no_dl_ops": no_dl_ops(), "web_fullstack": curriculum("웹 풀스택 개발자", WEB)}
    if len(sys.argv) > 1 and (g := game_dev(Path(sys.argv[1]))):
        sets["game_dev"] = g
    for name, cur in sets.items():
        (OUT / f"{name}.json").write_text(cur.model_dump_json(indent=2), encoding="utf-8")
    print("저장:", ", ".join(sets))


if __name__ == "__main__":
    main()
