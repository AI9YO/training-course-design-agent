"""학생 에이전트의 도구 10개와 충실도 검사.

이식: Content_Agent validator_agent (tools.py · judge.fidelity). 편성표를 고치는 도구는 없다.
학생은 블라인드 보기만 받는다: 설계 의도·계획·배치 이유·규정 메모·퀴즈 정답이 없다 (p3).
"""

from __future__ import annotations

import math
from collections import Counter

from app.agents.agentic.runtime import Tool, Toolbox
from app.core.agent_checks import norm
from app.core.models import CRITERIA, Conditions, Curriculum, PersonaSpec
from app.core.preflight import weekly_hours

SCORE_KEYS = list(CRITERIA)
LEVELS = ("상", "중", "하")
PREREQ_GAP_HOURS = 4.0     # 앞에서 안 배웠고 나도 모르는 선수 지식 하나를 메우는 데 드는 복습 시간
PROJECT_SHARE = 0.6        # 프로젝트 시간이 이 비율 이상이면 프로젝트형 교과
CONCEPT_HOURS = 3.0        # 처음 배우는 개념 하나를 익히는 데 드는 복습 시간
CONCEPT_HOURS_NO_BASICS = 4.0   # 아는 것 없이 시작하는 학생(아는 것 비어 있고 모르는 것이 있음)은 더 걸린다
LOAD_LIMIT = 1.5           # 필요 복습 ÷ 가능 복습이 이 배수까지는 실습 시간에 질문하며 따라간다('중'), 넘으면 '하'


def _match(term: str, pool: set[str]) -> bool:
    t = norm(term)
    return bool(t) and any(t in p or p in t for p in pool if p)


def concept_hours(p: PersonaSpec) -> float:
    """개념 하나 복습 시간. 카드에 적혀 있으면 그 값, 없으면 기초 유무로 정한 기준값."""
    if p.concept_hours is not None:
        return p.concept_hours
    return CONCEPT_HOURS_NO_BASICS if not p.knows and p.doesnt_know else CONCEPT_HOURS


def student_view(cur: Curriculum) -> list[dict]:
    """학생용 교과 목록 (블라인드)."""
    out = []
    for c in cur.courses:
        for s in c.subjects:
            out.append({"id": s.id, "title": s.name, "category": s.track, "week_start": s.week_start or 0,
                        "week_end": s.week_end or 0, "hours": s.hours.total, "theory_hours": s.hours.theory,
                        "practice_hours": s.hours.practice, "project_hours": s.hours.project,
                        "goals": s.objectives, "topics": s.topics, "prerequisites": s.prerequisites,
                        # 가져온 편성표는 concepts_taught가 비어 있다 → topics를 개념으로 보여 준다 (concept_pool과 같은 기준)
                        "assessment": s.assessment, "concepts": s.concepts_taught or s.topics,
                        "deliverable": s.deliverable,
                        "project_plan": s.project_plan.model_dump() if s.project_plan else None,
                        "quiz": [{"question": q.question, "choices": q.choices} for q in s.quiz]})
    return out


def with_entry_knowledge(p: PersonaSpec, entry: list[str]) -> PersonaSpec:
    """입과 조건(사전과정 이수 등)으로 모든 참여자가 갖추는 지식을 페르소나에 더한다.

    선발·사전과정을 거쳐 들어온 학생만 실제 수강생이므로, 그 지식은 '아는 것'으로 옮기고 '모르는 것'에서 뺀다.
    프로필·선수 지식 확인·충실도 검사가 모두 같은 페르소나를 보게 여기서 한 번만 바꾼다.
    """
    entry = [e.strip() for e in entry if e and e.strip()]
    if not entry or "*" in p.knows:
        return p
    known = {norm(e) for e in entry}
    knows = list(dict.fromkeys([*p.knows, *entry]))
    doesnt = [d for d in p.doesnt_know if not _match(d, known)]
    return p.model_copy(update={"knows": knows, "doesnt_know": doesnt})


class LearnerToolbox(Toolbox):
    def __init__(self, cur: Curriculum, c: Conditions, persona: PersonaSpec):
        super().__init__()
        self.agent = f"학생 에이전트 · {persona.name}"
        self.c, self.p = c, with_entry_knowledge(persona, c.entry_knowledge)
        self.view = student_view(cur)
        self.subjects = {s["id"]: s for s in self.view}
        self.order = [s["id"] for s in self.view]
        self.journal: dict[str, dict] = {}
        self.gaps: list[dict] = []
        self.result: dict = {}

    def tools(self) -> list[Tool]:
        sid = {"subject_id": {"type": "string"}}
        return [
            Tool("get_my_profile", "내 페르소나 카드(배경, 아는 것, 모르는 것, 하루 복습 가능 시간)를 본다. 처음에 쓴다.", fn=self.get_my_profile),
            Tool("view_course", "과정 개요와 교과 목록(주차·시간)을 본다.", fn=self.view_course),
            Tool("view_subject", "교과 하나의 상세(목표, 내용, 선수 지식, 평가, 시간)를 본다. 1주차 교과부터 순서대로 본다.",
                 sid, ["subject_id"], self.view_subject),
            Tool("view_quiz", "교과의 객관식 퀴즈(문제와 보기, 정답 없음)를 본다. 퀴즈가 있는 교과는 일지를 쓰기 전에 본다.",
                 sid, ["subject_id"], self.view_quiz),
            Tool("check_prerequisites", "이 교과의 선수 지식 중 앞 교과에서 배우지 않았고 내가 모르는 것을 확인한다. 어려워 보일 때 쓴다.",
                 sid, ["subject_id"], self.check_prerequisites),
            Tool("estimate_workload", "그 주의 수업 시간, 듣는 교과, 새로 나오는 주제 수와 내 복습 가능 시간을 본다. 학습량이 걱정될 때 쓴다.",
                 {"week": {"type": "integer"}}, ["week"], self.estimate_workload),
            Tool("compare_subjects", "두 교과의 내용이 얼마나 겹치는지 본다. '또 배우네?' 싶을 때 쓴다.",
                 {"subject_a": {"type": "string"}, "subject_b": {"type": "string"}}, ["subject_a", "subject_b"], self.compare_subjects),
            Tool("write_journal", "교과를 들은 뒤 수강 일지를 쓴다. 모든 교과에 하나씩 써야 끝낼 수 있다.",
                 {**sid, "understanding": {"type": "string", "enum": list(LEVELS), "description": "내 수준에서의 이해도"},
                  "new_concepts": {"type": "array", "items": {"type": "string"},
                                   "description": "이 교과의 concepts 중 내가 처음 배우는 것 (concepts에 적힌 이름 그대로, 없으면 빈 목록). "
                                                  "학습량(적정/많음/적음)은 코드가 이것으로 계산한다"},
                  "blocked_reason": {"type": "string", "description": "막힌 이유 (없으면 비움)"},
                  "quiz_fit": {"type": "string", "enum": ["쉬움", "적절", "어려움"], "description": "퀴즈가 있는 교과만: 내 수준에서 난이도"},
                  "quiz_note": {"type": "string", "description": "퀴즈 난이도를 그렇게 본 이유"}},
                 ["subject_id", "understanding", "new_concepts"], self.write_journal),
            Tool("report_gap", "이 학생에게 문제가 되는 부분을 보고한다. 위치(교과 id)가 없으면 거부된다.",
                 {**sid, "issue": {"type": "string"}, "reason": {"type": "string", "description": "왜 이 학생에게 문제인지"},
                  "severity": {"type": "string", "enum": ["높음", "중간", "낮음"],
                               "description": "높음=이탈·수료 불가 위험, 중간=학습 효과가 크게 떨어짐, 낮음=고치면 더 좋음"},
                  "suggestion": {"type": "string", "description": "교과·주차·시간 단위로 구체적으로"}},
                 ["subject_id", "issue", "reason", "severity", "suggestion"], self.report_gap),
            Tool("finish", "평가를 끝내고 항목별 점수(1~5)와 수료 가능성을 낸다. 모든 교과에 일지가 있어야 끝난다.",
                 {"scores": {"type": "object", "description": "difficulty(난이도 적합성), workload(학습 분량), flow(학습 흐름), "
                             "career(취업·포트폴리오 연계), motivation(흥미·동기) 각 1~5",
                             "properties": {k: {"type": "integer"} for k in SCORE_KEYS}, "required": SCORE_KEYS},
                  "completion": {"type": "string", "enum": ["가능", "위험", "불가"]},
                  "summary": {"type": "string", "description": "이 학생 입장의 총평 2문장"}},
                 ["scores", "completion", "summary"], self.finish),
        ]

    # ── 코드가 계산하는 사실 ──
    def taught_before(self, sid: str) -> set[str]:
        pool: set[str] = set()
        for x in self.order:
            if x == sid:
                break
            s = self.subjects[x]
            pool |= {norm(t) for t in [*s["concepts"], *s["topics"], s["title"]]}
        return pool

    def prereq_facts(self, sid: str) -> dict:
        s = self.subjects[sid]
        not_taught = [p for p in s["prerequisites"] if not _match(p, self.taught_before(sid))]
        knows_all = "*" in self.p.knows
        known = {norm(k) for k in self.p.knows if k != "*"}
        dont_know = [] if knows_all else [p for p in not_taught if not _match(p, known)]
        return {"prerequisites": s["prerequisites"], "not_taught_before": not_taught, "i_dont_know": dont_know}

    # ── 보기 ──
    def get_my_profile(self) -> dict:
        p = self.p
        out = {"name": p.name, "profile": p.profile, "knows": p.knows or ["(설명 참고)"],
               "doesnt_know": p.doesnt_know, "review_hours_per_day": p.review_hours,
               "review_hours_per_new_concept": concept_hours(p), "cares_about": p.cares_about}
        if self.c.selection or self.c.entry_knowledge:
            out["how_i_got_in"] = {"selection": self.c.selection or "(없음)",
                                   "learned_before_start": self.c.entry_knowledge,
                                   "note": "나는 이 선발·입과 준비를 거쳐 들어왔다. learned_before_start는 이미 knows에 들어 있다."}
        return out

    def view_course(self) -> dict:
        c = self.c
        return {"course": c.course_name, "target": c.target, "total_hours": c.total_hours,
                "hours_per_week": weekly_hours(c), "purpose": c.purpose,
                "learning_support": c.support_plan or "(안내 없음)",
                "subjects": [{"id": s["id"], "title": s["title"], "weeks": f"{s['week_start']}~{s['week_end']}",
                              "hours": s["hours"], "category": s["category"]} for s in self.view]}

    def view_subject(self, subject_id: str) -> dict:
        s = self.subjects.get(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음", "ids": self.order}
        return {**{k: v for k, v in s.items() if k != "quiz"}, "quiz_questions": len(s["quiz"])}

    def view_quiz(self, subject_id: str) -> dict:
        s = self.subjects.get(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음", "ids": self.order}
        if not s["quiz"]:
            return {"ok": True, "questions": [], "message": "이 교과에는 퀴즈가 없음"}
        return {"ok": True, "questions": [{"no": i + 1, **q} for i, q in enumerate(s["quiz"])]}

    def check_prerequisites(self, subject_id: str) -> dict:
        if subject_id not in self.subjects:
            return {"ok": False, "error": f"교과 {subject_id} 없음"}
        return self.prereq_facts(subject_id)

    def estimate_workload(self, week: int) -> dict:
        active = [s for s in self.view if s["week_start"] <= week <= max(s["week_end"], s["week_start"])]
        new = sum(len(s["topics"]) for s in self.view if s["week_start"] == week)
        return {"week": week, "class_hours": weekly_hours(self.c), "subjects_this_week": [s["title"] for s in active],
                "new_topics": new, "my_review_hours_per_week": self.p.review_hours * self.c.days_per_week}

    def compare_subjects(self, subject_a: str, subject_b: str) -> dict:
        a, b = self.subjects.get(subject_a), self.subjects.get(subject_b)
        if not a or not b:
            return {"ok": False, "error": "교과 id 확인", "ids": self.order}
        ta, tb = {norm(t): t for t in a["topics"]}, {norm(t) for t in b["topics"]}
        same = [ta[k] for k in ta if any(k in j or j in k for j in tb)]
        return {"overlapping_topics": same, "overlap_ratio": round(len(same) / max(min(len(ta), len(tb)), 1), 2)}

    # ── 기록 ──
    def concept_pool(self, sid: str) -> list[str]:
        s = self.subjects[sid]
        return s["concepts"] or s["topics"]

    def workload_calc(self, sid: str, new_concepts: list[str]) -> dict:
        """학습량을 코드가 정한다. 필요 복습 = 처음 배우는 개념 × 개념당 시간 + 모르는 선수 지식 × 4h,
        가능 복습 = 하루 복습 시간 × 수업 일수. 프로젝트형 교과는 모르는 선수 지식이 없으면 적정."""
        s, pool = self.subjects[sid], self.concept_pool(sid)
        gaps = self.prereq_facts(sid)["i_dont_know"]
        need = len(new_concepts) * concept_hours(self.p) + PREREQ_GAP_HOURS * len(gaps)
        avail = self.p.review_hours * s["hours"] / self.c.daily_hours
        ratio = len(new_concepts) / len(pool) if pool else 0.0
        if s["hours"] and s["project_hours"] >= PROJECT_SHARE * s["hours"]:
            label = "많음" if gaps else "적정"
        elif need > avail:
            label = "많음"
        elif ratio <= 1 / 3:
            label = "적음"
        else:
            label = "적정"
        load = need / avail if avail else (0.0 if not need else math.inf)
        levels, why = self.understanding_range(s, gaps, ratio, load)
        return {"workload": label, "new_concepts": new_concepts, "prereq_gaps": gaps,
                "review_needed_h": round(need, 1), "review_available_h": round(avail, 1),
                "load": round(load, 2) if math.isfinite(load) else None,
                "allowed_understanding": levels, "understanding_rule": why}

    @staticmethod
    def understanding_range(s: dict, gaps: list[str], ratio: float, load: float) -> tuple[list[str], str]:
        """이해도의 허용 범위. 위에서부터 먼저 맞는 조건을 쓴다. AI는 범위 안에서만 고른다."""
        if gaps:
            return ["중", "하"], f"모르는 선수 지식 {gaps}: 이 교과가 그 기초를 다루면 중, 안 다루면 하"
        if s["hours"] and s["project_hours"] >= PROJECT_SHARE * s["hours"]:
            return ["중"], "프로젝트형 교과: 만들면서 앞에서 덜 익힌 기술을 다시 익힌다"
        if ratio <= 1 / 3:
            return ["상"], "처음 배우는 개념이 1/3 이하: 대부분 아는 내용"
        if load <= 1:
            return ["상", "중"], "복습 시간 안에 소화 가능: 혼자 해내고 설명할 수 있으면 상, 질문·복습이 필요하면 중"
        if load <= LOAD_LIMIT:
            return ["중"], f"필요 복습이 가능 복습의 {load:.2f}배: 실습 시간에 질문하며 따라간다"
        return ["하"], f"필요 복습이 가능 복습의 {load:.2f}배: 실습 시간으로도 메울 수 없다"

    def write_journal(self, subject_id: str, understanding: str, new_concepts: list[str] | None = None,
                      blocked_reason: str = "", quiz_fit: str = "", quiz_note: str = "", workload: str = "") -> dict:
        s = self.subjects.get(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음", "ids": self.order}
        if understanding not in LEVELS:
            return {"ok": False, "error": "understanding은 상/중/하"}
        if s["quiz"] and quiz_fit not in ("쉬움", "적절", "어려움"):
            return {"ok": False, "error": "이 교과에는 퀴즈가 있음. view_quiz로 보고 quiz_fit(쉬움/적절/어려움)을 적으세요"}
        calc: dict = {}
        if new_concepts is not None:
            pool = {norm(c): c for c in self.concept_pool(subject_id)}
            unknown = [c for c in new_concepts if norm(c) not in pool]
            if unknown:
                return {"ok": False, "error": f"new_concepts는 이 교과의 concepts에서 고르세요: {unknown}",
                        "concepts": list(pool.values())}
            calc = self.workload_calc(subject_id, list(dict.fromkeys(pool[norm(c)] for c in new_concepts)))
            if understanding not in calc["allowed_understanding"]:
                return {"ok": False, "error": f"이 교과의 이해도는 {'/'.join(calc['allowed_understanding'])} 중에서 고르세요 "
                                              f"({calc['understanding_rule']})", "calc": calc}
            workload = calc["workload"]
        elif workload not in ("적정", "많음", "적음"):
            return {"ok": False, "error": "new_concepts(이 교과의 concepts 중 처음 배우는 것)를 적으세요",
                    "concepts": self.concept_pool(subject_id)}
        self.journal[subject_id] = {"subject_id": subject_id, "title": s["title"], "understanding": understanding,
                                    "workload": workload, "blocked_reason": blocked_reason,
                                    "quiz_fit": quiz_fit if s["quiz"] else "", "quiz_note": quiz_note if s["quiz"] else "",
                                    **({"workload_calc": calc} if calc else {})}
        return {"ok": True, **({"workload": calc} if calc else {}),
                "remaining": [x for x in self.order if x not in self.journal]}

    def report_gap(self, subject_id: str, issue: str, reason: str, severity: str, suggestion: str) -> dict:
        s = self.subjects.get(subject_id)
        if not s:
            return {"ok": False, "error": "위치(교과 id)가 올바르지 않아 보고할 수 없음", "ids": self.order}
        if severity not in ("높음", "중간", "낮음"):
            return {"ok": False, "error": "severity는 높음/중간/낮음"}
        self.gaps.append({"subject_id": subject_id, "title": s["title"], "issue": issue, "reason": reason,
                          "severity": severity, "suggestion": suggestion})
        return {"ok": True, "gaps": len(self.gaps)}

    def finish(self, scores: dict, completion: str, summary: str) -> dict:
        left = [x for x in self.order if x not in self.journal]
        if left:
            return {"ok": False, "error": f"일지가 없는 교과가 있어 끝낼 수 없음: {left}"}
        bad = [k for k in SCORE_KEYS if not isinstance(scores.get(k), (int, float)) or not 1 <= scores[k] <= 5]
        if bad:
            return {"ok": False, "error": f"점수는 1~5 정수여야 함: {bad}"}
        if completion not in ("가능", "위험", "불가"):
            return {"ok": False, "error": "completion은 가능/위험/불가"}
        self.result = {"scores": {k: math.floor(scores[k] + 0.5) for k in SCORE_KEYS},
                       "completion": completion, "summary": summary}
        self.finished = True
        return {"ok": True}

    # ── 실행 결과 ──
    def run_result(self) -> dict:
        return {"persona_id": self.p.id, "finished": self.finished, **self.result,
                "journal": list(self.journal.values()), "gaps": self.gaps, "fidelity": self.fidelity()}

    def fidelity(self) -> dict:
        """페르소나 설정과 어긋난 답. 너무 많으면 이 실행은 판정에서 뺀다 (Content_Agent judge.fidelity)."""
        issues: list[str] = []
        entries = list(self.journal.values())
        n = max(len(entries), 1)
        for e in entries:
            dont = self.prereq_facts(e["subject_id"])["i_dont_know"]
            if e["understanding"] == "상" and dont:
                issues.append(f"{e['title']}: 모르는 선수 지식 {dont}이 있는데 이해도 '상'")
            if e["quiz_fit"] == "쉬움" and (e["understanding"] == "하" or dont):
                issues.append(f"{e['title']}: 이해도 '하'이거나 모르는 선수 지식이 있는데 퀴즈가 '쉬움'")
        share = Counter(e["understanding"] for e in entries)
        level_rule = False
        if self.p.group == "non_major" and self.p.knows == [] and share["상"] / n > 0.5 and self.p.doesnt_know:
            issues.append(f"지식이 없는 학생인데 교과 {share['상']}/{n}개를 '상'으로 이해")
            level_rule = True
        if "*" in self.p.knows and share["하"] / n > 0.5:
            issues.append(f"기초를 다 아는 학생인데 교과 {share['하']}/{n}개를 '하'로 이해")
            level_rule = True
        return {"issues": issues, "excluded": level_rule or len(issues) >= max(2, round(0.3 * n))}
