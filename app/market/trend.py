"""생성 에이전트가 참고할 채용 시장 요약 (get_market_trend 도구가 보여 준다).

결정 (2026-12-09~10):
- 참고 자료일 뿐 '무조건 넣을 기술'이 아니다. 무엇을 넣을지는 생성 에이전트가 판단하고 이유를 계획에 적는다.
- 이번 달 1일 이전에 처음 본(사람인은 게시일) 공고만 쓴다. 이번 달 공고는 직무 적합도 채점용으로 남긴다.
- 최근 6개월. 한 회사는 최대 3건만 센다 (한 회사가 비율을 끌고 가지 않게).
- 표본이 적으면(100건 미만) %가 아니라 'n건 중 k건'으로 보여 주고, 경향으로만 보라고 적는다.
- 하는 일은 문장 그대로, 여러 회사에서 고르게, 회사 이름 없이.
"""

from __future__ import annotations

import os
from collections import Counter, defaultdict
from datetime import date

from app.market.postings import MarketPostings

MONTHS = 6
PER_COMPANY = 3
MIN_FOR_PERCENT = 100      # 이 미만이면 비율 대신 건수로
TOP_SKILLS = 25
TASK_SAMPLES = 25
DECISION_TOP = 8           # 지원 자격·우대사항 기술 상위 몇 개에 '반영/일부 반영/반영 안 함'을 꼭 정하게 할지
PREFERRED_SAMPLES = 10

# 서비스 직무(data/domains의 id) → 수집 직무. game_dev는 아직 수집하지 않는다
DOMAIN_JOB = {"ai_engineer": "ai_engineer", "physical_ai": "physical_ai", "backend": "backend",
              "fullstack": "fullstack", "cloud": "cloud"}


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _months_back(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    return date(y, m + 1, 1)


def window(today: date | None = None, include_current: bool = False) -> tuple[str, str]:
    """[시작, 끝). 끝 = 이번 달 1일 (include_current면 내일까지 — 시험용, 채점용 공고와 겹친다)."""
    today = today or date.today()
    end = date.fromordinal(today.toordinal() + 1) if include_current else _month_start(today)
    return _months_back(_month_start(today), MONTHS).isoformat(), end.isoformat()


def _capped(rows: list[dict]) -> list[dict]:
    seen: dict[str, int] = defaultdict(int)
    out = []
    for r in sorted(rows, key=lambda r: (r["first_seen"], r["id"]), reverse=True):   # 회사마다 최근 공고부터
        key = r["company"] or r["id"]
        if seen[key] < PER_COMPANY:
            seen[key] += 1
            out.append(r)
    return out


def _count(rows: list[dict], field: str) -> Counter:
    c: Counter = Counter()
    for r in rows:
        c.update({s for item in r[field] for s in item.get("skills", [])})   # 한 공고에서 한 번만
    return c


def _show(c: Counter, n: int) -> list[str]:
    if n >= MIN_FOR_PERCENT:
        return [f"{k} {v / n:.0%}" for k, v in c.most_common(TOP_SKILLS)]
    return [f"{k} {v}/{n}건" for k, v in c.most_common(TOP_SKILLS)]


def _spread(rows: list[dict], pick, limit: int) -> list[str]:
    """회사마다 돌아가며 한 문장씩 (한 회사 문장이 몰리지 않게). 회사 이름은 넣지 않는다."""
    by_co: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_co[r["company"] or r["id"]].extend(x for x in pick(r) if 10 <= len(x) <= 160)
    out: list[str] = []
    while len(out) < limit and any(by_co.values()):
        for co in sorted(by_co):
            if by_co[co] and len(out) < limit:
                s = by_co[co].pop(0)
                if s not in out:
                    out.append(s)
    return out


def _name(shown: str) -> str:
    """'Python 15/32건' · 'Python 41%' → 'Python'."""
    return shown.rsplit(" ", 1)[0]


def market_trend(db_path: str, domain_id: str, today: date | None = None, include_current: bool | None = None) -> dict:
    """도구가 그대로 돌려줄 요약. 쓸 공고가 없으면 available=False와 이유."""
    job = DOMAIN_JOB.get(domain_id)
    if not job:
        return {"available": False, "message": f"'{domain_id}' 직무는 채용 시장 데이터를 아직 모으지 않아요"}
    if include_current is None:
        include_current = os.environ.get("UCA_MARKET_INCLUDE_CURRENT") == "1"
    start, end = window(today, include_current)
    try:
        rows = MarketPostings(db_path).between(job, start, end)
    except Exception as e:  # noqa: BLE001 — 시장 데이터가 없어도 생성은 계속한다
        return {"available": False, "message": f"채용 시장 데이터를 읽지 못했어요: {e}"}
    if not rows:
        return {"available": False, "message": f"{start} ~ {end} 사이에 모은 공고가 없어요 (이번 달 공고는 채점용이라 빼요)"}
    used = _capped(rows)
    sentence_rows = [r for r in used if r["qualifications"] or r["preferred"]]
    tag_rows = [r for r in used if r["tags"] and not (r["qualifications"] or r["preferred"])]
    n_sent, n_tag = len(sentence_rows), len(tag_rows)
    companies = len({r["company"] for r in used if r["company"]})
    small = len(used) < MIN_FOR_PERCENT or companies < 30
    out = {
        "available": True,
        "job": job, "period": f"{start} ~ {end}", "postings": len(used), "companies": companies,
        "how_to_use": "무조건 넣을 기술 목록이 아니다. 다만 decision_items는 하나도 빠짐없이 decide_trends로 '반영 / 일부 반영 / 반영 안 함'을 "
                      "정하고 이유를 적는다. 반영하면 어느 교과에 어떤 말로 넣었는지 적는다(코드가 확인한다). 과정 목표·대상 학생·시간에 맞게 판단한다. "
                      "지원 자격은 '기본기', 우대사항은 '차이를 만드는 기술'로 본다. 실무에서 하는 일(common_tasks)은 교과 실습과 팀 프로젝트를 잡을 때 출발점으로 쓴다.",
        "qualification_skills": _show(_count(sentence_rows, "qualifications"), n_sent) if n_sent else [],
        "preferred_skills": _show(_count(sentence_rows, "preferred"), n_sent) if n_sent else [],
        "common_tasks": _spread(used, lambda r: r["responsibilities"], TASK_SAMPLES),
        "preferred_examples": _spread(sentence_rows, lambda r: [x["text"] for x in r["preferred"] if x.get("skills")],
                                      PREFERRED_SAMPLES),
    }
    q_names = [_name(x) for x in out["qualification_skills"][:DECISION_TOP]]
    p_names = [_name(x) for x in out["preferred_skills"][:DECISION_TOP]]
    out["decision_items"] = list(dict.fromkeys(q_names + p_names))
    if n_tag:
        tags: Counter = Counter()
        for r in tag_rows:
            tags.update(set(r["tags"]))
        out["posting_tags"] = _show(tags, n_tag)     # 사람인 API 공고: 회사가 붙인 키워드 태그
    if small:
        out["caution"] = (f"표본이 적어요 (공고 {len(used)}건 · 회사 {companies}곳). 비율은 대략적인 경향으로만 보고, "
                          "이 목록에 없다고 중요하지 않은 기술이라고 판단하지 마세요.")
    return out
