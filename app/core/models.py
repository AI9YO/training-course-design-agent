"""공통 데이터 모델 (설계서 §5.2).

코드 키는 영문 snake_case, 화면 표기는 LABELS 사전으로 분리한다.
Phase 0은 규칙 검사 경로에 필요한 모델과 §4.1 공존용 필드를 먼저 둔다.
Phase 1 이후 모델(Version 세부, DetailDesign 등)은 해당 단계에서 채운다.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

# ── 용어 통일 ────────────────────────────────────────────────

CheckStatus = Literal["fail", "warn", "unverified", "info", "pass"]
Severity = Literal["critical", "major", "minor"]
Grade = Literal["required", "conditional", "recommended", "human_check"]
Method = Literal["compute", "judge", "statement", "human_check"]
Op = Literal[">=", "<=", ">", "<", "==", "between", "in"]

LABELS: dict[str, str] = {
    "fail": "위반", "warn": "주의", "unverified": "미확인", "info": "참고", "pass": "통과",
    "critical": "치명적", "major": "개선 권장", "minor": "사소함",
    "high": "상", "mid": "중", "low": "하",
    "ok": "가능", "risk": "위험", "no": "불가",
    "required": "필수", "conditional": "조건부", "recommended": "권장", "human_check": "사람 확인",
    "compute": "계산", "judge": "판단", "statement": "기재",
    "preset": "프리셋", "notice": "공고", "both": "둘 다",
    "missing_suspect": "누락 의심", "conflict": "충돌", "notice_only": "공고 고유",
}


class Placeholder(BaseModel):
    """빈칸 공통형. 화면에는 `[확인 필요: 사유]`로 표시한다 (p2)."""

    reason: str

    def __str__(self) -> str:  # pragma: no cover - 표시용
        return f"[확인 필요: {self.reason}]"


# ── 규정 ─────────────────────────────────────────────────────

class Evidence(BaseModel):
    location: str
    quote: str
    matched: bool | None = None      # 공고 원문 대조 결과 (None = 대조 전)
    url: str | None = None


class Condition(BaseModel):
    metric: str
    op: Op
    value: Any
    unit: str = ""


class Rule(BaseModel):
    id: str
    item: str
    grade: Grade
    method: Method
    condition: Condition | None = None
    description: str = ""
    on_violation: str = ""
    scope: str = "course"            # course | institution | submission
    evidence: list[Evidence] = Field(default_factory=list)
    confidence: float = 1.0
    confirmed_by: str | None = None
    verified: bool = True            # 프리셋 값이 1차 출처로 확인됐는지 (Q4: 미검증 프리셋은 False)
    origin: Literal["preset", "notice", "both"] = "notice"        # [A]
    merge_flag: Literal["missing_suspect", "conflict", "notice_only"] | None = None
    conflict_with: Condition | None = None                           # [A] 충돌 시 프리셋 값 보존


class RulePreset(BaseModel):
    id: str
    name: str
    as_of: str | None = None
    verified: bool = False
    source_note: str = ""
    rules: list[Rule]


# ── 편성표 ───────────────────────────────────────────────────

class HourSplit(BaseModel):
    theory: float = 0
    practice: float = 0
    project: float = 0
    onsite: float = 0
    remote_live: float = 0
    remote_async: float = 0

    @property
    def total(self) -> float:
        return self.theory + self.practice + self.project

    @property
    def delivery_total(self) -> float:
        return self.onsite + self.remote_live + self.remote_async


class Prediction(BaseModel):
    level: Literal["high", "mid", "low"]
    stuck: bool = False
    reason: str = ""


class Observation(BaseModel):
    completion: float | None = None
    quiz_rate: float | None = None
    stuck_events: int = 0


class ComplianceNote(BaseModel):
    rule_id: str | None = None
    article: str = ""
    claim: str = ""


class Subject(BaseModel):
    id: str = ""
    name: str
    track: Literal["common", "track", "capstone"] = "common"
    week_start: int | None = None
    week_end: int | None = None
    hours: HourSplit = Field(default_factory=HourSplit)
    instructor_type: str = ""        # 현직자 | 기업인증 | 기타
    prerequisites: list[str] = Field(default_factory=list)
    objectives: list[str] = Field(default_factory=list)
    assessment: str = ""
    topics: list[str] = Field(default_factory=list)
    rationale: str = ""                                       # p3: 검증 입력에서 제거
    compliance_notes: list[ComplianceNote] = Field(default_factory=list)   # [B] p3: 제거
    predicted: dict[str, Prediction] = Field(default_factory=dict)        # [D]
    observed: dict[str, Observation] | None = None                       # [D]


class Course(BaseModel):
    name: str
    job_code: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    days_per_week: int | None = None
    daily_hours: float | None = None
    class_size: int | None = None
    subjects: list[Subject] = Field(default_factory=list)


class Curriculum(BaseModel):
    title: str = ""
    summary: str = ""
    courses: list[Course]


# ── 검사 결과 ────────────────────────────────────────────────

class Location(BaseModel):
    course: str | None = None
    subject_id: str | None = None
    week: int | None = None


class RuleResult(BaseModel):
    rule_id: str
    item: str
    grade: Grade
    course: str
    criterion: str
    actual: Any = None
    status: CheckStatus
    on_violation: str = ""
    origin: Literal["preset", "notice", "both"] = "notice"


class CourseCheck(BaseModel):
    course: str
    passed: bool
    metrics: dict[str, Any]
    results: list[RuleResult]
    integrity_issues: list[str]


class CheckReport(BaseModel):
    passed: bool
    required_violations: int
    conditional_violations: int
    courses: list[CourseCheck]
    instructions: list[str] = Field(default_factory=list)   # 생성 에이전트에 돌려줄 수정 지시


class Finding(BaseModel):
    """모든 검증 지적의 공통형."""

    id: str = ""
    source: Literal["rule", "crosscheck", "persona", "reviewer", "intent", "student", "calibration"]
    nature: Literal["objective", "ambiguous"]               # [F]
    consistency: str | None = None
    merged_into: str | None = None                          # §4.3 병합·기각돼도 보존
    rejected_reason: str | None = None
    debate_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    severity: Severity
    target: Location = Field(default_factory=Location)
    problem: str
    evidence: list[Evidence] = Field(default_factory=list)
    suggestion: str = ""


# ── 페르소나·버전 (Phase 0: 공존 필드만) ─────────────────────

class Persona(BaseModel):
    id: str
    name: str
    background: str = ""
    level: str = ""
    origin: Literal["base", "condition", "operator"] = "base"     # [J] 출처만 기록, 평가는 동등
    status: Literal["suggested", "active", "inactive"] = "active"
    eligible: bool | None = None
    reading_prompt: str = ""


class Version(BaseModel):
    project_id: str
    no: int
    round: int = 1
    origin: Literal["generated", "revised", "feedback_applied", "manual"] = "generated"   # [H]
    depth: Literal["schedule", "detailed"] = "schedule"                                 # [C]
    parent: int | None = None
    curriculum: Curriculum
    roster: list[str] = Field(default_factory=list)                                      # [J]
    checks: CheckReport | None = None
    findings: list[Finding] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
