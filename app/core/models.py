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
    source_id: str | None = None     # 템플릿 근거 문서(RulePreset.sources) 연결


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
    decision: Literal["apply", "use_preset", "exclude"] | None = None   # c4e 운영자 결정
    decision_note: str = ""


class TemplateSource(BaseModel):
    """템플릿(사업 프리셋)을 이루는 근거 문서. 규칙의 근거(Evidence.source_id)가 이 id를 가리킨다."""

    id: str
    title: str
    kind: Literal["법령", "고시", "공고", "지침", "안내", "보도", "기타"] = "기타"
    grade: Literal["1차", "2차"] = "2차"     # 1차 = 법령·고시·공고 원문, 2차 = 안내·보도·전재
    issuer: str = ""                          # 발행 기관
    number: str = ""                          # 고시·공고 번호
    issued: str = ""                          # 발행·시행일 (YYYY-MM-DD)
    url: str = ""
    file: str = ""                            # data/regulations/ 아래 원문 파일 이름
    checked_at: str = ""                      # 마지막으로 원문을 확인한 날
    note: str = ""


class RulePreset(BaseModel):
    id: str
    name: str
    as_of: str | None = None
    verified: bool = False
    source_note: str = ""
    description: str = ""                     # 어떤 사업인지 한두 문장
    sources: list[TemplateSource] = Field(default_factory=list)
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


class QuizQuestion(BaseModel):
    """에이전트 생성기가 쓰는 교과별 객관식 문항. 정답·해설은 검증 보기에서 뺀다(p3)."""

    question: str
    choices: list[str]
    answer: int                       # 정답 보기 번호 1~4
    explanation: str = ""
    skill_target_ids: list[str] = Field(default_factory=list)


class SkillTarget(BaseModel):
    id: str
    text: str
    level: str = ""                   # 안내를 받아 수행 | 독립 수행 | 응용
    subject_ids: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)   # 생성 에이전트가 고른 핵심 기술 단어 2~5개 (루브릭 연결 검사 기준)


class Milestone(BaseModel):
    """팀 프로젝트 주차별 계획. weeks는 프로젝트 기준 상대 주차("1", "2~3") — 시간 배분이 바뀌어도 그대로 쓴다."""

    weeks: str
    goal: str
    output: str


class RubricItem(BaseModel):
    name: str
    points: int
    skill_target_ids: list[str] = Field(default_factory=list)
    good: str = ""                    # 잘한 기준 (만점 조건)


class ProjectPlan(BaseModel):
    """팀 프로젝트(capstone) 교과의 마일스톤·공통 산출물·루브릭 (에이전트 생성기 전용)."""

    milestones: list[Milestone] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    rubric: list[RubricItem] = Field(default_factory=list)


class ProficiencyMethod(BaseModel):
    method: str
    description: str
    timing: str = ""
    subject_ids: list[str] = Field(default_factory=list)


class CoursePlan(BaseModel):
    """생성 에이전트의 설계 계획(set_plan). 설계 의도 해석이 들어 있어 검증 보기에서 뺀다(p3)."""

    intent_summary: str = ""
    learning_goals: list[str] = Field(default_factory=list)
    # 채용 시장 동향 항목마다의 결정 (decide_trends): {item, decision: 반영|일부 반영|반영 안 함, reason, subject_ids, written_as}
    trend_decisions: list[dict] = Field(default_factory=list)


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
    # 에이전트 생성기 전용 (단발 생성·가져온 편성표에는 비어 있음)
    concepts_taught: list[str] = Field(default_factory=list)              # 뒤 교과 선수 개념 검사용 태그
    quiz: list[QuizQuestion] = Field(default_factory=list)
    skill_target_ids: list[str] = Field(default_factory=list)
    deliverable: str = ""                                                 # 일반 교과: 학생이 만들어 제출하는 것
    project_plan: ProjectPlan | None = None                               # 팀 프로젝트: 마일스톤·공통 산출물·루브릭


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
    # 에이전트 생성기 전용
    plan: CoursePlan | None = None
    skill_targets: list[SkillTarget] = Field(default_factory=list)
    proficiency_methods: list[ProficiencyMethod] = Field(default_factory=list)
    artifact_words: list[str] = Field(default_factory=list)   # 이 과정에서 결과물로 인정할 단어 (기본 목록에 더함)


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
    source: Literal["rule", "crosscheck", "persona", "reviewer", "intent", "student", "calibration", "practitioner"]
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
    change_summary: str = ""
    roster: list[str] = Field(default_factory=list)                                      # [J]
    checks: CheckReport | None = None
    schedule_checks: list[RuleResult] = Field(default_factory=list)
    persona_results: list[PersonaResult] = Field(default_factory=list)
    review: ReviewResult | None = None
    verdict: DesignVerdict | None = None
    findings: list[Finding] = Field(default_factory=list)
    debates: list[dict] = Field(default_factory=list)      # §4.3 발제 조건에 걸린 쟁점 (Phase 1: 감지만)
    detail: dict | None = None                               # c5b 상세 설계(목표·KC·단원·관문)
    locks: list[str] = Field(default_factory=list)          # c8b 잠근 교과 이름
    diff: dict | None = None                                 # 부모 버전 대비 바뀐 교과
    intent_check: dict | None = None                       # [I] 블라인드 검증 뒤 의도 대조 (검증 결과는 바꾸지 않음)
    instructions: list[Instruction] = Field(default_factory=list)
    operator_review: list[str] = Field(default_factory=list)
    auto_fixes: list[AutoFix] = Field(default_factory=list)
    # 에이전트 파이프라인 기록 (pipeline == "agent"일 때만 채움)
    pipeline: Literal["quick", "agent", "agent_practitioner"] = "quick"
    practitioner: dict | None = None                        # 현업 에이전트 결과 (agent_practitioner만)
    agent_checks: dict | None = None                         # check_* 5개 결과 (코드)
    agent_trace: list[dict] = Field(default_factory=list)    # 에이전트별 도구 호출·이유·결과
    journals: list[dict] = Field(default_factory=list)       # 학생 에이전트 수강 일지·보고
    rejections: list[dict] = Field(default_factory=list)     # 검증 결과로 생성 에이전트에 돌려보낸 기록
    diagnosis: dict | None = None                            # 실패 진단과 2회차 경로 (app/core/diagnosis.py)
    approved: GateRecord | None = None
    status: Literal["validating", "validated", "stopped", "failed"] = "validating"
    created_at: datetime = Field(default_factory=datetime.now)


# ── Phase 1: 과정 흐름 ───────────────────────────────────────

class Conditions(BaseModel):
    """c1a 과정 조건 + c1b 설계 의도. design_intent는 생성에만 쓰고 검증 입력에서 제거한다(p3)."""

    course_name: str = ""
    target_job: str = ""
    total_hours: int = Field(ge=1)
    months: float = Field(gt=0)
    days_per_week: int = Field(default=5, ge=1, le=7)
    daily_hours: float = Field(default=8, gt=0, le=12)
    start_date: str | None = None
    class_size: int | None = None
    job_code: str | None = None
    min_project_ratio: float = Field(default=0.3, ge=0, le=1)
    target: str = ""
    non_major_ratio: int = Field(default=50, ge=0, le=100)
    purpose: str = ""
    track: str = ""
    required_subjects: list[str] = Field(default_factory=list)
    # 모집·관리 운영 계획 (편성표 밖의 사실). 설계 의도와 달리 검증(학생·심사)에도 보여 준다.
    selection: str = ""                                           # 모집·선발 기준과 입과 전 준비(사전과정 등)
    entry_knowledge: list[str] = Field(default_factory=list)      # 입과 때 모든 참여자가 갖추는 것 (사전과정 이수 등)
    support_plan: str = ""                                        # 학습 관리·보충·중도이탈 방지
    design_intent: str = ""


class PersonaSpec(BaseModel):
    """평가 명단 한 명. [J] 기본·조건 추천·운영자 추가는 출처만 다르고 평가는 동등하다."""

    id: str
    name: str
    profile: str
    origin: Literal["base", "condition", "operator"] = "base"
    status: Literal["suggested", "active", "inactive"] = "active"
    # c6f 대상 요건 검사 결과(검사 전 None). 요건 밖이어도 운영자가 쓰기로 하면 평가에 들어간다(p4)
    eligible: bool | None = None
    eligibility_note: str = ""
    # 학생 에이전트용 구조화 카드. 비어 있으면 설명(profile)만 보고 연기한다
    group: Literal["major", "non_major"] = "non_major"     # 비전공자 비율 가중 평균에 쓴다
    knows: list[str] = Field(default_factory=list)          # 이미 아는 개념. "*" = 기초 전부
    doesnt_know: list[str] = Field(default_factory=list)
    review_hours: float = 2.0                               # 하루 복습 가능 시간
    concept_hours: float | None = None                      # 개념 하나 복습 시간. 비우면 기준값(learner.concept_hours)
    cares_about: str = ""
    # 커버 범위 판정 (docs/설계_커버리지_판정.md)
    level: int = Field(default=2, ge=1, le=5)               # 준비도: 1 = 기초 없음 … 5 = 실무 경험. 명단 정렬·생성 기준
    scope: Literal["cover", "support", "exclude"] = "cover"  # cover = 수료시켜야 함 · support = 불가피 포함(대책 필수) · exclude = 선발에서 제외


CRITERIA: dict[str, str] = {
    "difficulty": "난이도 적합성", "workload": "학습 분량", "flow": "학습 흐름",
    "career": "취업·포트폴리오 연계", "motivation": "흥미·동기",
}


class PersonaResult(BaseModel):
    persona_id: str
    name: str
    runs: int
    scores: dict[str, float]                 # CRITERIA 키 → 평균 점수
    score_reasons: dict[str, str] = Field(default_factory=dict)
    avg: float
    completion: Literal["ok", "risk", "no"]
    levels: dict[str, Literal["high", "mid", "low"]] = Field(default_factory=dict)   # 교과명 → 중앙값
    blockers: list[str] = Field(default_factory=list)
    issues: list[dict] = Field(default_factory=list)       # severity, problem, suggestion
    portfolio_level: str = ""
    spread: float = 0.0                      # 반복 평가 간 평균 점수 차이 (안정성)


class ReviewItem(BaseModel):
    item: str
    points: float
    expected: float
    reason: str = ""


class ReviewResult(BaseModel):
    summary: str = ""
    items: list[ReviewItem] = Field(default_factory=list)
    expected_total: float | None = None
    max_total: float | None = None
    issues: list[dict] = Field(default_factory=list)       # severity, problem, suggestion


class VerdictAxis(BaseModel):
    name: str
    passed: bool
    reasons: list[str]


class DesignVerdict(BaseModel):
    """c7a 2축 설계 판정: 규정(코드) × 학습자(페르소나). 심사 예상 점수는 참고용."""

    passed: bool
    rules: VerdictAxis
    learners: VerdictAxis
    warnings: list[str] = Field(default_factory=list)
    threshold: float = 3.0                   # 학습자 평균 합격 기준 (커버 대상 수료 가능과 함께 본다)
    avg: float = 0.0
    review_score: str | None = None
    # 커버 판정: {"covered": [...], "uncovered": [...], "support": [{"name", "completion"}], "excluded": [...], "weakest": 이름}
    coverage: dict | None = None


class Instruction(BaseModel):
    id: str
    text: str
    source: str = "instructor"               # instructor | operator | rule
    nature: Literal["objective", "ambiguous"] = "ambiguous"
    status: Literal["proposed", "accepted", "rejected", "applied"] = "proposed"


class GateRecord(BaseModel):
    gate: str
    by: str
    at: datetime = Field(default_factory=datetime.now)
    note: str = ""


class AutoFix(BaseModel):
    round: int
    violations: list[str]
    resolved: list[str] = Field(default_factory=list)
    remaining: list[str] = Field(default_factory=list)


Version.model_rebuild()
