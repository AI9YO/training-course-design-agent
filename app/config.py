"""실행 설정. 환경 변수로만 바꾼다 (API 키는 없음 — 헤드리스 전용)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SAMPLES = DATA / "samples"
DB_PATH = Path(os.environ.get("UCA_DB", DATA / "app.db"))
PROJECT_BUDGET_USD = float(os.environ.get("UCA_PROJECT_BUDGET", "20"))
RUN_BUDGET_USD = float(os.environ.get("UCA_RUN_BUDGET", "5"))
# 접근 보호: "아이디:비밀번호"를 넣으면 모든 화면·API에 HTTP 기본 인증을 건다(같은 망의 다른 사람이 쓰지 못하게).
BASIC_AUTH = os.environ.get("UCA_BASIC_AUTH", "")
# 구독 한도 보호: 동시에 띄우는 claude -p 프로세스 수 상한(모든 과정 합산)
MAX_CONCURRENCY = int(os.environ.get("UCA_MAX_CONCURRENCY", "4"))
# 서비스 이름(브랜드). 출시 이름이 정해지면 환경 변수로만 바꾼다(docs/브랜딩_계획.md)
BRAND_NAME = os.environ.get("UCA_BRAND_NAME", "훈련과정 설계 에이전트")
BRAND_TAGLINE = os.environ.get("UCA_BRAND_TAGLINE", "공고 분석부터 편성표 검증·제출 서류까지")
WORKSPACE = Path(os.environ.get("UCA_WORKSPACE", ROOT / "workspace"))   # 업로드 원본·채운 서식 파일
# 4단계 생성·검증 방식: agent = 도구를 쓰는 생성·검증·학생 에이전트(기본), quick = 단발 호출 워크플로(빠르고 싸다)
PIPELINE = os.environ.get("UCA_PIPELINE", "agent")
# 둘러보기 안내 과정 사본(data/tour)을 demo 모드에 심을지. 0이면 끈다
TOUR = os.environ.get("UCA_TOUR", "1") != "0"
