"""상세도 검사 — 제출물·마일스톤·공통 산출물·루브릭 (코드만, LLM 없음).

생성 결과의 상세도가 현업 지적에 따라 들쭉날쭉하지 않도록 finish 전에 최소 기준을 강제한다 (docs/검증_기준표.md).
기준 단어는 미리 저장하지 않는다: 교과 내용 단어는 그 교과의 이름·내용·목표·개념에서, 루브릭 기준 단어는
생성 에이전트가 과정마다 정한 숙련목표 keywords에서 가져온다. 그래서 어떤 과정이 들어와도 같은 방식으로 동작한다.
"""

from __future__ import annotations

import re

from app.core.models import Curriculum, Subject

# ── 기준값 (조정은 여기서) ──
DELIVERABLE_MIN_CHARS = 15        # 제출물·공통 산출물 최소 길이 (공백 제외)
MILESTONE_GOAL_MIN_CHARS = 8
MILESTONE_MAX_WEEKS = 2           # 마일스톤 하나가 덮는 최대 주 수
PROJECT_DELIVERABLES_MIN = 3
RUBRIC_ITEMS_MIN = 3
RUBRIC_TOTAL = 100
RUBRIC_POINTS_MIN, RUBRIC_POINTS_MAX = 10, 50
RUBRIC_GOOD_MIN_CHARS = 15

# 결과물 형태 단어: 어디에나 붙는 말이라 '교과 내용 단어'로 세지 않는다. 제출물에 꼭 있어야 하는 단어가 아니다 (2026-12-09 결정)
ARTIFACT_WORDS = [
    "노트북", "코드", "저장소", "레포", "리포지토리", "PR", "API", "URL", "서버", "앱", "웹페이지", "페이지", "대시보드",
    "챗봇", "모델", "파이프라인", "스크립트", "리포트", "보고서", "비교표", "지표표", "표", "그래프", "차트", "문서",
    "README", "기획서", "설계서", "명세서", "다이어그램", "발표 자료", "슬라이드", "데모", "시연", "영상", "Docker 이미지",
    "이미지", "컨테이너", "프로토타입", "테스트 코드", "테스트", "로그", "평가셋", "데이터셋", "서비스", "에이전트", "빌드",
]
# 교과 내용 단어에서 버리는 말: 어느 교과에나 나와 '구체적'의 근거가 되지 않는다
STOPWORDS = {
    "실습", "이해", "기초", "활용", "구현", "학습", "개념", "방법", "과제", "적용", "작성", "사용", "수행", "기본", "핵심",
    "간단한", "통해", "위한", "대한", "관련", "결과", "결과물", "제출", "단계별", "심화", "입문", "응용", "실무", "과정",
    "교과", "내용", "목표", "능력", "역량", "직접", "스스로", "다양한", "주요", "전체", "기능", "품질", "완성", "프로젝트",
}
_PARTICLES = ("으로", "에서", "이나", "하고", "와", "과", "을", "를", "이", "가", "은", "는", "로", "의", "에", "도")
_VERB_ENDINGS = ("한다", "하다", "된다", "는다", "있다", "할", "하여", "하고", "해서")
_SPLIT = re.compile(r"[\s,·/()\[\]:;+'\"‘’“”→\-]+")


def _n(text: str) -> str:
    """비교용 정규화: 소문자, 공백·가운뎃점·하이픈·밑줄 제거."""
    return re.sub(r"[\s·\-_]+", "", str(text).lower())


def _chars(text: str) -> int:
    return len(re.sub(r"\s+", "", str(text)))


def words(*texts: str) -> list[str]:
    """문장에서 내용 단어를 뽑는다 (자르기 → 조사 떼기 → 2글자 미만·일반어·동사 버리기)."""
    out: list[str] = []
    for text in texts:
        for tok in _SPLIT.split(str(text)):
            for p in _PARTICLES:
                if tok.endswith(p) and len(tok) - len(p) >= 2:
                    tok = tok[: -len(p)]
                    break
            if len(tok) < 2 or tok in STOPWORDS or tok.endswith(_VERB_ENDINGS) or tok.isdigit():
                continue
            if tok not in out:
                out.append(tok)
    return out


def subject_words(s: Subject) -> list[str]:
    return words(s.name, *s.topics, *s.objectives, *s.concepts_taught)


def _has_any(text: str, terms: list[str]) -> list[str]:
    t = _n(text)
    return [w for w in terms if _n(w) and _n(w) in t]


def artifact_words(cur: Curriculum) -> list[str]:
    return ARTIFACT_WORDS + [w for w in cur.artifact_words if w not in ARTIFACT_WORDS]


def deliverable_problems(text: str, content_words: list[str], artifacts: list[str] = ()) -> list[str]:
    """제출물 문장 하나의 문제 목록 (비면 통과). ① 길이 ② 교과 내용 연결.
    결과물 형태 단어 목록(ARTIFACT_WORDS) 검사는 뺐다 (2026-12-09 결정: 정해 둔 단어에 결과물이 끌려간다 — '노트북' 반복)."""
    # 결과물 형태 단어(모델·코드·API …)는 어디에나 붙는 말이라 '교과 내용 단어'로 세지 않는다 (요구하지는 않는다)
    generic = {_n(a) for a in (artifacts or ARTIFACT_WORDS)}
    content_words = [w for w in content_words if _n(w) not in generic]
    probs = []
    if _chars(text) < DELIVERABLE_MIN_CHARS:
        probs.append(f"너무 짧아요 ({_chars(text)}자, 공백 빼고 {DELIVERABLE_MIN_CHARS}자 이상)")
    if content_words and not _has_any(text, content_words):
        probs.append(f"교과 내용 단어가 없어요. 하나 이상 넣으세요: {', '.join(content_words[:8])}")
    return probs


def _weeks(spec: str) -> list[int] | None:
    m = re.fullmatch(r"\s*(\d+)\s*(?:[~\-]\s*(\d+))?\s*(?:주차|주)?\s*", str(spec))
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    return list(range(a, b + 1)) if 1 <= a <= b else None


def _target_terms(t) -> list[str]:
    return list(t.keywords) or words(t.text)


def check_details(cur: Curriculum, issue) -> list[dict]:
    """issue(level, code, where, message) → dict. 반환: 이슈 목록."""
    out: list[dict] = []
    subs = [s for c in cur.courses for s in c.subjects]
    arts = artifact_words(cur)
    targets = {t.id: t for t in cur.skill_targets}

    # 1. 일반 교과 제출물
    seen: dict[str, str] = {}
    for s in subs:
        if s.track == "capstone":
            continue
        if not s.deliverable.strip():
            out.append(issue("FAIL", "deliverable", s.id, f"{s.name}: 제출물이 없어요 (학생이 무엇을 만들어 내는지 deliverable에 적기)"))
            continue
        probs = deliverable_problems(s.deliverable, subject_words(s), arts)
        key = _n(s.deliverable)
        if key in seen:
            probs.append(f"{seen[key]}의 제출물과 같아요 (교과마다 다르게)")
        seen.setdefault(key, s.id)
        if probs:
            out.append(issue("FAIL", "deliverable", s.id, f"{s.name} 제출물 '{s.deliverable}': " + " / ".join(probs)))

    # 2. 팀 프로젝트 계획
    all_words = words(*[w for s in subs for w in (s.name, *s.topics, *s.objectives, *s.concepts_taught)])
    for s in subs:
        if s.track != "capstone":
            continue
        plan = s.project_plan
        if plan is None:
            out.append(issue("FAIL", "project_plan", s.id, f"{s.name}: 프로젝트 계획(마일스톤·공통 산출물·루브릭)이 없어요 (set_project_plan)"))
            continue
        out += _milestones(s, plan, arts, issue)
        out += _project_deliverables(s, plan, all_words, arts, issue)
        out += _rubric(s, plan, targets, issue)
    return out


def _milestones(s: Subject, plan, arts: list[str], issue) -> list[dict]:
    out, covered = [], []
    n_weeks = (s.week_end - s.week_start + 1) if s.week_start and s.week_end else None
    if not plan.milestones:
        return [issue("FAIL", "milestone", s.id, f"{s.name}: 마일스톤이 없어요")]
    for m in plan.milestones:
        ws = _weeks(m.weeks)
        if ws is None:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name} 마일스톤 '{m.weeks}': 주차는 '1' 또는 '2~3'처럼 프로젝트 기준 숫자로"))
            continue
        if len(ws) > MILESTONE_MAX_WEEKS:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name} 마일스톤 {m.weeks}주: 한 마일스톤은 {MILESTONE_MAX_WEEKS}주 이하로 나누기"))
        if _chars(m.goal) < MILESTONE_GOAL_MIN_CHARS:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name} 마일스톤 {m.weeks}주: 목표가 너무 짧아요 ({MILESTONE_GOAL_MIN_CHARS}자 이상)"))
        if _chars(m.output) < MILESTONE_GOAL_MIN_CHARS:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name} 마일스톤 {m.weeks}주 산출물 '{m.output}': 무엇을 내는지 구체적으로 ({MILESTONE_GOAL_MIN_CHARS}자 이상)"))
        covered += ws
    if n_weeks:
        missing = [w for w in range(1, n_weeks + 1) if w not in covered]
        extra = sorted({w for w in covered if w > n_weeks})
        dup = sorted({w for w in covered if covered.count(w) > 1})
        if missing:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name}: 프로젝트 {n_weeks}주 중 {missing}주차 마일스톤이 없어요 (빈 주 없이)"))
        if extra:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name}: 프로젝트는 {n_weeks}주인데 {extra}주차 마일스톤이 있어요"))
        if dup:
            out.append(issue("FAIL", "milestone", s.id, f"{s.name}: {dup}주차가 마일스톤 여러 개에 겹쳐요"))
    return out


def _project_deliverables(s: Subject, plan, all_words: list[str], arts: list[str], issue) -> list[dict]:
    out = []
    if len(plan.deliverables) < PROJECT_DELIVERABLES_MIN:
        out.append(issue("FAIL", "project_deliverable", s.id,
                         f"{s.name}: 공통 산출물이 {len(plan.deliverables)}개예요 ({PROJECT_DELIVERABLES_MIN}개 이상)"))
    seen = set()
    for d in plan.deliverables:
        probs = deliverable_problems(d, all_words, arts)
        if _n(d) in seen:
            probs.append("같은 산출물이 두 번 있어요")
        seen.add(_n(d))
        if probs:
            out.append(issue("FAIL", "project_deliverable", s.id, f"{s.name} 공통 산출물 '{d}': " + " / ".join(probs)))
    # 경고: 내라고 한 산출물이 채점·마일스톤 어디에도 안 나옴
    scored = " ".join([r.name + " " + r.good for r in plan.rubric] + [m.output for m in plan.milestones])
    for d in plan.deliverables:
        terms = [w for w in words(d) if w not in ("서비스",)]
        if terms and not _has_any(scored, terms):
            out.append(issue("WARN", "deliverable_unscored", s.id, f"{s.name}: 공통 산출물 '{d}'이 루브릭·마일스톤 어디에도 안 나와요 (채점되지 않음)"))
    return out


def _rubric(s: Subject, plan, targets: dict, issue) -> list[dict]:
    out, items = [], plan.rubric
    if len(items) < RUBRIC_ITEMS_MIN:
        out.append(issue("FAIL", "rubric", s.id, f"{s.name}: 루브릭 항목이 {len(items)}개예요 ({RUBRIC_ITEMS_MIN}개 이상)"))
    total = sum(r.points for r in items)
    if items and total != RUBRIC_TOTAL:
        out.append(issue("FAIL", "rubric", s.id, f"{s.name}: 루브릭 점수 합계가 {total}점이에요 ({RUBRIC_TOTAL}점)"))
    for r in items:
        if not RUBRIC_POINTS_MIN <= r.points <= RUBRIC_POINTS_MAX:
            out.append(issue("FAIL", "rubric", s.id, f"{s.name} 루브릭 '{r.name}' {r.points}점: 한 항목은 {RUBRIC_POINTS_MIN}~{RUBRIC_POINTS_MAX}점"))
        if _chars(r.good) < RUBRIC_GOOD_MIN_CHARS or _n(r.good) == _n(r.name):
            out.append(issue("FAIL", "rubric", s.id, f"{s.name} 루브릭 '{r.name}': 잘한 기준을 구체적으로 ({RUBRIC_GOOD_MIN_CHARS}자 이상, 항목 이름과 다르게)"))
    # 숙련목표 연결: 번호를 달고, 그 숙련목표의 기술 단어로 평가해야 인정
    owned = [t for t in targets.values() if s.id in t.subject_ids]
    if not owned:
        out.append(issue("FAIL", "rubric_link", s.id, f"{s.name}: 이 프로젝트가 기르는 숙련목표가 없어요 (set_skill_targets의 subject_ids에 넣기)"))
    covered = set()
    for r in items:
        linked = [targets[x] for x in r.skill_target_ids if x in targets]
        unknown = [x for x in r.skill_target_ids if x not in targets]
        if unknown:
            out.append(issue("FAIL", "rubric_link", s.id, f"{s.name} 루브릭 '{r.name}': 없는 숙련목표 {unknown}"))
        if not r.skill_target_ids:
            out.append(issue("FAIL", "rubric_link", s.id, f"{s.name} 루브릭 '{r.name}': 어느 숙련목표를 평가하는지 번호가 없어요"))
            continue
        hit = [t for t in linked if _has_any(r.name + " " + r.good, _target_terms(t))]
        covered |= {t.id for t in hit}
        for t in linked:
            if t not in hit:
                out.append(issue("FAIL", "rubric_link", s.id,
                                 f"{s.name} 루브릭 '{r.name}'을 {t.id}에 연결했지만 {t.id}의 기술 단어가 없어요: {', '.join(_target_terms(t)[:6])}"))
    for t in owned:
        if t.id not in covered:
            out.append(issue("FAIL", "rubric_link", s.id, f"{s.name}: {t.id}({t.text})를 평가하는 루브릭 항목이 없어요"))
    return out
