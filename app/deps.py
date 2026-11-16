"""앱 전역 객체: 저장소 · 원장 · 공급자 · 흐름. 모드(live/demo)별로 공급자가 다르고 섞이지 않는다."""

from __future__ import annotations

from typing import Literal

from app import config
from app.agents.agentic.policies import DEMO as DEMO_POLICIES
from app.demo import demo_provider
from app.llm import ClaudeCLIProvider, Ledger, Provider
from app.services.workflow import Workflow
from app.store.db import Store

Mode = Literal["live", "demo"]

store = Store(config.DB_PATH)
ledger = Ledger(config.DB_PATH, project_limit=config.PROJECT_BUDGET_USD, run_limit=config.RUN_BUDGET_USD)
store.fail_stale_jobs()


def provider(mode: str) -> Provider:
    """live = Claude Code 헤드리스 실제 호출, demo = 시연용 고정 응답."""
    return ClaudeCLIProvider(ledger=ledger) if mode == "live" else demo_provider(ledger)


workflow = Workflow(store, provider, pipeline=config.PIPELINE, policies=DEMO_POLICIES)
