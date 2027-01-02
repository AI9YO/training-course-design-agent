"""생성 에이전트의 도구 29개와 작업 공간.

이식: Content_Agent generator_agent (tools.py · workspace.py). 저장 형식은 이 서비스의 Curriculum.
AI는 편성표를 한 번에 글로 쓰지 않고 도구로 교과를 하나씩 쓰고 고친다. 숫자(시간·주차)는 allocate_hours가 계산한다.
"""

from __future__ import annotations

import math
import re

from app.agents.agentic.learner import with_entry_knowledge
from app.agents.agentic.runtime import Tool, Toolbox
from app.agents.design import _rules_brief
from app.core import agent_checks as ac
from app.core.detail_checks import check_details
from app.core.models import (
    ComplianceNote,
    Conditions,
    Course,
    CoursePlan,
    Curriculum,
    HourSplit,
    Milestone,
    PersonaSpec,
    ProficiencyMethod,
    ProjectPlan,
    QuizQuestion,
    RubricItem,
    Rule,
    SkillTarget,
    Subject,
)
from app.core.preflight import end_date, project_ratio_floor, total_weeks, weekly_hours

QUIZ_CHOICES = 4
TREND_DECISIONS = ["반영", "일부 반영", "반영 안 함"]
OUTSIDE_REASON_MIN = 10         # 반려 뒤 '반드시 고칠 교과'가 아닌 교과를 고칠 때 이유 최소 글자 수
MAX_FINISH_OVERRIDE = 3          # finish가 이만큼 거부되면 unresolved에 이유를 적고 끝낼 수 있다
NCS_TOOLS = ("get_ncs_units", "get_ncs_unit")
_NCS_SPAN = re.compile(r"<ncs>(.*?)</ncs>", re.DOTALL)


def generator_prompt(has_ncs: bool) -> str:
    """생성 에이전트 프롬프트. NCS 기준표가 없으면(분야에 없음·UCA_NCS=0) <ncs>…</ncs> 안내를 통째로 뺀다."""
    from app.agents.design import _prompt

    return _NCS_SPAN.sub(r"\1" if has_ncs else "", _prompt("generator_agent"))


CONTENT_FIELDS = {"name", "objectives", "topics", "concepts_taught"}
EDITABLE = {"name", "track", "objectives", "topics", "assessment", "deliverable", "prerequisites", "concepts_taught",
            "instructor_type", "rationale"}
TRACKS = ["common", "track", "capstone"]
INSTRUCTORS = ["현직자", "기업인증", "기타"]

_SUBJECT_PROPS = {
    "name": {"type": "string", "description": "교과명"},
    "track": {"type": "string", "enum": TRACKS,
              "description": "common=기초·공통, track=직무 심화, capstone=팀 프로젝트·기업 과제(프로젝트 시간으로 계산)"},
    "objectives": {"type": "array", "items": {"type": "string"}, "description": "학습목표 2~4개, 행동 동사"},
    "topics": {"type": "array", "items": {"type": "string"}, "description": "핵심 학습 내용 2~4개"},
    "assessment": {"type": "string", "description": "평가 방법 (어떻게 보나)"},
    "deliverable": {"type": "string", "description": "일반 교과 필수: 학생이 이 교과에서 만들어 제출하는 것. 이 교과 내용 단어를 넣어 15자 이상. "
                    "형태는 그 교과의 실무에서 실제로 내는 것으로. 팀 프로젝트는 set_project_plan을 쓴다"},
    "prerequisites": {"type": "array", "items": {"type": "string"},
                      "description": "이 교과를 듣기 전에 알아야 하는 개념 태그 (앞 교과 concepts_taught와 같은 말로)"},
    "concepts_taught": {"type": "array", "items": {"type": "string"},
                        "description": "이 교과에서 가르치는 개념 태그 (뒤 교과 선수 개념 검사에 쓰임)"},
    "instructor_type": {"type": "string", "enum": INSTRUCTORS},
    "rationale": {"type": "string", "description": "이 위치·구성으로 둔 이유 한 문장"},
}


def _subject_text(s: Subject) -> str:
    """교과에서 동향 반영을 찾을 글: 이름·목표·내용·개념·제출물·프로젝트 계획."""
    parts = [s.name, *s.objectives, *s.topics, *s.concepts_taught, s.deliverable, s.assessment]
    if s.project_plan:
        parts += [m.goal + " " + m.output for m in s.project_plan.milestones] + list(s.project_plan.deliverables)
        parts += [r.name + " " + r.good for r in s.project_plan.rubric]
    return " ".join(p for p in parts if p)


def _tokens(q: str) -> list[str]:
    return [t for t in re.split(r"[\s,·/]+", q.lower()) if len(t) >= 2]


def keyword_search(chunks: list[dict], query: str, field: str, limit: int) -> list[dict]:
    toks = _tokens(query)
    scored = sorted(((sum(c[field].lower().count(t) for t in toks), i, c) for i, c in enumerate(chunks)),
                    key=lambda x: (-x[0], x[1]))
    return [c for s, _, c in scored if s > 0][:limit]


class GeneratorToolbox(Toolbox):
    agent = "생성 에이전트"

    def __init__(self, c: Conditions, rules: list[Rule], *, notice_summary: dict | None = None,
                 criteria: list[dict] | None = None, domain: dict | None = None, articles: list[dict] = (),
                 announcement: str = "", parent: Curriculum | None = None, feedback: list[str] = (),
                 locks: list[str] = (), roster: list[PersonaSpec] = (), must_fix: dict[str, str] | None = None,
                 market: dict | None = None, ncs: list[dict] = ()):
        super().__init__()
        self.c, self.rules = c, rules
        self.roster = [p for p in roster if p.status == "active"]
        self.notice_summary, self.criteria, self.domain = notice_summary or {}, criteria or [], domain or {}
        self.market = market                           # 채용 시장 요약 (app/market/trend.py) — 참고 자료
        self.ncs = list(ncs)
        self.ncs_seen: list[str] = []                  # get_ncs_unit으로 본 능력단위 code                           # NCS 능력단위 기준표 (app/core/ncs.py) — 계획 전에 보는 레퍼런스
        self.articles = list(articles)                 # 조문 검색 풀 (내장 + 올린 규정)
        self.passages = [{"text": p.strip()} for p in re.split(r"\n\s*\n", announcement or "") if p.strip()]
        self.revise = parent is not None
        self.feedback: list[dict] = [{"source": "운영자", "problem": f, "suggestion": ""} for f in feedback]
        self.must_fix: dict[str, str] = {}
        self.locks = list(locks)
        self.touched: set[str] = set()
        self.stale_quiz: set[str] = set()
        self.searched: list[str] = []                  # 생성기가 본 조문 머리 (crosscheck가 대조)
        self.changes: list[dict] = []
        self.failed_finish = 0
        self.summary, self.unresolved = "", ""
        self.rejected = False                          # 자동 반려 뒤 수정 중 (지정 밖 수정에 이유를 요구한다)
        self.outside_edits: list[dict] = []            # 반려 뒤 반드시 고칠 교과 밖에서 고친 것 (운영자 확인용)
        if parent is not None:
            self.cur = parent.model_copy(deep=True)
            for s in self.subs:
                s.predicted, s.observed = {}, None
        if must_fix:
            self.must_fix = dict(must_fix)             # 2회차 표적 수정: check_coverage가 손대지 않으면 FAIL
        if parent is None:
            self.cur = Curriculum(title=c.course_name or c.target_job, courses=[Course(
                name=c.course_name or c.target_job or "과정", job_code=c.job_code, start_date=c.start_date,
                end_date=end_date(c), days_per_week=c.days_per_week, daily_hours=c.daily_hours,
                class_size=c.class_size)])

    # ── 공통 ──
    @property
    def subs(self) -> list[Subject]:
        return self.cur.courses[0].subjects

    def subject(self, sid: str) -> Subject | None:
        return next((s for s in self.subs if s.id == sid), None)

    def _locked(self, s: Subject) -> bool:
        return s.name in self.locks

    def _log(self, target: str, action: str, reason: str, source: str = "설계") -> None:
        self.changes.append({"target": target, "action": action, "reason": reason, "source": source})

    def _reweek(self) -> None:
        """교과 순서와 시간으로 주차를 다시 계산한다 (코드). 1주차부터 빈틈없이 이어 붙인다."""
        per_week = weekly_hours(self.c)
        acc = 0.0
        for s in self.subs:
            start = int(round(acc, 6) // per_week) + 1
            acc += s.hours.total
            s.week_start, s.week_end = start, max(math.ceil(round(acc, 6) / per_week), start)

    def _new_id(self) -> str:
        n = len(self.subs) + 1
        while self.subject(f"S{n:02d}"):
            n += 1
        return f"S{n:02d}"

    def report(self) -> dict:
        rep = ac.run_all(self.cur, self.c, self.rules, must_fix=self.must_fix, touched=self.touched,
                         stale_quiz=self.stale_quiz)
        trend = self._trend_issues()
        if trend or self._trend_items():
            rep["results"]["check_trends"] = {"check": "check_trends", "pass": not trend, "issues": trend}
            rep["fail_count"] += len(trend)
            rep["pass"] = rep["pass"] and not trend
        return rep

    # ── 도구 목록 ──
    def tools(self) -> list[Tool]:
        tools = [
            Tool("get_brief", "과정 조건, 설계 의도(최우선), 공고 요약, 수정 모드 여부를 본다. 작업을 시작할 때 먼저 쓴다.", fn=self.get_brief),
            Tool("get_rules", "확정된 규정과 코드가 계산한 목표치(총시간, 주당 시간, 편성 주수, 프로젝트 최소 시간)를 본다. 시간 배분 전에 쓴다.",
                 fn=self.get_rules),
            Tool("search_regulations", "운영 규정 조문을 찾는다. 규정 근거가 필요할 때 쓴다. 여기서 본 조문만 add_compliance_note에 인용할 수 있다.",
                 {"query": {"type": "string", "description": "찾을 주제 (예: 프로젝트, 원격, 평가)"}}, ["query"], self.search_regulations),
            Tool("search_announcement", "업로드한 공고·심사기준에서 관련 구절을 찾는다. 공고의 요구사항·심사 기준을 확인할 때 쓴다.",
                 {"query": {"type": "string"}}, ["query"], self.search_announcement),
            Tool("get_reference", "분야 이름과 설명을 본다. 교과 구성과 다룰 기술은 정해진 목록 없이 직접 설계한다.",
                 fn=self.get_reference),
            Tool("get_market_trend", "채용 시장 참고 자료를 본다: 최근 공고의 지원 자격·우대사항 기술, 실무에서 하는 일. "
                 "교과 구성과 프로젝트를 잡을 때 참고한다(무조건 넣을 목록이 아니다).", fn=self.get_market_trend),
            Tool("get_ncs_units", "NCS(국가직무능력표준) 능력단위 목록을 본다: 이 직무 분야의 능력단위마다 이름과 한 줄 목표. "
                 "국가가 정한 '이 직무에서 할 수 있어야 하는 일' 기준표다. 채용 시장 항목을 decide_trends로 다 정한 뒤, set_plan 전에 보고, 이 과정의 설계 의도와 대상 직무에 맞는 "
                 "능력단위를 골라 get_ncs_unit으로 자세히 본다. 모든 능력단위를 넣을 필요는 없다.",
                 {"subdivision": {"type": "string", "description": "선택: 세분류 이름으로 좁힌다 (예: 인공지능모델링). 비우면 전체"}},
                 [], self.get_ncs_units),
            Tool("get_ncs_unit", "고른 NCS 능력단위의 능력단위요소와 수행준거(그 일을 해냈다고 볼 기준 문장)를 본다. "
                 "수행준거는 과정이 최소한 길러야 할 역량으로 참고해 set_plan의 과정 학습 목표와 교과 구성에 반영한다. 그대로 옮겨 적을 목록은 아니다.",
                 {"codes": {"type": "array", "items": {"type": "string"}, "description": "get_ncs_units의 code (여러 개 가능)"}},
                 ["codes"], self.get_ncs_unit),
            Tool("decide_trends", "채용 시장 자료의 decision_items마다 '반영 / 일부 반영 / 반영 안 함'과 이유를 정한다(나눠서 여러 번 불러도 된다). "
                 "반영·일부 반영은 넣은 교과 id와 교과에 쓴 말(written_as)을 적는다. 교과를 쓰기 전에 모든 항목을 정한다.",
                 {"decisions": {"type": "array", "items": {"type": "object", "properties": {
                     "item": {"type": "string", "description": "decision_items의 이름 그대로"},
                     "decision": {"type": "string", "enum": TREND_DECISIONS},
                     "reason": {"type": "string", "description": "왜 그렇게 정했는지 (과정 목표·대상·시간 기준), 10자 이상"},
                     "subject_ids": {"type": "array", "items": {"type": "string"}, "description": "반영·일부 반영: 넣을 교과 id (교과를 쓴 뒤 채워도 된다)"},
                     "written_as": {"type": "string", "description": "반영·일부 반영: 교과 내용에 쓴 말 (예: 'Agent System' → '에이전트'). 비우면 item 그대로 찾는다"}},
                     "required": ["item", "decision", "reason"]}}},
                 ["decisions"], self.decide_trends),
            Tool("check_trends", "코드 점검: 채용 시장 항목마다 결정했는지, 반영한다고 한 항목이 그 교과에 실제로 있는지. FAIL은 finish를 막는다.",
                 fn=lambda: self._check("check_trends") if "check_trends" in self.report()["results"] else {"pass": True, "issues": []}),
            Tool("get_persona_feedback", "수정 모드: 반려 사유나 운영자가 고른 지적, 반드시 고칠 교과를 본다. 수정을 시작할 때 쓴다.",
                 fn=self.get_persona_feedback),
            Tool("get_draft", "지금 초안을 본다. scope='summary'는 전체 요약, 교과 id를 넣으면 그 교과 상세.",
                 {"scope": {"type": "string"}}, [], self.get_draft),
            Tool("get_locks", "운영자가 잠근(바꾸면 안 되는) 교과 목록을 본다. 수정 모드에서 고치기 전에 쓴다.", fn=self.get_locks),
            Tool("set_plan", "교과를 쓰기 전에 설계 의도(수료생이 누구를 위해 무엇을 만들고 어떤 조건을 만족해야 하는지)와 과정 학습 목표를 정한다.",
                 {"intent_summary": {"type": "string"}, "learning_goals": {"type": "array", "items": {"type": "string"}}},
                 ["intent_summary", "learning_goals"], self.set_plan),
            Tool("add_subject", "교과 하나를 추가한다. 시간은 넣지 않는다(allocate_hours가 정함). position(0부터)을 주면 그 자리에 넣는다.",
                 {**_SUBJECT_PROPS, "position": {"type": "integer"}}, ["name", "track", "objectives", "topics", "assessment"],
                 self.add_subject),
            Tool("update_subject", "교과 일부를 고친다. 바꿀 항목만 fields에 넣는다. 시간은 바꿀 수 없다(allocate_hours를 쓴다).",
                 {"subject_id": {"type": "string"}, "fields": {"type": "object", "description": f"바꿀 항목: {sorted(EDITABLE)}"},
                  "reason": {"type": "string"}, "source": {"type": "string", "description": "점검 위반 | 학생 피드백 | 검증 | 운영자 | 설계"}},
                 ["subject_id", "fields", "reason"], self.update_subject),
            Tool("remove_subject", "교과를 뺀다. 필수 교과를 덮는 유일한 교과나 잠긴 교과는 뺄 수 없다.",
                 {"subject_id": {"type": "string"}, "reason": {"type": "string"}}, ["subject_id", "reason"], self.remove_subject),
            Tool("move_subject", "교과 순서를 바꾼다. 선수 개념 순서가 어긋날 때 쓴다. 주차는 코드가 다시 계산한다.",
                 {"subject_id": {"type": "string"}, "position": {"type": "integer"}, "reason": {"type": "string"}},
                 ["subject_id", "position", "reason"], self.move_subject),
            Tool("allocate_hours", "교과별 비중만 정하면 코드가 총 훈련시간·프로젝트 최소 비율·주당 시간에 맞춰 시간과 주차를 나눈다. "
                 "시간 합계·비율 FAIL은 이 도구로 비중을 바꿔 해결한다. 잠기지 않은 모든 교과의 비중이 필요하다.",
                 {"weights": {"type": "object", "additionalProperties": {"type": "number"}, "description": "교과 id → 상대 비중"},
                  "theory_share": {"type": "object", "additionalProperties": {"type": "number"},
                                   "description": "선택: 일반 교과 id → 이론 비율 0~1 (기본 0.3)"},
                  "reason": {"type": "string"}}, ["weights", "reason"], self.allocate_hours),
            Tool("set_skill_targets", "숙련목표를 정한다(전체를 덮어씀). 수료 시 무엇을 어느 수준까지 할 수 있어야 하는지 확인 가능한 문장으로, "
                 "기르는 교과 id와 함께. 교과 구성이 정해진 뒤에 쓴다.",
                 {"targets": {"type": "array", "items": {"type": "object", "properties": {
                     "id": {"type": "string", "description": "K1, K2 …"}, "text": {"type": "string"},
                     "level": {"type": "string", "description": "안내를 받아 수행 | 독립 수행 | 응용"},
                     "subject_ids": {"type": "array", "items": {"type": "string"}},
                     "keywords": {"type": "array", "items": {"type": "string"},
                                  "description": "이 숙련목표의 핵심 기술 단어 2~5개 (예: RAG, 임베딩, 벡터DB). 루브릭 연결 검사 기준이 된다"}},
                     "required": ["text", "subject_ids", "keywords"]}},
                  "artifact_words": {"type": "array", "items": {"type": "string"},
                                     "description": "선택: 쓰지 않아도 된다 (결과물 형태 단어는 더는 검사하지 않는다)"}},
                 ["targets"], self.set_skill_targets),
            Tool("set_project_plan", "팀 프로젝트(capstone) 교과의 계획을 정한다(덮어씀). 마일스톤은 프로젝트 기준 주차('1', '2~3')로 "
                 "프로젝트 전 기간을 빈 주 없이 1~2주씩, 공통 산출물 3개 이상, 루브릭은 3항목 이상·합계 100·한 항목 10~50점이고 "
                 "항목마다 평가하는 숙련목표 id와 잘한 기준(그 숙련목표의 기술 단어 포함)을 적는다. 숙련목표를 정한 뒤 쓴다.",
                 {"subject_id": {"type": "string"},
                  "milestones": {"type": "array", "items": {"type": "object", "properties": {
                      "weeks": {"type": "string", "description": "프로젝트 기준 주차: '1' 또는 '2~3'"},
                      "goal": {"type": "string"}, "output": {"type": "string", "description": "그 기간의 산출물 (결과물 형태 포함)"}},
                      "required": ["weeks", "goal", "output"]}},
                  "deliverables": {"type": "array", "items": {"type": "string"},
                                   "description": "모든 팀이 내는 공통 산출물 3개 이상, 각각 15자 이상·과정 내용 단어 포함"},
                  "rubric": {"type": "array", "items": {"type": "object", "properties": {
                      "name": {"type": "string"}, "points": {"type": "integer"},
                      "skill_target_ids": {"type": "array", "items": {"type": "string"}},
                      "good": {"type": "string", "description": "잘한 기준(만점 조건) 15자 이상, 연결한 숙련목표의 기술 단어 포함"}},
                      "required": ["name", "points", "skill_target_ids", "good"]}}},
                 ["subject_id", "milestones", "deliverables", "rubric"], self.set_project_plan),
            Tool("write_quiz", "교과 이해도 확인용 객관식 퀴즈를 쓴다(그 교과 퀴즈를 덮어씀). 프로젝트가 아닌 교과마다 3문항 이상, 보기 4개, "
                 "answer는 정답 번호 1~4, 문항마다 확인하는 숙련목표 id. 학습목표·내용 범위에서만 낸다. 정답 위치는 코드가 섞는다.",
                 {"subject_id": {"type": "string"}, "questions": {"type": "array", "items": {"type": "object", "properties": {
                     "question": {"type": "string"}, "choices": {"type": "array", "items": {"type": "string"}},
                     "answer": {"type": "integer"}, "explanation": {"type": "string"},
                     "skill_target_ids": {"type": "array", "items": {"type": "string"}}},
                     "required": ["question", "choices", "answer", "skill_target_ids"]}}},
                 ["subject_id", "questions"], self.write_quiz),
            Tool("set_proficiency_methods", "숙련도 향상(보충) 방법을 정한다(전체를 덮어씀). 퀴즈·프로젝트 결과로 숙련목표에 못 미친 훈련생을 "
                 "언제·어떻게 끌어올릴지 구체적으로.",
                 {"methods": {"type": "array", "items": {"type": "object", "properties": {
                     "method": {"type": "string"}, "description": {"type": "string"}, "timing": {"type": "string"},
                     "subject_ids": {"type": "array", "items": {"type": "string"}}}, "required": ["method", "description"]}}},
                 ["methods"], self.set_proficiency_methods),
            Tool("add_compliance_note", "이 교과가 어떤 규정을 지키는 데 기여하는지 메모한다. 코드가 실제 점검 결과·검색한 조문과 대조한다.",
                 {"subject_id": {"type": "string"}, "claim": {"type": "string"}, "rule_id": {"type": "string"},
                  "article": {"type": "string", "description": "search_regulations로 본 조문 머리 그대로 (선택)"}},
                 ["subject_id", "claim"], self.add_compliance_note),
            Tool("check_hours", "코드 점검: 확정 규정, 총시간(S-01), 프로젝트 비율(S-02), 주차 범위(S-03), 빈 주(S-05), 주당 상한(S-06), 숫자 정합성. FAIL은 finish를 막는다.",
                 fn=lambda: self._check("check_hours")),
            Tool("check_sequence", "코드 점검: 각 교과의 선수 개념이 앞 교과에서 다뤄졌는지. FAIL은 finish를 막는다.",
                 fn=lambda: self._check("check_sequence")),
            Tool("check_coverage", "코드 점검: 필수 교과, 계획, 숙련목표↔교과↔퀴즈 연결, 교과별 퀴즈 3문항, 보충 방법, 반드시 고칠 교과, 일반 교과 제출물, 팀 프로젝트 마일스톤·공통 산출물·루브릭. FAIL은 finish를 막는다.",
                 fn=lambda: self._check("check_coverage")),
            Tool("check_week_load", "코드 점검(경고): 주차별 수업 시간과 새 개념 수, 몰린 주.", fn=lambda: self._check("check_week_load")),
            Tool("check_balance", "코드 점검(경고): 교과별 이론/실습 비율, 시간 대비 학습목표 수.", fn=lambda: self._check("check_balance")),
            Tool("finish", "작업을 끝낸다. check_hours·check_sequence·check_coverage에 FAIL이 없어야 끝난다. "
                 "끝까지 못 고친 문제는 unresolved에 이유를 적는다.",
                 {"summary": {"type": "string", "description": "과정 개요 2~3문장, 숫자 없이"},
                  "unresolved": {"type": "string"}}, ["summary"], self.finish),
        ]
        # NCS 기준표가 없으면(분야에 없음·UCA_NCS=0) 도구도 보여 주지 않는다 — 없는 도구를 부르며 헤매지 않게
        return tools if self.ncs else [t for t in tools if t.name not in NCS_TOOLS]

    # ── 자료 ──
    def get_brief(self) -> dict:
        c = self.c
        return {
            "mode": "수정" if self.revise else "생성",
            "course": {"course_name": c.course_name, "target_job": c.target_job, "total_hours": c.total_hours,
                       "months": c.months, "days_per_week": c.days_per_week, "daily_hours": c.daily_hours,
                       "start_date": c.start_date, "class_size": c.class_size, "track": c.track},
            "learners": {"target": c.target, "non_major_ratio": c.non_major_ratio,
                         "selection": c.selection or "(없음)", "entry_knowledge": c.entry_knowledge,
                         "support_plan": c.support_plan or "(없음)"},
            **self._coverage_brief(),
            "purpose": c.purpose, "required_subjects": c.required_subjects,
            "design_intent": c.design_intent or "(없음)",
            "notice_summary": self.notice_summary,
            "criteria": [{"item": x.get("item") or x.get("name"), "points": x.get("points")} for x in self.criteria][:20],
            "announcement_uploaded": bool(self.passages),
            "revision": {"feedback": len(self.feedback), "must_fix": self.must_fix, "locks": self.locks} if self.revise else None,
        }

    def _coverage_brief(self) -> dict:
        """커버 범위 (docs/설계_커버리지_판정.md §3): 가장 약한 커버 대상이 수료할 수 있게 설계한다."""
        if not self.roster:
            return {}

        def card(p: PersonaSpec) -> dict:
            return {"name": p.name, "level": p.level, "profile": p.profile, "knows": p.knows,
                    "doesnt_know": p.doesnt_know, "review_hours_per_day": p.review_hours}

        cover = sorted((with_entry_knowledge(p, self.c.entry_knowledge) for p in self.roster if p.scope == "cover"),
                       key=lambda p: p.level)
        support = [with_entry_knowledge(p, self.c.entry_knowledge) for p in self.roster if p.scope == "support"]
        return {"coverage": {
            "rule": "커버 대상은 전원 수료할 수 있어야 합격이다. design_for(가장 약한 커버 대상)가 수료할 수 있게 진도·선수 지식·보충을 설계한다.",
            "design_for": card(cover[0]) if cover else None,
            "covered": [p.name for p in cover],
            "support": [card(p) for p in support],
            "support_note": "불가피하게 포함한 학생이다. 판정 조건은 아니지만 보충 경로(보충 실습·보충 방법)로 도울 것. 이 학생에 맞춰 전체 진도를 늦추지는 않는다." if support else "",
            "excluded_by_selection": [p.name for p in self.roster if p.scope == "exclude"],
        }}

    def get_rules(self) -> dict:
        c = self.c
        floor = project_ratio_floor(c, self.rules)
        return {
            "targets": {"total_hours": c.total_hours, "hours_per_week": weekly_hours(c), "total_weeks": total_weeks(c),
                        "project_ratio_floor": round(floor, 3),
                        "project_hours_min": math.ceil(floor * c.total_hours / c.daily_hours) * c.daily_hours,
                        "required_subjects": c.required_subjects},
            "rules": _rules_brief(self.rules),
            "note": "계산 규정은 check_hours가 확인한다. 원격 시간은 쓰지 않는다(전부 집체). 판단형 규정은 검증 에이전트가 본다.",
        }

    def search_regulations(self, query: str) -> dict:
        hits = keyword_search(self.articles, query, "text", 4)
        for h in hits:
            if h["article"] not in self.searched:
                self.searched.append(h["article"])
        return {"count": len(hits), "articles": [{"article": h["article"], "source": h.get("source", ""),
                                                  "text": h["text"][:700]} for h in hits]}

    def search_announcement(self, query: str) -> dict:
        if not self.passages:
            return {"uploaded": False, "message": "업로드한 공고가 없음. get_brief의 notice_summary를 보세요"}
        hits = keyword_search(self.passages, query, "text", 5)
        return {"uploaded": True, "count": len(hits), "passages": [h["text"][:400] for h in hits]}

    def get_reference(self) -> dict:
        d = self.domain
        # 참고 과정 흐름(reference_courses, 2026-12-09)과 트랙 핵심 기술(core_skills, 2026-12-21)은 주지 않는다:
        # 둘 다 교과 뼈대로 그대로 옮겨져 결과가 매번 같은 흐름(Python→데이터→ML→DL→LLM→서비스)으로 모였다.
        return {"field": d.get("name", ""), "description": d.get("description", ""), "tracks": list(d.get("tracks") or {})}

    # 순서 (2027-01-02): 채용 시장 자료 → decide_trends → NCS → set_plan. 뒤섞이지 않게 한 경로로 (생성 모드에서만)
    def _ncs_locked(self) -> dict | None:
        if not self.revise and (left := self._undecided()):
            return {"available": False, "message": f"NCS는 채용 시장 항목을 decide_trends로 모두 정한 뒤에 봐요. 남은 항목: {left}"}
        return None

    def _ncs_unseen(self) -> str | None:
        if not self.revise and self.ncs and not self.ncs_seen:
            return "계획과 교과를 쓰기 전에 NCS 기준을 보세요: get_ncs_units로 목록을 보고 get_ncs_unit으로 수행준거를 보세요"
        return None

    def get_market_trend(self) -> dict:
        return self.market or {"available": False, "message": "채용 시장 데이터가 없어요. 직무 지식으로 판단하세요"}

    # ── NCS 기준표 (2026-12-31): 평가가 아니라 계획 전에 보는 레퍼런스. 목록 → 고른 것만 자세히 (토큰을 아끼려고) ──
    def get_ncs_units(self, subdivision: str = "") -> dict:
        if not self.ncs:
            return {"available": False, "message": "이 과정 분야는 NCS 기준표가 없어요. 직무 지식으로 판단하세요"}
        if locked := self._ncs_locked():
            return locked
        units = [u for u in self.ncs if not subdivision or u["classification"].get("세분류") == subdivision]
        if not units:
            subs = sorted({u["classification"].get("세분류", "") for u in self.ncs})
            return {"available": True, "units": [], "message": f"'{subdivision}' 세분류가 없어요. 있는 세분류: {subs}"}
        return {"available": True,
                "note": "NCS 능력단위 = 직무 안의 일 하나. 설계 의도·대상 직무에 맞는 것만 골라 get_ncs_unit으로 수행준거를 보세요.",
                "units": [{"code": u["code"], "subdivision": u["classification"].get("세분류", ""), "name": u["name"],
                           "goal": u["goal"]} for u in units]}

    def get_ncs_unit(self, codes: list[str]) -> dict:
        if not self.ncs:
            return {"available": False, "message": "이 과정 분야는 NCS 기준표가 없어요"}
        if locked := self._ncs_locked():
            return locked
        by_code = {u["code"]: u for u in self.ncs}
        found = [by_code[c] for c in codes if c in by_code]
        self.ncs_seen += [u["code"] for u in found if u["code"] not in self.ncs_seen]
        missing = [c for c in codes if c not in by_code]
        out: dict = {"available": True, "units": [
            {"code": u["code"], "name": u["name"], "goal": u["goal"], "key_terms": u["key_terms"],
             "elements": [{"code": e["code"], "name": e["name"], "performance_criteria": e["criteria"]} for e in u["elements"]]}
            for u in found]}
        if missing:
            out["missing"] = missing
            out["message"] = "없는 code가 있어요. get_ncs_units의 code를 그대로 쓰세요"
        return out

    def get_persona_feedback(self) -> dict:
        if not self.revise:
            return {"available": False, "message": "생성 모드라 피드백이 없음"}
        return {"available": True, "items": self.feedback, "must_fix": self.must_fix}

    # ── 작업 공간 ──
    def get_draft(self, scope: str = "summary") -> dict:
        if scope and scope != "summary":
            s = self.subject(scope)
            return s.model_dump(exclude={"predicted", "observed"}) if s else {"ok": False, "error": f"교과 {scope} 없음"}
        return {
            "plan": self.cur.plan.model_dump() if self.cur.plan else None,
            "subjects": [{"id": s.id, "name": s.name, "track": s.track, "weeks": f"{s.week_start}~{s.week_end}",
                          "hours": {"theory": s.hours.theory, "practice": s.hours.practice, "project": s.hours.project},
                          "prerequisites": s.prerequisites, "concepts_taught": s.concepts_taught, "quiz": len(s.quiz),
                          "deliverable": s.deliverable, "project_plan": bool(s.project_plan),
                          "locked": self._locked(s)} for s in self.subs],
            "skill_targets": [t.model_dump() for t in self.cur.skill_targets],
            "proficiency_methods": [m.method for m in self.cur.proficiency_methods],
            "total_hours": sum(s.hours.total for s in self.subs),
        }

    def get_locks(self) -> dict:
        return {"locks": self.locks, "subjects": [s.id for s in self.subs if self._locked(s)]}

    def _undecided(self) -> list[str]:
        decided = {d["item"] for d in (self.cur.plan.trend_decisions if self.cur.plan else [])}
        return [x for x in self._trend_items() if x not in decided]

    def set_plan(self, intent_summary: str, learning_goals: list[str]) -> dict:
        if not learning_goals:
            return {"ok": False, "error": "과정 학습 목표가 비어 있음"}
        # 순서 (2026-12-13): 채용 시장 항목마다 반영 여부를 먼저 정한 뒤에 과정 뼈대(계획)를 세운다
        if not self.revise and (left := self._undecided()):
            return {"ok": False, "error": f"계획을 세우기 전에 채용 시장 항목의 반영 여부부터 decide_trends로 정하세요. 남은 항목: {left}"}
        if err := self._ncs_unseen():
            return {"ok": False, "error": err}
        kept = self.cur.plan.trend_decisions if self.cur.plan else []
        self.cur.plan = CoursePlan(intent_summary=intent_summary, learning_goals=[str(g) for g in learning_goals],
                                   trend_decisions=kept)
        return {"ok": True, "learning_goals": len(learning_goals)}

    # ── 채용 시장 동향 → 결정 (2026-12-11): 항목마다 반영/일부 반영/반영 안 함을 정하고, 반영은 교과에 실제로 있는지 코드가 본다 ──
    def _trend_items(self) -> list[str]:
        return list((self.market or {}).get("decision_items") or []) if (self.market or {}).get("available") else []

    def decide_trends(self, decisions: list[dict]) -> dict:
        items = self._trend_items()
        if not items:
            return {"ok": False, "error": "결정할 채용 시장 항목이 없어요 (자료가 없거나 비어 있음)"}
        errors, rows = [], []
        for d in decisions or []:
            item, dec = str(d.get("item", "")).strip(), str(d.get("decision", "")).strip()
            if dec not in TREND_DECISIONS:
                errors.append(f"{item}: decision은 {TREND_DECISIONS} 중 하나")
                continue
            if len(str(d.get("reason", "")).strip()) < 10:
                errors.append(f"{item}: reason을 10자 이상 적으세요")
                continue
            rows.append({"item": item, "decision": dec, "reason": str(d["reason"]).strip(),
                         "subject_ids": [str(x) for x in d.get("subject_ids") or []],
                         "written_as": str(d.get("written_as") or "").strip()})
        if errors:
            return {"ok": False, "error": "; ".join(errors)}
        plan = self.cur.plan or CoursePlan()
        merged = {r["item"]: r for r in plan.trend_decisions}
        merged.update({r["item"]: r for r in rows})
        self.cur.plan = plan.model_copy(update={"trend_decisions": list(merged.values())})
        left = [x for x in items if x not in merged]
        return {"ok": True, "decided": len(merged), "remaining": left,
                "next": "remaining이 비면 교과를 쓰세요. '반영'·'일부 반영'은 교과를 쓴 뒤 subject_ids와 written_as가 맞는지 finish 전에 확인됩니다"}

    def _trend_issues(self) -> list[dict]:
        items = self._trend_items()
        if not items:
            return []
        decided = {d["item"]: d for d in (self.cur.plan.trend_decisions if self.cur.plan else [])}
        out = []
        for it in items:
            d = decided.get(it)
            if not d:
                out.append(ac._issue("FAIL", "trend_decision", it, f"채용 시장 항목 '{it}'에 반영 여부를 정하지 않음 (decide_trends)"))
                continue
            if d["decision"] == "반영 안 함":
                continue
            subs = [self.subject(x) for x in d["subject_ids"]]
            if not d["subject_ids"] or not all(subs):
                out.append(ac._issue("FAIL", "trend_reflect", it, f"'{it}'을 {d['decision']}한다고 했는데 교과 id가 없거나 틀림: {d['subject_ids']}"))
                continue
            word = d["written_as"] or it
            text = " ".join(_subject_text(x) for x in subs)
            if ac.norm(word) not in ac.norm(text):
                out.append(ac._issue("FAIL", "trend_reflect", it,
                                     f"'{it}'을 {d['subject_ids']}에 {d['decision']}한다고 했는데 그 교과에 '{word}'가 없음 "
                                     "(교과 내용에 넣거나 written_as를 교과에 쓴 말로 고치세요)"))
        return out

    def add_subject(self, name: str, track: str, objectives: list[str], topics: list[str], assessment: str,
                    prerequisites: list[str] = (), concepts_taught: list[str] = (), instructor_type: str = "기타",
                    rationale: str = "", position: int | None = None, deliverable: str = "") -> dict:
        if track not in TRACKS:
            return {"ok": False, "error": f"track은 {TRACKS} 중 하나"}
        if not self.revise and (left := self._undecided()):
            return {"ok": False, "error": f"교과를 쓰기 전에 채용 시장 항목의 반영 여부부터 decide_trends로 정하세요. 남은 항목: {left}"}
        if err := self._ncs_unseen():
            return {"ok": False, "error": err}
        s = Subject(id=self._new_id(), name=name, track=track, objectives=list(objectives), topics=list(topics),
                    assessment=assessment, prerequisites=list(prerequisites), concepts_taught=list(concepts_taught),
                    instructor_type=instructor_type if instructor_type in INSTRUCTORS else "기타", rationale=rationale,
                    deliverable=deliverable)
        if position is None or position >= len(self.subs):
            self.subs.append(s)
        else:
            self.subs.insert(max(position, 0), s)
        self.touched.add(s.id)
        self._reweek()
        if self.revise:
            self._log(s.id, "추가", rationale or "교과 추가", "수정")
        notes = []
        if not 2 <= len(objectives) <= 4:
            notes.append("학습목표는 2~4개를 권장")
        return {"ok": True, "id": s.id, "notes": notes, "next": "교과를 다 넣은 뒤 allocate_hours로 시간을 나누세요"}

    def update_subject(self, subject_id: str, fields: dict, reason: str, source: str = "설계") -> dict:
        s = self.subject(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음. get_draft로 id를 확인하세요"}
        if self._locked(s):
            return {"ok": False, "error": f"{s.name}은 운영자가 잠근 교과라 바꿀 수 없음"}
        bad = [k for k in fields if k not in EDITABLE]
        if bad:
            return {"ok": False, "error": f"바꿀 수 없는 항목: {bad}. 시간은 allocate_hours로"}
        if "track" in fields and fields["track"] not in TRACKS:
            return {"ok": False, "error": f"track은 {TRACKS} 중 하나"}
        outside = self.rejected and subject_id not in self.must_fix
        if outside and len((reason or "").strip()) < OUTSIDE_REASON_MIN:
            return {"ok": False, "error": f"{subject_id}는 반드시 고칠 교과({sorted(self.must_fix) or '없음'})가 아니에요. 고쳐야 한다면 reason에 "
                                          f"어느 지적 때문인지, 또는 어느 수정에 맞추려는 것인지 {OUTSIDE_REASON_MIN}자 이상 적으세요. "
                                          "필요 없으면 고치지 마세요."}
        data = s.model_dump()
        data.update(fields)
        new = Subject.model_validate(data)
        self.subs[self.subs.index(s)] = new
        self.touched.add(subject_id)
        if s.quiz and set(fields) & CONTENT_FIELDS:
            self.stale_quiz.add(subject_id)
        self._log(subject_id, "수정(지정 밖)" if outside else "수정", reason, source)
        if outside:   # 운영자가 직접 보고 판단하게 따로 모은다
            self.outside_edits.append({"subject_id": subject_id, "name": new.name, "fields": sorted(fields), "reason": reason})
        return {"ok": True, "id": subject_id, "quiz_needs_rewrite": subject_id in self.stale_quiz}

    def remove_subject(self, subject_id: str, reason: str) -> dict:
        s = self.subject(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음"}
        if self._locked(s):
            return {"ok": False, "error": f"{s.name}은 잠긴 교과라 뺄 수 없음"}
        rest = [x for x in self.subs if x is not s]
        lost = [r for r in self.c.required_subjects if ac.matches_required(r, [s]) and not ac.matches_required(r, rest)]
        if lost:
            return {"ok": False, "error": f"필수 교과 {lost}를 덮는 유일한 교과라 뺄 수 없음"}
        self.subs.remove(s)
        for t in self.cur.skill_targets:
            t.subject_ids = [x for x in t.subject_ids if x != subject_id]
        self.stale_quiz.discard(subject_id)
        self._reweek()
        self._log(subject_id, "삭제", reason)
        return {"ok": True, "next": "allocate_hours로 시간을 다시 나누세요"}

    def move_subject(self, subject_id: str, position: int, reason: str) -> dict:
        s = self.subject(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음"}
        if self._locked(s):
            return {"ok": False, "error": f"{s.name}은 잠긴 교과라 옮길 수 없음"}
        self.subs.remove(s)
        self.subs.insert(max(0, min(position, len(self.subs))), s)
        self._reweek()
        self.touched.add(subject_id)
        self._log(subject_id, "이동", reason)
        return {"ok": True, "order": [x.id for x in self.subs]}

    def allocate_hours(self, weights: dict, reason: str, theory_share: dict | None = None) -> dict:
        """AI가 정한 비중으로 코드가 시간을 나눈다. 프로젝트 교과(capstone)끼리 프로젝트 목표 시간을, 나머지끼리 남은 시간을 나눈다."""
        c, step = self.c, self.c.daily_hours or 1
        weights = {k: float(v) for k, v in weights.items()}
        share = {k: float(v) for k, v in (theory_share or {}).items()}
        free = [s for s in self.subs if not self._locked(s)]
        unknown = [k for k in weights if not self.subject(k)]
        missing = [s.id for s in free if s.id not in weights]
        if unknown or missing:
            return {"ok": False, "error": f"없는 id: {unknown} / 비중이 빠진 교과: {missing}"}
        locked = [s for s in self.subs if self._locked(s)]
        proj = [s for s in free if s.track == "capstone"]
        rest = [s for s in free if s.track != "capstone"]
        floor = project_ratio_floor(c, self.rules)
        need_proj = math.ceil(floor * c.total_hours / step) * step - sum(s.hours.project for s in locked)
        if need_proj > 0 and not proj:
            return {"ok": False, "error": f"프로젝트 최소 {floor:.0%}가 필요한데 프로젝트 교과(track=capstone)가 없음. add_subject로 넣으세요"}
        budget = c.total_hours - sum(s.hours.total for s in locked)
        proj_total = max(need_proj, 0) if proj else 0
        groups = [(proj, proj_total), (rest, budget - proj_total)] if rest else [(proj, budget)]
        for subs, total in groups:
            if not subs:
                continue
            wsum = sum(max(weights[s.id], 0) for s in subs) or len(subs)
            hours = {s.id: max(step, round(total * max(weights[s.id], 0) / wsum / step) * step) for s in subs}
            biggest = max(subs, key=lambda s: hours[s.id])
            hours[biggest.id] += total - sum(hours.values())
            for s in subs:
                h = hours[s.id]
                if s.track == "capstone":
                    s.hours = HourSplit(project=h, onsite=h)
                else:
                    old = s.hours.theory + s.hours.practice
                    ratio = share.get(s.id, s.hours.theory / old if old else 0.3)
                    theory = min(h, round(h * min(max(ratio, 0), 1) / (step / 2)) * (step / 2))
                    s.hours = HourSplit(theory=theory, practice=h - theory, onsite=h)
        self._reweek()
        self.touched |= {s.id for s in free}
        self._log("전체", "시간 배분", reason)
        total = sum(s.hours.total for s in self.subs)
        return {"ok": True, "subjects": {s.id: {"hours": s.hours.total, "weeks": f"{s.week_start}~{s.week_end}"} for s in self.subs},
                "total": total, "project_ratio": round(sum(s.hours.project for s in self.subs) / total, 3) if total else 0}

    def set_skill_targets(self, targets: list[dict], artifact_words: list[str] = ()) -> dict:
        items = [SkillTarget(id=t.get("id") or f"K{i + 1}", text=t["text"], level=t.get("level", ""),
                             subject_ids=list(t.get("subject_ids", [])),
                             keywords=[str(k).strip() for k in t.get("keywords", []) if str(k).strip()])
                 for i, t in enumerate(targets)]
        if not items:
            return {"ok": False, "error": "숙련목표가 비어 있음"}
        bad_kw = [t.id for t in items if not 2 <= len(t.keywords) <= 5]
        if bad_kw:
            return {"ok": False, "error": f"숙련목표마다 핵심 기술 단어(keywords) 2~5개가 필요: {bad_kw}"}
        unknown = sorted({x for t in items for x in t.subject_ids if not self.subject(x)})
        if unknown:
            return {"ok": False, "error": f"없는 교과 id: {unknown}"}
        self.cur.skill_targets = items
        if artifact_words:
            self.cur.artifact_words = [str(w).strip() for w in artifact_words if str(w).strip()]
        for s in self.subs:
            s.skill_target_ids = [t.id for t in items if s.id in t.subject_ids]
        return {"ok": True, "skill_targets": [t.id for t in items]}

    def set_project_plan(self, subject_id: str, milestones: list[dict], deliverables: list[str], rubric: list[dict]) -> dict:
        s = self.subject(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음"}
        if s.track != "capstone":
            return {"ok": False, "error": f"{s.name}은 팀 프로젝트(capstone) 교과가 아님. 일반 교과는 deliverable을 쓴다"}
        if self._locked(s) and s.project_plan:
            return {"ok": False, "error": f"{s.name}은 잠긴 교과라 계획을 바꿀 수 없음"}
        try:
            plan = ProjectPlan(milestones=[Milestone(**m) for m in milestones or []],
                               deliverables=[str(d).strip() for d in deliverables or [] if str(d).strip()],
                               rubric=[RubricItem(**r) for r in rubric or []])
        except Exception as e:  # noqa: BLE001 — 형식 오류를 그대로 돌려준다
            return {"ok": False, "error": f"형식 오류: {e}"}
        s.project_plan = plan
        self.touched.add(subject_id)
        problems = [i["message"] for i in check_details(self.cur, ac._issue) if i["where"] == subject_id and i["level"] == "FAIL"]
        return {"ok": True, "id": subject_id, "remaining_problems": problems[:10],
                "next": "remaining_problems가 있으면 고쳐서 다시 set_project_plan" if problems else "통과"}

    def write_quiz(self, subject_id: str, questions: list[dict]) -> dict:
        s = self.subject(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음"}
        if self._locked(s) and s.quiz:
            return {"ok": False, "error": f"{s.name}은 잠긴 교과라 퀴즈를 바꿀 수 없음"}
        ids = {t.id for t in self.cur.skill_targets}
        errors, items = [], []
        for n, q in enumerate(questions or [], 1):
            choices = [str(x).strip() for x in q.get("choices", [])]
            if len(choices) != QUIZ_CHOICES or not all(choices) or len(set(choices)) != QUIZ_CHOICES:
                errors.append(f"{n}번: 서로 다른 보기 {QUIZ_CHOICES}개가 필요 (지금 {len(choices)}개)")
            if not isinstance(q.get("answer"), int) or not 1 <= q["answer"] <= QUIZ_CHOICES:
                errors.append(f"{n}번: answer는 정답 보기 번호 1~{QUIZ_CHOICES}")
            if not str(q.get("question", "")).strip():
                errors.append(f"{n}번: 문제가 비어 있음")
            bad = [x for x in q.get("skill_target_ids", []) if x not in ids]
            if bad:
                errors.append(f"{n}번: 없는 숙련목표 id {bad} (있는 id: {sorted(ids)})")
            if not errors:
                items.append(QuizQuestion(question=q["question"], choices=choices, answer=q["answer"],
                                          explanation=q.get("explanation", ""), skill_target_ids=list(q.get("skill_target_ids", []))))
        if not questions:
            errors.append("문항이 비어 있음")
        if errors:
            return {"ok": False, "error": "퀴즈 형식 오류: " + "; ".join(errors)}
        offset = sum(map(ord, subject_id))       # 정답 위치를 ①~④에 고르게 (같은 입력이면 같은 결과)
        for n, q in enumerate(items):
            pos = (offset + n) % QUIZ_CHOICES
            right = q.choices[q.answer - 1]
            others = [x for i, x in enumerate(q.choices) if i != q.answer - 1]
            q.choices, q.answer = others[:pos] + [right] + others[pos:], pos + 1
        s.quiz = items
        self.stale_quiz.discard(subject_id)
        self.touched.add(subject_id)
        return {"ok": True, "id": subject_id, "questions": len(items)}

    def set_proficiency_methods(self, methods: list[dict]) -> dict:
        items = [ProficiencyMethod(method=m["method"], description=m["description"], timing=m.get("timing", ""),
                                   subject_ids=list(m.get("subject_ids", []))) for m in methods]
        if not items:
            return {"ok": False, "error": "보충 방법이 비어 있음"}
        self.cur.proficiency_methods = items
        return {"ok": True, "methods": len(items)}

    def add_compliance_note(self, subject_id: str, claim: str, rule_id: str = "", article: str = "") -> dict:
        s = self.subject(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음"}
        if article and article not in self.searched:
            return {"ok": False, "error": "search_regulations로 본 조문만 인용할 수 있음", "searched": self.searched}
        if rule_id and rule_id not in {r.id for r in self.rules}:
            return {"ok": False, "error": f"없는 규정 id: {rule_id}"}
        s.compliance_notes.append(ComplianceNote(rule_id=rule_id or None, article=article, claim=claim))
        return {"ok": True, "notes": len(s.compliance_notes)}

    # ── 점검·종료 ──
    def _check(self, name: str) -> dict:
        r = self.report()["results"][name]
        return {k: v for k, v in r.items() if k != "check"}

    def finish(self, summary: str, unresolved: str = "") -> dict:
        rep = self.report()
        if not rep["pass"]:
            self.failed_finish += 1
            if not (unresolved and self.failed_finish >= MAX_FINISH_OVERRIDE):
                fails = [i for r in rep["results"].values() for i in r["issues"] if i["level"] == "FAIL"]
                return {"ok": False, "error": "FAIL이 남아 있어 끝낼 수 없음. 고친 뒤 다시 finish 하세요."
                        + (" 정말 고칠 수 없으면 unresolved에 이유를 적으세요." if self.failed_finish >= MAX_FINISH_OVERRIDE - 1 else ""),
                        "fails": fails[:15]}
        self.cur.summary, self.summary, self.unresolved = summary, summary, unresolved
        self.finished = True
        return {"ok": True, "message": "완료 관문 통과. 검증 단계로 넘어갑니다."}

    # ── 반려 (파이프라인이 부른다) ──
    def reject(self, items: list[dict], must_fix: dict[str, str]) -> None:
        self.revise = True
        self.rejected = True
        self.feedback = items
        self.must_fix = must_fix
        self.touched = set()
        self.finished = False
        self.failed_finish = 0
