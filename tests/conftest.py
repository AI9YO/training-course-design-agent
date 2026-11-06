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
