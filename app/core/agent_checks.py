"""에이전트 생성기의 코드 검증 5개 (check_*) — LLM 없음.

이식: Content_Agent generator_agent/checks.py (선수 개념·숙련목표·퀴즈·보충 방법) + 이 서비스의 규정 엔진·S-01~06.
- FAIL: finish를 막는다 (규정 축에 반영)
- WARN: 막지 않는다. 검증 에이전트에게 판단 근거로 넘긴다 (경험칙이라 기준값이 확정되지 않음)
"""

from __future__ import annotations

from statistics import mean

from app.core.detail_checks import check_details
from app.core.models import Conditions, Curriculum, Rule, Subject
from app.core.preflight import project_ratio_floor, weekly_hours
from app.core.rules.engine import check as engine_check
from app.core.schedule_checks import check_schedule

QUIZ_MIN = 3
EVAL_GAP_WEEKS = 4
WEEK_LOAD_FACTOR = 2.0        # 주차 새 개념 수가 평균의 이 배수 이상이면 WARN (설계안 '정해야 할 것' 2번)
WEEK_LOAD_MIN_NEW = 5         # 평균이 작을 때 너무 쉽게 걸리지 않게 하는 하한
THEORY_HEAVY = 0.7            # 일반 교과 이론 비율이 이보다 크면 WARN
HOURS_PER_OBJECTIVE_MAX = 60  # 학습목표 하나당 시간이 이보다 길면 '목표가 적음' WARN
HOURS_PER_OBJECTIVE_MIN = 4   # 이보다 짧으면 '목표가 너무 많음' WARN


def norm(text: str) -> str:
    return "".join(str(text).lower().split())


def _match(term: str, pool: set[str]) -> bool:
    t = norm(term)
    return bool(t) and any(t in p or p in t for p in pool if p)


def _issue(level: str, code: str, where: str, message: str) -> dict:
    return {"level": level, "code": code, "where": where, "message": message}


class _CoverageIssues(list):
    """가져온 편성표면 생성 에이전트 전용 칸의 FAIL을 N/A(정보 없음)로 바꿔 담는다."""

    def __init__(self, imported: bool):
        super().__init__()
        self.imported = imported

    def append(self, issue: dict) -> None:
        if self.imported and issue["level"] == "FAIL" and issue["code"] in GENERATOR_ONLY:
            issue = {**issue, "level": "N/A", "message": issue["message"].split(" (")[0] + " — 가져온 편성표에는 없는 칸이라 판단하지 않음"}
        super().append(issue)


def subjects(cur: Curriculum) -> list[Subject]:
    return [s for c in cur.courses for s in c.subjects]


def _result(name: str, issues: list[dict], **extra) -> dict:
    return {"check": name, "pass": not any(i["level"] == "FAIL" for i in issues), "issues": issues, **extra}


# ── 1. 시간·규정 ──

def check_hours(cur: Curriculum, c: Conditions, rules: list[Rule]) -> dict:
    """확정 규정(엔진) + S-01·02·03·05·06 + 숫자 정합성. S-04(필수 교과)는 check_coverage가 본다."""
    out: list[dict] = []
    if not subjects(cur):
        return _result("check_hours", [_issue("FAIL", "empty", "전체", "교과가 없음")])
    report = engine_check(rules, cur)
    for course in report.courses:
        for r in course.results:
            if r.status == "fail":
                out.append(_issue("FAIL", "rule", r.rule_id, f"{r.item}: 기준 {r.criterion}, 현재 {r.actual}"
                                  + (f" → {r.on_violation}" if r.on_violation else "")))
            elif r.status == "warn":
                out.append(_issue("WARN", "rule", r.rule_id, f"{r.item} (조건부·미검증): 기준 {r.criterion}, 현재 {r.actual}"))
        out += [_issue("FAIL", "integrity", course.course, i) for i in course.integrity_issues]
    hint = {"S-01": "allocate_hours를 다시 부르세요", "S-02": "프로젝트 교과(track=capstone) 비중을 올려 allocate_hours",
            "S-03": "총시간·교과 수를 확인하세요", "S-05": "allocate_hours를 다시 부르면 주차가 다시 계산돼요",
            "S-06": "allocate_hours를 다시 부르세요"}
    for r in check_schedule(cur, c, project_ratio_floor(c, rules)):
        if r.rule_id != "S-04" and r.status == "fail":
            out.append(_issue("FAIL", r.rule_id, r.course, f"{r.item}: 현재 {r.actual} (기준 {r.criterion}) → {hint.get(r.rule_id, '')}"))
    subs = subjects(cur)
    total = sum(s.hours.total for s in subs)
    metrics = {"total_hours": total, "project_hours": sum(s.hours.project for s in subs),
               "project_ratio": round(sum(s.hours.project for s in subs) / total, 3) if total else 0,
               "target_total_hours": c.total_hours, "project_ratio_floor": round(project_ratio_floor(c, rules), 3),
               "last_week": max((s.week_end or 0 for s in subs), default=0)}
    return _result("check_hours", out, metrics=metrics)


# ── 2. 순서 ──

def check_sequence(cur: Curriculum, entry_knowledge: list[str] = (), only: set[str] | None = None) -> dict:
    """선수 개념이 앞 교과의 가르치는 개념·교과명·내용에 있는지. only가 있으면 그 교과만 검사(수정 모드)."""
    out: list[dict] = []
    known: set[str] = {norm(k) for k in entry_knowledge}
    for s in subjects(cur):
        missing = [p for p in s.prerequisites if not _match(p, known)]
        if missing and (only is None or s.id in only):
            out.append(_issue("FAIL", "prerequisite", s.id,
                              f"{s.name}: 선수 개념 {missing}을 앞에서 가르치지 않음. 앞 교과 concepts_taught에 넣거나, "
                              "순서를 바꾸거나, 선수 개념 이름을 앞에서 배운 개념에 맞추세요"))
        known |= {norm(x) for x in [*s.concepts_taught, s.name, *s.topics]}
    return _result("check_sequence", out)


# ── 3. 빠진 것 ──

def matches_required(req: str, subs: list[Subject]) -> bool:
    """필수 교과: 이름이 통째로 있거나 핵심 단어(2글자 이상)의 절반 이상이 한 교과 이름·내용에 있으면 인정."""
    words = [w.lower() for w in req.split() if len(w) >= 2]
    for s in subs:
        hay = (s.name + " " + " ".join(s.topics)).lower()
        if norm(req) in norm(hay) or (words and sum(w in hay for w in words) * 2 >= len(words)):
            return True
    return False


# 생성 에이전트가 채우는 칸. 가져온 편성표에는 원래 없으므로 위반(FAIL)이 아니라 '정보 없음'(N/A)으로 둔다
GENERATOR_ONLY = ("plan", "skill_targets", "skill_link", "skill_quiz", "quiz", "proficiency",
                  "deliverable", "project_plan", "milestone", "project_deliverable", "rubric", "rubric_link")


def check_coverage(cur: Curriculum, c: Conditions, must_fix: dict[str, str] | None = None,
                   touched: set[str] | None = None, stale_quiz: set[str] | None = None, imported: bool = False) -> dict:
    out = _CoverageIssues(imported)
    subs = subjects(cur)
    ids = {s.id for s in subs}
    for req in c.required_subjects:
        if not matches_required(req, subs):
            out.append(_issue("FAIL", "S-04", req, f"필수 교과 '{req}'이 교과 이름·내용에 없음"))
    if cur.plan is None or not cur.plan.learning_goals:
        out.append(_issue("FAIL", "plan", "전체", "설계 계획·과정 학습 목표가 없음 (set_plan)"))
    if not cur.skill_targets:
        out.append(_issue("FAIL", "skill_targets", "전체", "숙련목표가 없음 (set_skill_targets)"))
    quizzed = {t for s in subs for q in s.quiz for t in q.skill_target_ids}
    for t in cur.skill_targets:
        if not [x for x in t.subject_ids if x in ids]:
            out.append(_issue("FAIL", "skill_link", t.id, f"숙련목표 {t.id}를 기르는 교과가 연결되지 않음"))
        if t.id not in quizzed:
            out.append(_issue("FAIL", "skill_quiz", t.id, f"숙련목표 {t.id}를 확인하는 퀴즈 문항이 없음"))
    for s in subs:
        if s.track != "capstone" and len(s.quiz) < QUIZ_MIN:
            out.append(_issue("FAIL", "quiz", s.id, f"{s.name}: 퀴즈 {len(s.quiz)}문항 (프로젝트가 아닌 교과는 {QUIZ_MIN}문항 이상)"))
    for sid in sorted(stale_quiz or set()):
        if sid in ids:
            out.append(_issue("FAIL", "quiz_stale", sid, f"{sid}: 내용을 고친 뒤 퀴즈를 다시 쓰지 않음 (write_quiz)"))
    if not cur.proficiency_methods:
        out.append(_issue("FAIL", "proficiency", "전체", "숙련도 향상(보충) 방법이 없음 (set_proficiency_methods)"))
    for sid, why in (must_fix or {}).items():
        if sid in ids and sid not in (touched or set()):
            out.append(_issue("FAIL", "must_fix", sid, f"{sid}: 반드시 고칠 교과인데 고치지 않음 ({why})"))
    # 상세도: 일반 교과 제출물, 팀 프로젝트 마일스톤·공통 산출물·루브릭 (app/core/detail_checks.py)
    for i in check_details(cur, _issue):
        out.append(i)
    # 평가 간격: 퀴즈를 보는 주차(교과 끝 주차) 사이가 4주를 넘으면 WARN. 프로젝트 기간은 산출물로 평가하므로 뺀다
    prev = 0
    for w in sorted({s.week_end for s in subs if s.quiz and s.week_end}):
        if w - prev > EVAL_GAP_WEEKS:
            out.append(_issue("WARN", "eval_gap", f"{prev + 1}~{w}주", f"{prev + 1}~{w}주차에 평가(퀴즈)가 없음"))
        prev = w
    return _result("check_coverage", out)


# ── 4. 주차 부하 ──

def week_table(cur: Curriculum, c: Conditions) -> list[dict]:
    subs = subjects(cur)
    last = max((s.week_end or 0 for s in subs), default=0)
    rows = []
    for w in range(1, last + 1):
        active = [s for s in subs if (s.week_start or 0) <= w <= (s.week_end or 0)]
        starting = [s for s in subs if s.week_start == w]
        new = sum(len(s.concepts_taught or s.topics) for s in starting)
        rows.append({"week": w, "subjects": [s.name for s in active], "new_concepts": new,
                     "hours": min(weekly_hours(c), sum(s.hours.total / max((s.week_end or 0) - (s.week_start or 0) + 1, 1)
                                                       for s in active))})
    return rows


def check_week_load(cur: Curriculum, c: Conditions) -> dict:
    rows = week_table(cur, c)
    out: list[dict] = []
    if rows:
        starts = [r["new_concepts"] for r in rows if r["new_concepts"]]   # 새 교과가 시작하는 주끼리 비교
        avg = mean(starts) if starts else 0
        limit = max(avg * WEEK_LOAD_FACTOR, WEEK_LOAD_MIN_NEW)
        for r in rows:
            if r["new_concepts"] >= limit:
                out.append(_issue("WARN", "week_load", f"{r['week']}주",
                                  f"{r['week']}주차 새 개념 {r['new_concepts']}개 (평균 {avg:.1f}개의 {r['new_concepts'] / avg:.1f}배)"
                                  if avg else f"{r['week']}주차 새 개념 {r['new_concepts']}개"))
    return _result("check_week_load", out, weeks=rows)


# ── 5. 교과 균형 ──

def check_balance(cur: Curriculum) -> dict:
    out: list[dict] = []
    table = []
    for s in subjects(cur):
        h = s.hours
        theory_ratio = h.theory / h.total if h.total else 0
        table.append({"id": s.id, "name": s.name, "hours": h.total, "theory_ratio": round(theory_ratio, 2),
                      "objectives": len(s.objectives)})
        if s.track == "capstone" or not h.total:
            continue
        if theory_ratio > THEORY_HEAVY:
            out.append(_issue("WARN", "theory_heavy", s.id, f"{s.name}: 이론 {theory_ratio:.0%} · 실습 {1 - theory_ratio:.0%}"))
        n = len(s.objectives)
        if n and h.total / n > HOURS_PER_OBJECTIVE_MAX:
            out.append(_issue("WARN", "few_objectives", s.id, f"{s.name}: {h.total:g}시간에 학습목표 {n}개"))
        if n and h.total / n < HOURS_PER_OBJECTIVE_MIN:
            out.append(_issue("WARN", "many_objectives", s.id, f"{s.name}: {h.total:g}시간에 학습목표 {n}개 (너무 많음)"))
    return _result("check_balance", out, subjects=table)


def run_all(cur: Curriculum, c: Conditions, rules: list[Rule], *, must_fix: dict[str, str] | None = None,
            touched: set[str] | None = None, stale_quiz: set[str] | None = None,
            sequence_only: set[str] | None = None, imported: bool = False) -> dict:
    """imported: 가져온 편성표. 생성 에이전트 전용 칸(계획·숙련목표·퀴즈·보충 방법)이 비어도 FAIL로 세지 않는다."""
    results = [check_hours(cur, c, rules), check_sequence(cur, c.entry_knowledge, only=sequence_only),
               check_coverage(cur, c, must_fix, touched, stale_quiz, imported), check_week_load(cur, c), check_balance(cur)]
    fails = [i for r in results for i in r["issues"] if i["level"] == "FAIL"]
    return {"pass": not fails, "fail_count": len(fails), "results": {r["check"]: r for r in results}}


def blocking_fails(report: dict | None, names: tuple[str, ...] = ("check_hours", "check_sequence", "check_coverage")) -> list[str]:
    """판정 규정 축에 넣을 FAIL 문장."""
    if not report:
        return []
    return [f"{i['where']} · {i['message']}" for n in names for i in report["results"].get(n, {}).get("issues", [])
            if i["level"] == "FAIL"]
