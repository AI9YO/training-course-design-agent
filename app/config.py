"""실행 설정. 환경 변수로만 바꾼다 (API 키는 없음 — 헤드리스 전용)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SAMPLES = DATA / "samples"
DB_PATH = Path(os.environ.get("UCA_DB", DATA / "app.db"))
PROVIDER = os.environ.get("UCA_PROVIDER", "mock")          # mock | claude_cli
PROJECT_BUDGET_USD = float(os.environ.get("UCA_PROJECT_BUDGET", "20"))
RUN_BUDGET_USD = float(os.environ.get("UCA_RUN_BUDGET", "5"))
