"""실행 설정. 환경 변수로만 바꾼다."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SAMPLES = DATA / "samples"
# 둘러보기 안내 과정 사본(data/tour)을 demo 모드에 심을지. 0이면 끈다
TOUR = os.environ.get("UCA_TOUR", "1") != "0"
DB_PATH = Path(os.environ.get("UCA_DB", DATA / "app.db"))
PROJECT_BUDGET_USD = float(os.environ.get("UCA_PROJECT_BUDGET", "20"))
RUN_BUDGET_USD = float(os.environ.get("UCA_RUN_BUDGET", "5"))
# 접근 보호: "아이디:비밀번호"를 넣으면 모든 화면·API에 HTTP 기본 인증을 건다(같은 망의 다른 사람이 쓰지 못하게).
BASIC_AUTH = os.environ.get("UCA_BASIC_AUTH", "")
# Claude 인증 방식: subscription = 이 컴퓨터의 Claude Code 로그인(구독, 기본) | api_key = ANTHROPIC_API_KEY로 과금(서버 배포용).
# subscription이면 실수로 API 키 과금이 생기지 않게 자식 프로세스에서 키 환경 변수를 지운다.
CLAUDE_AUTH = os.environ.get("UCA_CLAUDE_AUTH", "subscription")
if CLAUDE_AUTH not in ("subscription", "api_key"):
    raise SystemExit(f"UCA_CLAUDE_AUTH는 subscription 또는 api_key여야 해요: {CLAUDE_AUTH!r}")
if CLAUDE_AUTH == "api_key" and not os.environ.get("ANTHROPIC_API_KEY"):
    raise SystemExit("UCA_CLAUDE_AUTH=api_key인데 ANTHROPIC_API_KEY가 없어요.")
# 구독 한도 보호: 동시에 띄우는 claude -p 프로세스 수 상한(모든 과정 합산)
MAX_CONCURRENCY = int(os.environ.get("UCA_MAX_CONCURRENCY", "4"))
# 에이전트 실행 방식: api = Anthropic API 직접 호출(프로세스를 띄우지 않아 메모리가 적게 든다) | cli = Claude Code(claude -p)
# api는 학생·현업 에이전트에만 쓰고 ANTHROPIC_API_KEY가 있어야 한다. 키가 없으면(로컬 구독 로그인) cli로 돈다.
# 생성·검증 에이전트는 이번 변경에서 cli 그대로.
AGENT_RUNTIME = os.environ.get("UCA_AGENT_RUNTIME", "api")
if AGENT_RUNTIME not in ("api", "cli"):
    raise SystemExit(f"UCA_AGENT_RUNTIME은 api 또는 cli여야 해요: {AGENT_RUNTIME!r}")
# NCS 기준표를 생성 에이전트에게 줄지 (기본 켬). 0이면 NCS 도구 2개와 프롬프트의 NCS 안내가 빠진다 — NCS 효과 비교용
NCS = os.environ.get("UCA_NCS", "1") != "0"
# api 방식 에이전트의 동시 실행 상한 (claude -p 프로세스 상한 MAX_CONCURRENCY와 따로)
API_CONCURRENCY = int(os.environ.get("UCA_API_CONCURRENCY", "8"))
# api 방식 일시 오류(429·529·5xx·네트워크) 재시도 횟수 — SDK의 max_retries
API_MAX_RETRIES = int(os.environ.get("UCA_API_MAX_RETRIES", "4"))
# 평가 API(POST /api/eval/judge) — 데모 서버에서만 1. 운영은 꺼 둔다 (평가는 생성 에이전트와 분리)
EVAL_API = os.environ.get("UCA_EVAL_API", "") == "1"
# 서비스 이름(브랜드). 출시 이름이 정해지면 환경 변수로만 바꾼다(docs/브랜딩_계획.md)
BRAND_NAME = os.environ.get("UCA_BRAND_NAME", "훈련과정 설계 에이전트")
BRAND_TAGLINE = os.environ.get("UCA_BRAND_TAGLINE", "공고 분석부터 편성표 검증·제출 서류까지")
WORKSPACE = Path(os.environ.get("UCA_WORKSPACE", ROOT / "workspace"))   # 업로드 원본·채운 서식 파일


def _code_version() -> str:
    """지금 돌고 있는 코드의 git 커밋 (예: e974dd6, 커밋 안 한 수정이 있으면 e974dd6-dirty).
    작업마다 저장해 평가 지표를 '코드 수정 전/후'로 나눠 본다. git이 없으면 UCA_CODE_VERSION 또는 빈 값."""
    if v := os.environ.get("UCA_CODE_VERSION"):
        return v
    import subprocess
    try:
        return subprocess.run(["git", "-C", str(ROOT), "describe", "--always", "--dirty", "--abbrev=7"],
                              capture_output=True, text=True, timeout=5, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


CODE_VERSION = _code_version()   # 앱을 켤 때 한 번 (update.sh가 앱을 다시 켜므로 반영 뒤 새 값)
# 4단계 생성·검증 방식: agent_practitioner = 생성·검증·학생 + 현업 에이전트(기본, 현업 지적도 1회 반영),
# agent = 생성·검증·학생 에이전트(비교용), quick = 단발 호출 워크플로(빠르고 싸다)
PIPELINE = os.environ.get("UCA_PIPELINE", "agent_practitioner")
# 현업 모드에서 비전공자 비율(%)이 이 값 이상이면 학생 의견을 우선한다. 미만이면 학생 사유(수료 불가 등)는 반려·불합격 대신 경고
STUDENT_PRIORITY_RATIO = float(os.environ.get("UCA_STUDENT_PRIORITY_RATIO", "80"))
# 현업 우선이어도 학생 사유(수료 불가·학생 3명 이상 '하')로 반려할지. 반려는 현업 지적과 같은 1회 라운드에 합친다 (기본 끔, 과정 data.student_reject가 우선)
STUDENT_REJECT = os.environ.get("UCA_STUDENT_REJECT", "0") == "1"
# 검증 에이전트(LLM 검토)를 돌릴지. 끄면 생성·학생·현업 에이전트와 코드 점검만 쓴다 (기본 끔, 켜려면 UCA_VALIDATOR_AGENT=1)
VALIDATOR_AGENT = os.environ.get("UCA_VALIDATOR_AGENT", "0") == "1"
