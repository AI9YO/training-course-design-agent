"""시연·테스트용 도구 호출 정책. AI를 부르지 않고 정해진 순서로 도구를 부른다 (Content_Agent mock_policy 대응).

같은 입력이면 같은 결과가 나온다. 화면에는 '시연용 · 고정 응답'으로 표시된다.
"""

from __future__ import annotations

import hashlib

from app.agents.agentic.generator import GeneratorToolbox
from app.agents.agentic.learner import LearnerToolbox
from app.agents.agentic.pipeline import Policies
from app.agents.agentic.practitioner import VIEWPOINTS, PractitionerToolbox
from app.agents.agentic.validator import ValidatorToolbox

SUPPLEMENT = "비전공자 보충 실습"
BASE = {"nonmajor": 2.8, "beginner": 3.2, "csmajor": 3.8, "career_change": 3.3}


def _demo_subjects() -> list[dict]:
    from app.demo import _schedule
    return _schedule("schedule", "", "")["subjects"]


def generator_policy(gen: GeneratorToolbox):
    def run(message: str, act) -> None:
        act("get_brief", why="과정 조건과 설계 의도부터 확인")
        rules = act("get_rules", why="총시간·프로젝트 최소 비율·주당 시간 확인")
        if gen.revise:
            fb = act("get_persona_feedback", why="고칠 거리와 반드시 고칠 교과 확인")
            act("get_locks", why="잠긴 교과 확인")
            targets = list(fb.get("must_fix") or {})
            if not targets:
                common = [s for s in gen.subs if s.track != "capstone" and not gen._locked(s)]
                targets = [common[min(2, len(common) - 1)].id] if common else []
            for sid in targets:
                s = gen.subject(sid)
                act("update_subject", why="지적을 반영해 보충 실습을 넣음", subject_id=sid,
                    fields={"topics": [*s.topics, SUPPLEMENT]}, reason="비전공자 진도 지적 반영", source="학생 피드백")
                act("allocate_hours", why="보충 실습만큼 이론 비중을 낮춤",
                    weights={x.id: x.hours.total or 1 for x in gen.subs if not gen._locked(x)},
                    theory_share={sid: max((s.hours.theory - 8) / max(s.hours.total, 1), 0)}, reason="이론 → 보충 실습")
                _quiz(act, gen, gen.subject(sid))
        else:
            act("search_announcement", why="공고의 심사 기준 확인", query="심사 프로젝트")
            act("get_reference", why="분야 설명 참고")
            if gen.ncs:                                   # 계획 전에 NCS 기준 (순서는 코드가 막는다)
                units = act("get_ncs_units", why="이 직무의 NCS 능력단위 확인").get("units") or []
                act("get_ncs_unit", why="수행준거 확인", codes=[u["code"] for u in units[:3]])
            act("set_plan", why="교과를 쓰기 전에 설계 의도를 과정 구조로 풀기",
                intent_summary="비전공자 출발선을 맞추는 기초를 앞에 두고, 엔진·심화 뒤 생성형 AI를 묶은 팀 프로젝트로 포트폴리오를 만든다.",
                learning_goals=["C#과 Unity로 플레이 가능한 게임을 구현한다", "생성형 AI 도구를 개발 과정에 활용한다",
                                "팀 프로젝트에서 Git으로 협업한다"])
            demo = _demo_subjects()
            prev: list[str] = []
            for d in demo:
                act("add_subject", why=f"{d['name']}을 흐름상 이 위치에 추가", name=d["name"], track=d["track"],
                    objectives=d["objectives"][:4], topics=d["topics"][:4], assessment=d["assessment"],
                    prerequisites=[p for p in d["prerequisites"] if p in prev], concepts_taught=d["topics"][:3],
                    instructor_type=d["instructor_type"], rationale=d["rationale"],
                    deliverable="" if d["track"] == "capstone" else f"{d['name']} 내용을 적용해 만든 실습 코드 저장소와 결과 보고서")
                prev.append(d["name"])
            act("allocate_hours", why="교과별 비중을 정해 코드에 시간 배분을 맡김",
                weights={s.id: d["theory"] + d["practice"] + d["project"] for s, d in zip(gen.subs, demo, strict=True)},
                theory_share={s.id: d["theory"] / max(d["theory"] + d["practice"], 1) for s, d in zip(gen.subs, demo, strict=True)
                              if s.track != "capstone"},
                reason="공고 예시 과정의 시간 비중을 따름")
            act("check_hours", why="시간·비율·주차 확인")
            common = [s.id for s in gen.subs if s.track == "common"]
            track = [s.id for s in gen.subs if s.track == "track"]
            cap = [s.id for s in gen.subs if s.track == "capstone"]
            act("set_skill_targets", why="교과 구성이 정해졌으니 숙련목표를 연결", targets=[
                {"id": "K1", "text": "C# 문법과 자료구조로 게임 로직을 혼자 구현한다", "level": "독립 수행", "subject_ids": common or track,
                 "keywords": ["C#", "자료구조"]},
                {"id": "K2", "text": "Unity로 충돌·UI·점수가 있는 게임을 만든다", "level": "독립 수행", "subject_ids": track or common,
                 "keywords": ["Unity", "충돌", "UI"]},
                {"id": "K3", "text": "팀 프로젝트에서 생성형 AI를 활용해 기능을 완성한다", "level": "응용", "subject_ids": (track + cap) or common,
                 "keywords": ["생성형 AI", "AI 캐릭터"]}], artifact_words=["플레이 영상"])
            for sid in cap:
                _project_plan(act, gen.subject(sid))
            for s in gen.subs:
                if s.track != "capstone":
                    _quiz(act, gen, s)
            act("set_proficiency_methods", why="퀴즈 미달자 보충 방법", methods=[
                {"method": "보충 실습", "description": "퀴즈 60점 미만이면 그 주 금요일 2시간 보충 실습", "timing": "매주 금요일"},
                {"method": "코드 리뷰", "description": "프로젝트 기간 주 1회 멘토 코드 리뷰", "timing": "프로젝트 기간"}])
            pr = next((r["id"] for r in rules["rules"] if "project" in str(r.get("condition", ""))), "")
            if cap:
                act("add_compliance_note", why="프로젝트 비율 규정 근거", subject_id=cap[-1],
                    claim="팀 프로젝트 교과로 프로젝트 최소 비율을 확보", rule_id=pr)
            for name in ("check_sequence", "check_coverage", "check_week_load", "check_balance"):
                act(name, why="finish 전 점검")
        res = act("finish", why="점검 통과 확인 후 종료", summary="비전공자 기초부터 엔진·심화, 생성형 AI를 묶은 팀 프로젝트로 이어지는 게임 프로그래머 과정")
        if not res.get("ok"):
            act("finish", why="고치지 못한 FAIL을 적고 종료", summary="시연 편성표", unresolved="시연 정책이 고치지 못함")
    return run


def _project_plan(act, s) -> None:
    n = (s.week_end - s.week_start + 1) if s.week_start and s.week_end else 1
    ms = [{"weeks": f"{w}~{min(w + 1, n)}" if w < n else f"{w}", "goal": f"{w}주차 기획·구현·테스트 단계 작업 진행",
           "output": "중간 빌드와 진행 보고서"} for w in range(1, n + 1, 2)]
    act("set_project_plan", why=f"{s.name}의 마일스톤·공통 산출물·루브릭", subject_id=s.id, milestones=ms,
        deliverables=["Unity로 완성한 플레이 가능한 게임 빌드와 시연 영상", "LLM API를 연동한 AI 캐릭터 기능의 테스트 코드",
                      "Git 브랜치 전략과 코드 리뷰 기록을 담은 저장소 문서"],
        rubric=[{"name": "AI 기능 구현", "points": 40, "skill_target_ids": ["K3"],
                 "good": "AI 캐릭터 기능을 생성형 AI로 구현하고 시연에서 동작을 보임"},
                {"name": "게임 완성도", "points": 30, "skill_target_ids": ["K2"],
                 "good": "Unity 빌드에서 충돌·UI가 버그 없이 동작하고 시연 영상으로 확인됨"},
                {"name": "협업과 문서", "points": 30, "skill_target_ids": ["K1"],
                 "good": "C# 코드가 Git PR과 코드 리뷰를 거치고 저장소 문서로 재현 가능함"}])


def _quiz(act, gen: GeneratorToolbox, s) -> None:
    ks = s.skill_target_ids or [t.id for t in gen.cur.skill_targets][:1]
    topics = (s.topics or [s.name])
    qs = [{"question": f"{s.name}: '{topics[n % len(topics)]}'에 대한 설명으로 옳은 것은?",
           "choices": [f"{topics[n % len(topics)]}의 핵심 개념을 설명한 문장", f"{s.name}과 관계없는 설명 {n}A",
                       f"{s.name}과 관계없는 설명 {n}B", f"{s.name}과 관계없는 설명 {n}C"],
           "answer": 1, "explanation": "학습 내용 범위", "skill_target_ids": ks} for n in range(3)]
    act("write_quiz", why=f"{s.name} 이해도 확인 퀴즈", subject_id=s.id, questions=qs)


def student_policy(tb: LearnerToolbox):
    def run(message: str, act) -> None:
        pid = tb.p.id
        act("get_my_profile", why="내가 누구인지 확인")
        act("view_course", why="과정 전체 훑기")
        revised = any(SUPPLEMENT in s["topics"] for s in tb.view)
        for i, sid in enumerate(tb.order):
            s = act("view_subject", why="1주차부터 순서대로 수강", subject_id=sid)
            facts = act("check_prerequisites", why="선수 지식 확인", subject_id=sid)
            weak = pid in ("nonmajor", "beginner") and i in (2, 5) and SUPPLEMENT not in s["topics"]
            level = "하" if facts["i_dont_know"] or (pid == "nonmajor" and weak) else "상" if pid == "csmajor" else "중"
            args = {"subject_id": sid, "understanding": level, "workload": "많음" if level == "하" else "적정",
                    "blocked_reason": "선수 지식이 없어 진도가 빠름" if level == "하" else ""}
            if s["quiz_questions"]:
                act("view_quiz", why="퀴즈 난이도 판단", subject_id=sid)
                args |= {"quiz_fit": "어려움" if level == "하" else "쉬움" if level == "상" else "적절", "quiz_note": "시연용"}
            act("write_journal", why="수강 일지", **args)
            if level == "하" or weak:
                act("report_gap", why="이 학생에게 문제가 되는 곳 보고", subject_id=sid,
                    issue=f"{s['title']}의 진도가 이 학생에게 빠르다", reason="기초가 없어 예제를 바꾸기 어려움",
                    severity="중간", suggestion=f"{s['title']} 실습을 8시간 늘리고 이론에서 8시간을 가져온다")
        seed = int(hashlib.sha256(pid.encode()).hexdigest(), 16)
        base = BASE.get(pid, 3.4) + (0.4 if revised and pid in ("nonmajor", "beginner") else 0)
        scores = {k: max(1, min(5, round(base + off + ((seed >> n) % 3 - 1) * 0.4)))
                  for n, (k, off) in enumerate([("difficulty", -0.3), ("workload", -0.2), ("flow", 0.2),
                                                ("career", 0.3), ("motivation", 0.1)])}
        act("finish", why="모든 교과 일지를 썼으니 평가 종료", scores=scores,
            completion="위험" if pid == "nonmajor" and not revised else "가능", summary="시연용 학생 총평")
    return run


def validator_policy(tb: ValidatorToolbox):
    def run(message: str, act) -> None:
        from app.demo import _review
        crit = act("get_criteria", why="채점 기준 확인")
        act("get_check_results", why="숫자는 코드 결과를 근거로")
        course = act("view_course", why="편성 구조 확인")
        first = course["subjects"][0]["title"] if course["subjects"] else ""
        for c in crit["criteria"]:
            pts = float(c["points"] or 0)
            act("score_item", why=f"{c['item']} 채점", item_id=c["id"], expected=round(pts * 0.75, 1), quote=first,
                reason="시연용 예상 점수", suggestion="")
        titles = [s["title"] for s in course["subjects"]]
        for i in _review("review", "", "")["issues"][:3]:
            quote = next((t for t in titles if i.get("quote") and (i["quote"] in t or t in i["quote"])), first)
            act("report_issue", why="전문가 관점 지적", kind="평가 정렬", problem=i["problem"],
                severity="개선권장" if i["severity"] == "치명적" else i["severity"], suggestion=i["suggestion"], quote=quote)
        act("finish", why="모든 항목 채점 완료", overall=_review("review", "", "")["summary"])
    return run


def practitioner_policy(tb: PractitionerToolbox):
    """시연용 현업 에이전트: 프로젝트 교과에 실무 흐름(F1, 필수) 지적 1건 → 반려 1회."""
    def run(message: str, act) -> None:
        act("get_brief", why="목표 직무와 대상 확인")
        act("get_check_results", why="숫자는 코드 결과를 근거로")
        course = act("view_course", why="교과와 프로젝트 구성 확인")
        subs = course["subjects"]
        cap = next((s for s in subs if s["category"] == "capstone"), subs[-1] if subs else None)
        if cap:
            act("view_subject", why="프로젝트가 실무에 가까운지 확인", subject_id=cap["id"])
            act("report_issue", why="실무 흐름 지적", criterion="F1", subject_id=cap["id"],
                problem="프로젝트에 배포 뒤 운영(모니터링·개선) 단계가 드러나지 않음",
                suggestion="프로젝트 마지막 1주를 배포 뒤 사용자 피드백 반영·모니터링으로 배정", quote=cap["title"])
        bad = {i["kind"] for i in tb.blocking()}
        act("finish", why="검토 완료", overall="시연용 현업 총평",
            verdicts={v: ("미충족" if v in bad else "통과") for v in VIEWPOINTS})
    return run


DEMO = Policies(generator=generator_policy, student=student_policy, validator=validator_policy,
                practitioner=practitioner_policy)
