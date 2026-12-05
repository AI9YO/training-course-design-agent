"""검증 에이전트(커리큘럼 평가 전문가)의 도구 9개. 편성표를 고치는 도구는 없다.

숫자는 코드 점검 결과(get_check_results)를 근거로 쓰고 다시 세지 않는다. 설계가 '말이 되는지'와 심사 관점을 본다.
근거 인용은 코드가 보여 준 편성표 원문과 대조한다 (design.cite). 블라인드 보기만 받는다 (p3).
"""

from __future__ import annotations

from app.agents.agentic.generator import keyword_search
from app.agents.agentic.learner import student_view
from app.agents.agentic.runtime import Tool, Toolbox
from app.agents.design import SEVERITY, cite
from app.core.models import Conditions, Curriculum, ReviewItem, ReviewResult, Rule
from app.core.views import reviewer_view

KINDS = ["시간 분배", "순서", "주차 부하", "평가 정렬", "판단형 규정", "트렌드", "정보 없음", "기타"]
NO_INFO = "정보 없음"   # 원본에 없는 칸 때문에 판단할 수 없음 — 위반이 아니므로 항상 '사소함', 반려 사유가 아니다


def missing_fields(cur: Curriculum) -> list[str]:
    """편성표 전체에서 비어 있는 칸. 가져온 편성표면 원본 자료에 없던 정보라 위반으로 보지 않는다."""
    subs = [s for c in cur.courses for s in c.subjects]
    out = []
    if not any(s.assessment.strip() for s in subs):
        out.append("교과별 평가 방법")
    if not any(s.quiz for s in subs):
        out.append("퀴즈 문항")
    if not any(s.prerequisites for s in subs):
        out.append("선수 교과")
    if not any(s.instructor_type.strip() for s in subs):
        out.append("강사 구분(현직자 여부)")
    if cur.plan is None or not cur.plan.learning_goals:
        out.append("과정 학습목표(설계 계획)")
    if not cur.skill_targets:
        out.append("숙련목표")
    if not cur.proficiency_methods:
        out.append("숙련도 보충 방법")
    return out


def operation_plan(c: Conditions) -> dict[str, str]:
    """운영자가 3단계에 적은 모집·선발·입과 준비·학습 관리 계획 (편성표 밖의 사실)."""
    plan = {"selection": c.selection.strip(), "support_plan": c.support_plan.strip()}
    if c.entry_knowledge:
        plan["entry_knowledge"] = "입과 때 갖추는 것: " + ", ".join(c.entry_knowledge)
    return {k: v for k, v in plan.items() if v}


class ValidatorToolbox(Toolbox):
    agent = "검증 에이전트"

    def __init__(self, cur: Curriculum, c: Conditions, rules: list[Rule], criteria: list[dict], check_report: dict,
                 articles: list[dict] = (), announcement: str = "", imported: bool = False):
        super().__init__()
        self.imported = imported
        self.not_in_source = missing_fields(cur) if imported else []
        self.c, self.criteria = c, [x for x in criteria if (x.get("item") or x.get("name"))]
        self.view = student_view(cur)
        self.subjects = {s["id"]: s for s in self.view}
        self.plan = operation_plan(c)
        # 운영 계획 문장도 근거 인용 대상이다 (모집·선발·관리 항목은 편성표가 아니라 이 계획에 근거한다)
        self.view_text = reviewer_view(cur) + ("\n\n[운영 계획]\n" + "\n".join(self.plan.values()) if self.plan else "")
        self.check_report = check_report
        self.judge_rules = [{"id": r.id, "item": r.item, "grade": r.grade, "note": r.description[:200]}
                            for r in rules if r.method in ("judge", "statement")]
        self.articles = list(articles)
        self.passages = [{"text": p.strip()} for p in (announcement or "").split("\n\n") if p.strip()]
        self.scores: dict[str, dict] = {}
        self.issues: list[dict] = []
        self.overall = ""

    def _items(self) -> list[dict]:
        return [{"id": f"C{i + 1}", "item": x.get("item") or x.get("name"), "points": x.get("points") or x.get("score"),
                 "area": x.get("area", "")} for i, x in enumerate(self.criteria)]

    def tools(self) -> list[Tool]:
        return [
            Tool("get_criteria", "평가 맥락(대상·목적·직무), 원본에 없는 칸, 판단·기재형 규정, 심사채점표(있을 때)를 본다. 처음에 쓴다.",
                 fn=self.get_criteria),
            Tool("view_course", "과정 전체 구조(교과 순서·주차·시간·이론/실습/프로젝트)를 본다.", fn=self.view_course),
            Tool("view_subject", "교과 상세(학습목표, 내용, 평가 방법, 선수 개념, 퀴즈 문항)를 본다.",
                 {"subject_id": {"type": "string"}}, ["subject_id"], self.view_subject),
            Tool("search_announcement", "공고·심사기준 원문에서 관련 구절을 찾는다.", {"query": {"type": "string"}}, ["query"],
                 self.search_announcement),
            Tool("search_regulations", "운영 규정 조문을 찾는다. 판단형 규정을 확인할 때 쓴다.", {"query": {"type": "string"}}, ["query"],
                 self.search_regulations),
            Tool("get_check_results", "코드 점검 결과(시간·순서·빠진 것 FAIL, 주차 부하·교과 균형 WARN과 표)를 본다. 숫자는 다시 세지 않는다.",
                 fn=self.get_check_results),
            Tool("score_item", "채점 항목 하나의 예상 점수, 근거 인용(편성표 문구 그대로 5~60자), 부족한 점, 제안을 남긴다.",
                 {"item_id": {"type": "string"}, "expected": {"type": "number"}, "quote": {"type": "string"},
                  "reason": {"type": "string"}, "suggestion": {"type": "string"}},
                 ["item_id", "expected", "quote", "reason"], self.score_item),
            Tool("report_issue", "설계 문제를 보고한다. 치명적은 학습자가 목표 역량에 도달할 수 없거나 필수 규정 위반일 때만. "
                 "원본에 없는 칸 때문에 판단할 수 없는 것은 kind '정보 없음'으로 (항상 사소함). 제안은 교과·주차·시간 단위로.",
                 {"kind": {"type": "string", "enum": KINDS}, "subject_id": {"type": "string", "description": "위치 교과 id (전체면 비움)"},
                  "problem": {"type": "string"}, "reason": {"type": "string"},
                  "severity": {"type": "string", "enum": ["치명적", "개선권장", "사소함"]},
                  "suggestion": {"type": "string"}, "quote": {"type": "string", "description": "근거가 된 편성표 문구 그대로 5~60자"}},
                 ["kind", "problem", "severity", "suggestion", "quote"], self.report_issue),
            Tool("finish", "검토를 끝낸다. 채점표 항목을 모두 score_item으로 채워야 끝난다.",
                 {"overall": {"type": "string", "description": "종합 의견 2~3문장"}}, ["overall"], self.finish),
        ]

    def get_criteria(self) -> dict:
        out = {"criteria": self._items(), "judge_rules": self.judge_rules,
               "target": self.c.target, "purpose": self.c.purpose, "target_job": self.c.target_job,
               "operation_plan": self.plan or "(운영자가 적은 모집·선발·관리 계획 없음 — 편성표 밖 항목은 근거 없음)"}
        if self.imported:
            out["source"] = "가져온 편성표 (외부 커리큘럼 자료를 옮긴 것)"
            out["not_in_source"] = self.not_in_source
            out["note"] = ("not_in_source의 칸은 원본 자료에 원래 없던 정보다. 비어 있다는 이유로 위반·치명적으로 보지 말고, "
                           "꼭 필요하면 kind '정보 없음'으로 한 번만 적는다. 있는 내용(교과·시간·순서·목표·내용)으로 평가한다.")
        if not self.criteria:
            out["criteria_note"] = "심사채점표가 없다. score_item 없이 report_issue와 finish만 쓴다."
        return out

    def view_course(self) -> dict:
        return {"subjects": [{k: s[k] for k in ("id", "title", "category", "week_start", "week_end", "hours",
                                                "theory_hours", "practice_hours", "project_hours")} for s in self.view]}

    def view_subject(self, subject_id: str) -> dict:
        s = self.subjects.get(subject_id)
        return s if s else {"ok": False, "error": f"교과 {subject_id} 없음", "ids": list(self.subjects)}

    def search_announcement(self, query: str) -> dict:
        if not self.passages:
            return {"uploaded": False}
        return {"uploaded": True, "passages": [h["text"][:400] for h in keyword_search(self.passages, query, "text", 5)]}

    def search_regulations(self, query: str) -> dict:
        return {"articles": [{"article": h["article"], "text": h["text"][:700]} for h in keyword_search(self.articles, query, "text", 4)]}

    def get_check_results(self) -> dict:
        return {name: {"pass": r["pass"], "issues": r["issues"], **{k: v for k, v in r.items() if k in ("metrics", "weeks", "subjects")}}
                for name, r in self.check_report["results"].items()}

    def score_item(self, item_id: str, expected: float, quote: str, reason: str, suggestion: str = "") -> dict:
        item = next((x for x in self._items() if x["id"] == item_id), None)
        if not item:
            return {"ok": False, "error": f"없는 항목 id: {item_id}", "ids": [x["id"] for x in self._items()]}
        pts = float(item["points"] or 0)
        if pts and not 0 <= expected <= pts:
            return {"ok": False, "error": f"expected는 0~{pts:g}"}
        c = cite(quote, self.view_text)
        self.scores[item_id] = {"item": item["item"], "points": pts, "expected": expected, "reason": reason,
                                "suggestion": suggestion, "cite": c}
        return {"ok": True, "quote_matched": bool(c and c["matched"]),
                "remaining": [x["id"] for x in self._items() if x["id"] not in self.scores]}

    def report_issue(self, kind: str, problem: str, severity: str, suggestion: str, quote: str, subject_id: str = "",
                     reason: str = "") -> dict:
        if severity not in SEVERITY:
            return {"ok": False, "error": "severity는 치명적/개선권장/사소함"}
        title = self.subjects.get(subject_id, {}).get("title", "")
        c = cite(quote, self.view_text)
        if kind == NO_INFO:
            severity = "사소함"            # 정보 없음은 위반이 아니다
        self.issues.append({"kind": kind if kind in KINDS else "기타", "subject": title, "problem": problem,
                            "reason": reason, "severity": SEVERITY[severity], "suggestion": suggestion, "cite": c})
        return {"ok": True, "quote_matched": bool(c and c["matched"]), "issues": len(self.issues)}

    def finish(self, overall: str) -> dict:
        left = [x["id"] for x in self._items() if x["id"] not in self.scores]
        if left:
            return {"ok": False, "error": f"채점하지 않은 항목이 있음: {left}"}
        self.overall = overall
        self.finished = True
        return {"ok": True}

    # ── 결과 ──
    def review_result(self) -> ReviewResult:
        items = [ReviewItem(item=s["item"], points=s["points"], expected=s["expected"], reason=s["reason"])
                 for s in self.scores.values()]
        return ReviewResult(
            summary=self.overall or "(검증 에이전트가 끝내지 못함)", items=items,
            expected_total=sum(i.expected for i in items) if items else None,
            max_total=sum(i.points for i in items) if items else None,
            issues=[{"severity": i["severity"], "problem": (f"[{i['subject']}] " if i["subject"] else "") + f"{i['kind']}: {i['problem']}",
                     "suggestion": i["suggestion"], "subject": i["subject"], "cite": i["cite"], "kind": i["kind"]}
                    for i in self.issues],
        )

    def blocking(self) -> list[dict]:
        """자동 반려 사유: 근거 대조를 통과한 '치명적' 판단형 규정 위반."""
        return [i for i in self.issues if i["kind"] == "판단형 규정" and i["severity"] == "critical"
                and i["cite"] and i["cite"]["matched"]]
