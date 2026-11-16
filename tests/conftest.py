import json
from pathlib import Path

import pytest

from app.core.rules.adapters import curriculum_from_f3, rules_from_f1

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"


@pytest.fixture
def f1_profile() -> dict:
    return json.loads((SAMPLES / "f1_notice_rules_mock.json").read_text(encoding="utf-8"))


@pytest.fixture
def notice_rules(f1_profile):
    return rules_from_f1(f1_profile)


@pytest.fixture
def regression_curriculum():
    return curriculum_from_f3(json.loads((SAMPLES / "curriculum_regression.json").read_text(encoding="utf-8")))


@pytest.fixture
def notice_text() -> str:
    return (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")


@pytest.fixture
def client(tmp_path, monkeypatch):
    """앱 전역(저장소·원장)을 테스트마다 새 DB로 다시 만든다. 4단계는 기본값(에이전트 파이프라인)."""
    return _client(tmp_path, monkeypatch)


@pytest.fixture
def quick_client(tmp_path, monkeypatch):
    """4단계를 단발 호출 워크플로(UCA_PIPELINE=quick)로 돌리는 앱."""
    monkeypatch.setenv("UCA_PIPELINE", "quick")
    return _client(tmp_path, monkeypatch)


def _client(tmp_path, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("UCA_DB", str(tmp_path / "app.db"))
    monkeypatch.setenv("UCA_WORKSPACE", str(tmp_path / "ws"))
    import app.api.projects
    import app.config
    import app.deps
    import app.main
    for m in (app.config, app.deps, app.api.projects, app.main):
        importlib.reload(m)
    return TestClient(app.main.app)
