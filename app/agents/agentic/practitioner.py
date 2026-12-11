"""현업 에이전트의 도구 6개. 편성표를 고치는 도구는 없다.

목표 직무 3~5년 차 현업자이자 신입 면접관 관점에서 '그 실습으로 실무에 쓸 수 있나'를 본다.
데이터는 AI 모델의 지식과 역할 설정뿐이다. 채용공고·직무 적합도 평가 데이터(data/eval)는 쓰지 않는다.
근거 인용은 코드가 블라인드 보기 원문과 대조한다. 대조에 실패한 '치명적'은 '개선권장'으로 낮춘다.
치명적·개선권장 지적은 생성 에이전트의 1회 수정(현업 피드백 반영 라운드)으로 넘어간다.
"""

from __future__ import annotations

from app.agents.agentic.learner import student_view
from app.agents.agentic.runtime import Tool, Toolbox
from app.agents.design import SEVERITY, cite
from app.core.models import Conditions, Curriculum
from app.core.views import reviewer_view

REJECT_AT = 3   # 포트폴리오 경쟁력이 이 점수 이하면 반려 (5 상위권 · 4 경쟁력 있음 · 3 평균 · 2 불리함 · 1 쓸 수 없음)
KINDS = ["실무 깊이", "빠진 실무 흐름", "신입 수준", "포트폴리오", "기타"]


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
        self.portfolio_score: int | None = None

    def tools(self) -> list[Tool]:
        return [
            Tool("get_brief", "목표 직무, 총시간, 대상, 비전공자 비율을 본다. 처음에 쓴다.", fn=self.get_brief),
            Tool("view_course", "과정 전체 구조(교과 순서·주차·시간·이론/실습/프로젝트)와 숙련목표를 본다.", fn=self.view_course),
            Tool("view_subject", "교과 상세(학습목표, 내용, 평가 방법, 시간)를 본다.",
                 {"subject_id": {"type": "string"}}, ["subject_id"], self.view_subject),
            Tool("get_check_results", "코드 점검 결과(시간·순서·주차 부하·교과 균형)를 본다. 숫자는 다시 세지 않는다.",
                 fn=self.get_check_results),
            Tool("report_issue", "현업 관점의 문제를 보고한다. 치명적은 '이대로면 신입 포트폴리오로 쓸 수 없거나 직무 핵심 실무가 통째로 빠짐'일 때만. "
                 "제안은 교과·시간·프로젝트 단위로.",
                 {"kind": {"type": "string", "enum": KINDS}, "subject_id": {"type": "string", "description": "위치 교과 id (전체면 비움)"},
                  "problem": {"type": "string"}, "reason": {"type": "string"},
                  "severity": {"type": "string", "enum": ["치명적", "개선권장", "사소함"]},
                  "suggestion": {"type": "string"}, "quote": {"type": "string", "description": "근거가 된 편성표 문구 그대로 5~60자"}},
                 ["kind", "problem", "severity", "suggestion", "quote"], self.report_issue),
            Tool("finish", "검토를 끝낸다. 종합 의견과 포트폴리오 경쟁력 점수(1~5, 프롬프트의 기준표대로)를 낸다. "
                 "3점 이하면 반려되어 생성 에이전트가 지적을 반영해 한 번 고친다.",
                 {"overall": {"type": "string", "description": "종합 의견 2~3문장"},
                  "portfolio_score": {"type": "integer", "description": "이 과정을 마친 신입의 포트폴리오 경쟁력 1~5: "
                                      "5 상위권 차별점 · 4 경쟁력 있음 · 3 평균 · 2 불리함 · 1 쓸 수 없음"}},
                 ["overall", "portfolio_score"], self.finish),
        ]

    def get_brief(self) -> dict:
        c = self.c
        return {"course_name": c.course_name, "target_job": c.target_job, "total_hours": c.total_hours, "months": c.months,
                "target": c.target, "non_major_ratio": c.non_major_ratio, "purpose": c.purpose, "track": c.track}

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

    def report_issue(self, kind: str, problem: str, severity: str, suggestion: str, quote: str, subject_id: str = "",
                     reason: str = "") -> dict:
        if severity not in SEVERITY:
            return {"ok": False, "error": "severity는 치명적/개선권장/사소함"}
        title = self.subjects.get(subject_id, {}).get("title", "")
        c = cite(quote, self.view_text)
        sev = SEVERITY[severity]
        if sev == "critical" and not (c and c["matched"]):   # 근거가 편성표에 없으면 치명적으로 인정하지 않는다
            sev = "major"
        self.issues.append({"kind": kind if kind in KINDS else "기타", "subject": title, "problem": problem,
                            "reason": reason, "severity": sev, "suggestion": suggestion, "cite": c})
        return {"ok": True, "quote_matched": bool(c and c["matched"]), "severity": sev, "issues": len(self.issues)}

    def finish(self, overall: str, portfolio_score: int) -> dict:
        if not 1 <= int(portfolio_score) <= 5:
            return {"ok": False, "error": "portfolio_score는 1~5"}
        self.overall, self.portfolio_score = overall, int(portfolio_score)
        self.finished = True
        return {"ok": True}

    # ── 결과 ──
    def result(self) -> dict:
        return {"summary": self.overall or "(현업 에이전트가 끝내지 못함)", "portfolio_score": self.portfolio_score,
                "finished": self.finished, "rejects": self.rejects(),
                "issues": [{"severity": i["severity"], "kind": i["kind"], "subject": i["subject"],
                            "problem": (f"[{i['subject']}] " if i["subject"] else "") + f"{i['kind']}: {i['problem']}",
                            "reason": i["reason"], "suggestion": i["suggestion"], "cite": i["cite"]} for i in self.issues]}

    def rejects(self) -> bool:
        """반려 여부 (2026-12-10 결정): 포트폴리오 경쟁력 3점 이하(평균 이하)면 반려. 근거 있는 치명적 지적도 반려.
        점수를 못 냈으면(끝내지 못함) 예전처럼 지적이 있으면 반려한다."""
        if self.blocking():
            return True
        if self.portfolio_score is None:
            return any(i["severity"] in ("critical", "major") for i in self.issues)
        return self.portfolio_score <= REJECT_AT

    def feedback(self) -> list[dict]:
        """반려 라운드로 보낼 지적: 반려일 때만 치명적 + 개선권장. 4점 이상이면 지적은 운영자 화면에만 남는다."""
        if not self.rejects():
            return []
        return [i for i in self.issues if i["severity"] in ("critical", "major")]

    def blocking(self) -> list[dict]:
        """자동 반려 사유: 근거 대조를 통과한 '치명적' 현업 지적."""
        return [i for i in self.issues if i["severity"] == "critical" and i["cite"] and i["cite"]["matched"]]
