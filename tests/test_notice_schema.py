"""구조화 출력 스키마 키는 영문만 허용된다 — 실제 claude -p 호출에서 400으로 거절된 버그(2026-11-06) 회귀 방지."""

import json
import re

from app.agents.notice_rules import NoticeProfile, _to_f1_rule, f1_ko_to_en
from app.core.rules.adapters import rule_from_f1
from tests.conftest import SAMPLES

KEY = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")


def _keys(node):
    if isinstance(node, dict):
        for k, v in node.get("properties", {}).items():
            yield k
            yield from _keys(v)
        for v in node.values():
            if isinstance(v, (dict, list)):
                yield from _keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from _keys(v)


def test_schema_property_keys_are_ascii():
    bad = [k for k in _keys(NoticeProfile.model_json_schema()) if not KEY.match(k)]
    assert bad == []


def test_original_f1_output_round_trips():
    ko = json.loads((SAMPLES / "f1_notice_rules_mock.json").read_text(encoding="utf-8"))
    prof = NoticeProfile.model_validate(f1_ko_to_en(ko))
    assert len(prof.rules) == 40 and prof.operator_questions and prof.summary.title
    via_schema = [rule_from_f1(_to_f1_rule(r)) for r in prof.rules]
    direct = [rule_from_f1(r) for r in ko["rules"]]
    assert [r.model_dump() for r in via_schema] == [r.model_dump() for r in direct]


def test_all_agent_schemas_have_ascii_keys():
    from app.agents.debate_agents import ModeratorOut, Turn
    from app.agents.design import GenSchedule, InstructionsOut, IntentOut, PersonaEval, Review, SuggestOut
    from app.agents.detail import GoalsOut, UnitsOut
    from app.agents.forms import FormOut
    from app.agents.materials import Material, QuizAnswers
    from app.agents.prefill import PrefillOut
    from app.agents.student import StudentRun
    from app.agents.writers import WriterOut

    for m in (GenSchedule, PersonaEval, Review, InstructionsOut, IntentOut, SuggestOut, WriterOut, Material, QuizAnswers, Turn, ModeratorOut, GoalsOut, UnitsOut, FormOut, StudentRun, PrefillOut):
        bad = [k for k in _keys(m.model_json_schema()) if not KEY.match(k)]
        assert bad == [], (m.__name__, bad)
