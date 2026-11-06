"""Phase 0 끝 조건 경로: 공고 → 규정 추출(c4d) → 프리셋 병합([A]) → 규정 검사(c4a).

core는 llm을 import하지 않으므로 둘을 잇는 조립은 여기서 한다.
"""

from __future__ import annotations

from pydantic import BaseModel

from app.agents.notice_rules import NoticeProfile, extract_rules
from app.core.models import CheckReport, Curriculum, Rule
from app.core.rules.catalog import load_preset
from app.core.rules.engine import check
from app.core.rules.evidence import unmatched
from app.core.rules.merge import gate_blockers, merge
from app.llm.base import CallContext, Provider


class RuleCheckResult(BaseModel):
    preset_id: str
    rules: list[Rule]
    report: CheckReport
    gate_blockers: list[str]            # c4e에서 운영자가 확인해야 할 규정 id
    unmatched_evidence: list[tuple[str, str]]
    operator_questions: list[dict]
    summary: dict = {}


def notice_to_check(provider: Provider, notice_text: str, preset_id: str, curriculum: Curriculum,
                    project: str = "-", run_id: str | None = None) -> RuleCheckResult:
    notice_rules, profile = extract_rules(provider, notice_text,
                                          CallContext(project=project, step="notice_rules", run_id=run_id))
    rules = merge(load_preset(preset_id).rules, notice_rules)
    return _result(preset_id, rules, curriculum, profile)


def _result(preset_id: str, rules: list[Rule], curriculum: Curriculum, profile: NoticeProfile) -> RuleCheckResult:
    return RuleCheckResult(
        preset_id=preset_id, rules=rules, report=check(rules, curriculum),
        gate_blockers=[r.id for r in gate_blockers(rules)],
        unmatched_evidence=unmatched(rules),
        operator_questions=[q.model_dump() for q in profile.operator_questions], summary=profile.summary.model_dump(),
    )
