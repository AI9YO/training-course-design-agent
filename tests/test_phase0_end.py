"""Phase 0 끝 조건: mock 공급자로 '가상 공고 → 규정 검사 결과'가 재현된다."""

import json

from app.agents.notice_rules import f1_ko_to_en
from app.core.rules.evidence import unmatched
from app.llm import Ledger, MockProvider
from app.services.rule_check import notice_to_check
from tests.conftest import SAMPLES


def test_fictional_notice_to_check_result(notice_text, regression_curriculum):
    led = Ledger()
    provider = MockProvider({"notice_rules": f1_ko_to_en(json.loads((SAMPLES / "f1_notice_rules_mock.json").read_text()))},
                            ledger=led)
    res = notice_to_check(provider, notice_text, "kdt_regular", regression_curriculum, project="demo")

    # 공고 값 우선: 공고 규정만으로 낸 원본 결과와 판정이 같다
    assert res.report.required_violations == 6 and not res.report.passed
    assert [c.passed for c in res.report.courses] == [False, True]

    by_id = {r.id: r for r in res.rules}
    assert by_id["F1-07"].merge_flag == "conflict" and by_id["F1-07"].conflict_with.value == 350   # 공고 800 vs 프리셋 350
    # 1일 상한: 공고 8시간 vs KDT 고시(제2026-32호 제14조②) 12시간 → 충돌, 공고 값 우선
    assert by_id["F1-12"].merge_flag == "conflict" and by_id["F1-12"].conflict_with.value == 12
    assert by_id["F1-16"].origin == "both"                                                         # 프로젝트 30% 일치
    assert "F1-07" in res.gate_blockers
    assert any(r.origin == "preset" and r.merge_flag == "missing_suspect" for r in res.rules)

    # 근거 인용이 공고 원문과 대조됐다
    notice_ev = [e for r in res.rules if r.origin != "preset" for e in r.evidence if e.url is None]
    assert notice_ev and all(e.matched is not None for e in notice_ev)
    assert unmatched(res.rules) == []                         # 팀원 D 원본 검증: 근거 인용 전부 원문 일치

    assert len(led.calls("demo")) == 1 and res.operator_questions
