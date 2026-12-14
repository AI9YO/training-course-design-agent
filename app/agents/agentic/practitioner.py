"""현업 에이전트의 도구 6개. 편성표를 고치는 도구는 없다.

목표 직무 3~5년 차 현업자이자 신입 면접관 관점에서 '그 실습으로 실무에 쓸 수 있나'를 본다.
데이터는 AI 모델의 지식과 역할 설정뿐이다. 채용공고·직무 적합도 평가 데이터(data/eval)는 쓰지 않는다.

평가 = 할 일 = 반려 기준 (2026-12-13): 네 관점의 기준(CRITERIA)을 AI가 하나씩 판단한다.
- 미충족 기준은 report_issue로 기준 id와 함께 보고한다. 중요도(필수/권장)는 기준에 미리 정해져 있다 (AI가 그때그때 고르지 않는다).
- finish는 관점마다 통과/미충족을 낸다. 필수 기준 지적(근거 대조 통과)이 있는 관점은 미충족이어야 하고, 그 반대도 같다 (코드가 확인).
- 미충족 관점이 하나라도 있으면 반려. 근거 대조에 실패한 필수 기준 지적과 권장 기준 지적은 운영자 참고로만 남는다.
"""

from __future__ import annotations

from app.agents.agentic.learner import student_view
from app.agents.agentic.runtime import Tool, Toolbox
from app.agents.design import cite
from app.core.models import Conditions, Curriculum
from app.core.views import reviewer_view

VIEWPOINTS = ["실무 깊이", "빠진 실무 흐름", "신입 수준", "포트폴리오"]
# 기준 id → (관점, 필수|권장, 기준 문장). 문장은 prompts/practitioner_agent.md와 같게 둔다
CRITERIA: dict[str, tuple[str, str, str]] = {
    "D1": ("실무 깊이", "필수", "한 교과에서 처음 배우는 도구·기술이 실습 시간에 비해 너무 많지 않다"),
    "D2": ("실무 깊이", "필수", "핵심 기술 교과마다 학생이 직접 만들어 보는 결과물이 있다"),
    "D3": ("실무 깊이", "권장", "실습에 결과를 수치로 재는 단계가 있다"),
    "F1": ("빠진 실무 흐름", "필수", "실무 흐름 단계(문제 정의~협업)가 과정 어딘가에 실습으로 있다"),
    "L1": ("신입 수준", "필수", "신입에게 과한 주제가 필수 실습으로 들어가 있지 않다"),
    "L2": ("신입 수준", "필수", "과정이 전제하는 기본기를 과정에서 가르치거나 입과 조건(대상·선발·사전 학습)으로 갖추고 들어온다"),
    "P1": ("포트폴리오", "필수", "팀 프로젝트가 동작하는 결과를 요구한다"),
    "P2": ("포트폴리오", "필수", "개선 근거(평가 기준·개선 전후 비교)를 요구한다"),
    "P3": ("포트폴리오", "권장", "개인 기여를 보여 줄 산출물이 있다"),
    "P4": ("포트폴리오", "권장", "실제 데이터나 실제 사용자 문제를 다루는 조건이 있다"),
}
VERDICTS = ["통과", "미충족"]


class PractitionerToolbox(Toolbox):
    agent = "현업 에이전트"

    def __init__(self, cur: Curriculum, c: Conditions, check_report: dict):
        super().__init__()
        self.c = c
        self.view = student_view(cur)
        self.subjects = {s["id"]: s for s in self.view}
        self.view_text = reviewer_view(cur)
        self.targets = [{"id": t.id, "text": t.text, "subject_ids": t.subject_ids} for t in cur.skill_targets]
        self.check_report = check_report
        self.issues: list[dict] = []
        self.overall = ""
        self.verdicts: dict[str, str] = {}

    def tools(self) -> list[Tool]:
        return [
            Tool("get_brief", "목표 직무, 총시간, 대상, 비전공자 비율을 본다. 처음에 쓴다.", fn=self.get_brief),
            Tool("view_course", "과정 전체 구조(교과 순서·주차·시간·이론/실습/프로젝트)와 숙련목표를 본다.", fn=self.view_course),
            Tool("view_subject", "교과 상세(학습목표, 내용, 평가 방법, 시간)를 본다.",
                 {"subject_id": {"type": "string"}}, ["subject_id"], self.view_subject),
            Tool("get_check_results", "코드 점검 결과(시간·순서·주차 부하·교과 균형)를 본다. 숫자는 다시 세지 않는다.",
                 fn=self.get_check_results),
            Tool("report_issue", "미충족인 기준 하나를 보고한다. 기준(criterion)의 중요도(필수/권장)는 미리 정해져 있다. "
                 "제안은 교과·시간·프로젝트 단위로.",
                 {"criterion": {"type": "string", "enum": list(CRITERIA), "description": "; ".join(
                     f"{k} {v[0]}·{v[1]}: {v[2]}" for k, v in CRITERIA.items())},
                  "subject_id": {"type": "string", "description": "위치 교과 id (전체면 비움)"},
                  "problem": {"type": "string"}, "reason": {"type": "string"},
                  "suggestion": {"type": "string"}, "quote": {"type": "string", "description": "근거가 된 편성표 문구 그대로 5~60자"}},
                 ["criterion", "problem", "suggestion", "quote"], self.report_issue),
            Tool("finish", "검토를 끝낸다. 관점마다 판정(통과/미충족)과 종합 의견을 낸다. 필수 기준을 하나라도 못 넘은 관점은 미충족이고, "
                 "미충족 관점이 있으면 반려된다.",
                 {"overall": {"type": "string", "description": "종합 의견 2~3문장"},
                  "verdicts": {"type": "object", "description": f"관점 → 통과|미충족. 관점: {VIEWPOINTS}",
                               "properties": {v: {"type": "string", "enum": VERDICTS} for v in VIEWPOINTS},
                               "required": VIEWPOINTS}},
                 ["overall", "verdicts"], self.finish),
        ]

    def get_brief(self) -> dict:
        c = self.c
        return {"course_name": c.course_name, "target_job": c.target_job, "total_hours": c.total_hours, "months": c.months,
                "target": c.target, "non_major_ratio": c.non_major_ratio, "purpose": c.purpose, "track": c.track,
                # L2 판단용: 입과 조건으로 이미 갖추고 들어오는 기본기
                "selection": c.selection or "(선발 조건 없음)", "entry_knowledge": c.entry_knowledge or []}

    def view_course(self) -> dict:
        return {"subjects": [{k: s[k] for k in ("id", "title", "category", "week_start", "week_end", "hours",
                                                "theory_hours", "practice_hours", "project_hours")} for s in self.view],
                "skill_targets": self.targets}

    def view_subject(self, subject_id: str) -> dict:
        s = self.subjects.get(subject_id)
        if not s:
            return {"ok": False, "error": f"교과 {subject_id} 없음", "ids": list(self.subjects)}
        return {k: v for k, v in s.items() if k not in ("quiz_questions",)}

    def get_check_results(self) -> dict:
        return {name: {"pass": r["pass"], "issues": r["issues"], **{k: v for k, v in r.items() if k in ("metrics", "weeks", "subjects")}}
                for name, r in self.check_report["results"].items()}

    def report_issue(self, criterion: str, problem: str, suggestion: str, quote: str, subject_id: str = "",
                     reason: str = "") -> dict:
        if criterion not in CRITERIA:
            return {"ok": False, "error": f"criterion은 {list(CRITERIA)} 중 하나"}
        view, level, text = CRITERIA[criterion]
        title = self.subjects.get(subject_id, {}).get("title", "")
        c = cite(quote, self.view_text)
        self.issues.append({"criterion": criterion, "kind": view, "level": level, "subject": title, "problem": problem,
                            "reason": reason, "suggestion": suggestion, "cite": c,
                            # 화면·판정 표시용 심각도: 근거 확인된 필수 = major(반려 사유), 그 밖 = minor(운영자 참고)
                            "severity": "major" if level == "필수" and c and c["matched"] else "minor"})
        return {"ok": True, "criterion": f"{criterion} {view}·{level}", "quote_matched": bool(c and c["matched"]),
                "counts_for_rejection": self.issues[-1]["severity"] == "major", "issues": len(self.issues)}

    def finish(self, overall: str, verdicts: dict) -> dict:
        missing = [v for v in VIEWPOINTS if verdicts.get(v) not in VERDICTS]
        if missing:
            return {"ok": False, "error": f"관점마다 통과/미충족을 정하세요: {missing}"}
        blocked = {i["kind"] for i in self.blocking()}
        wrong_pass = [v for v in VIEWPOINTS if v in blocked and verdicts[v] == "통과"]
        no_reason = [v for v in VIEWPOINTS if verdicts[v] == "미충족" and v not in blocked]
        if wrong_pass:
            return {"ok": False, "error": f"{wrong_pass}: 근거 확인된 필수 기준 지적이 있어 '통과'일 수 없어요 (미충족으로 판정하거나 지적이 틀렸다면 다시 보세요)"}
        if no_reason:
            return {"ok": False, "error": f"{no_reason}: '미충족'이면 그 관점의 필수 기준 지적을 근거 문구와 함께 report_issue로 먼저 보고하세요"}
        self.overall, self.verdicts = overall, {v: verdicts[v] for v in VIEWPOINTS}
        self.finished = True
        return {"ok": True, "rejects": self.rejects()}

    # ── 결과 ──
    def result(self) -> dict:
        return {"summary": self.overall or "(현업 에이전트가 끝내지 못함)", "verdicts": self.verdicts,
                "finished": self.finished, "rejects": self.rejects(),
                "issues": [{"severity": i["severity"], "criterion": i["criterion"], "level": i["level"], "kind": i["kind"],
                            "subject": i["subject"],
                            "problem": (f"[{i['subject']}] " if i["subject"] else "") + f"{i['kind']} {i['criterion']}: {i['problem']}",
                            "reason": i["reason"], "suggestion": i["suggestion"], "cite": i["cite"]} for i in self.issues]}

    def rejects(self) -> bool:
        """반려 = 미충족 관점이 하나라도 있음 (= 근거 확인된 필수 기준 지적이 있음). 끝내지 못했으면 필수 지적으로 판단."""
        if self.verdicts:
            return any(x == "미충족" for x in self.verdicts.values())
        return bool(self.blocking())

    def feedback(self) -> list[dict]:
        """반려 라운드로 보낼 지적: 반려일 때만, 근거 확인된 필수 기준 지적. 권장 기준은 운영자 화면에만."""
        return self.blocking() if self.rejects() else []

    def blocking(self) -> list[dict]:
        """반려 사유: 근거 대조를 통과한 필수 기준 지적."""
        return [i for i in self.issues if i["level"] == "필수" and i["cite"] and i["cite"]["matched"]]
