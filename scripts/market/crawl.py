"""채용공고를 크롤링해 서버 DB(market_postings 표)에 쌓는다. 2주에 한 번 돌린다.

크롤러는 평가 지표용으로 만든 것(scripts/eval/crawl_jumpit.py, crawl_ats.py)을 쓴다. 이 스크립트는 직무별로
검색어·판정 규칙을 넘기고, 결과를 평가용 파일 대신 DB에 넣는다.

직무 (부트캠프에 많은 5개): ai_engineer, backend, fullstack, cloud, physical_ai

    .venv/bin/python scripts/market/crawl.py --db data/app.db --job ai_engineer
    .venv/bin/python scripts/market/crawl.py --db data/app.db --job backend
    .venv/bin/python scripts/market/crawl.py --db data/app.db --job ai_engineer --only jumpit
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "eval"))
sys.path.insert(0, str(ROOT / "scripts" / "market"))

from app.market.postings import MarketPostings, career_of  # noqa: E402

SEGMENTS = ROOT / "data" / "eval" / "ai_engineer" / "company_segments.json"

# ── 생성 참고용 거르기 (2026-12-09 결정) ──
MAX_CAREER = 1   # 최소 경력이 이보다 크면(= 2년 이상) 뺀다. 부트캠프 수료생은 신입이다
# AI 엔지니어: 연구·인프라 심화 직무(제목 기준)는 부트캠프 수료생이 지원할 수준이 아니다
AI_DEEP = re.compile(r"(researcher|scientist|research div|컴파일러|compiler|inference|infrastructure|인프라|\bNPU\b|"
                     r"foundation model|파운데이션|post-?training|사후\s?학습|독파모|serving ecosystem|algorithm)", re.IGNORECASE)
# 주요 업무 문장이 아닌 줄: 팀 머리말, 기술 스택 안내, 링크, 목록 안내
NOT_TASK = re.compile(r"^\[[^\]]*\]$|🔗|https?://|이런 기술|기술 스택|tech stack|사용하고 있어요|다음 중 하나|아래 업무|"
                      r"^(주요 )?업무$|:$", re.IGNORECASE)

# 규칙으로 깔끔하게 안 나뉘는 공고는 사람이 정한다 (공고 id → 이유)
FORCE_INCLUDE = {"greenhouse-daangn-8228207003": "인턴, 에이전트용 LLM 라우터·모델 배포 — 신입 수준 실무 (제목의 '인프라'로 걸림)"}
FORCE_EXCLUDE = {"greenhouse-lgairesearch-4024293005": "인턴이지만 석사 수준 자격·언어모델 방법론 연구 — 연구직"}


# ── 직무별 점핏 검색어·판정 ──
JUMPIT_CAREERS = (0, 1)   # 신입 공고 + 최소 경력 1년 이하 공고 (2년 이상 제외 기준과 맞춤)


def _jumpit_newcomer(p: dict) -> bool:
    return bool(p.get("newcomer")) or (p.get("minCareer") or 0) <= MAX_CAREER


# 점핏 검색은 검색어를 느슨하게 맞춰서(없는 말로도 결과가 나옴) 사실상 신입·주니어 공고 전체를 훑는다.
# 그래서 검색어보다 판정 규칙이 중요하다. 검색어는 점핏 검색이 정확해질 때를 대비해 넣어 둔다.
AI_KEYWORDS = ["AI 엔지니어", "AI Engineer", "ML 엔지니어", "머신러닝", "딥러닝", "LLM", "생성형 AI",
               "AI 에이전트", "AI Agent", "AI Agent 엔지니어", "에이전트 개발", "AX", "AX 엔지니어", "RAG"]
AI_TITLE = re.compile(r"(\bAI\b|\bML\b|\bLLM|머신\s?러닝|machine\s?learning|인공지능|딥\s?러닝|deep\s?learning|생성형|"
                      r"\bRAG\b|에이전트|\bagent|\bAX\b|MLOps)", re.IGNORECASE)
AI_ROLE = re.compile(r"(엔지니어|engineer|개발|developer|builder|빌더)", re.IGNORECASE)
AI_NOT_ROLE = re.compile(r"(영업|세일즈|sales|마케팅|기획|\bPM\b|\bPO\b|디자이너|강사|튜터|라벨|가공|검수|"
                         r"시니어|senior|리드|lead\b|팀장|manager|매니저)", re.IGNORECASE)


def ai_title(title: str) -> str:
    if AI_NOT_ROLE.search(title):
        return "엔지니어 직무 아님·시니어(제목)"
    if not AI_TITLE.search(title):
        return "제목에 AI 단어 없음"
    if not AI_ROLE.search(title):
        return "제목에 직무 단어 없음"
    return ""


def ai_judge(p: dict) -> str:
    """제목에 AI 단어(에이전트·AX 포함)와 직무 단어가 있으면 점핏 직무 분류와 상관없이 넣는다.
    (AX Engineer는 '서버/백엔드', AI Backend Engineer는 'SW/솔루션'으로 분류돼 있었다)"""
    if not _jumpit_newcomer(p):
        return "경력 2년 이상"
    t = p.get("title") or ""
    if AI_NOT_ROLE.search(t):
        return "엔지니어 직무 아님·시니어(제목)"
    if not AI_TITLE.search(t):
        return "제목에 AI 단어 없음"
    if not AI_ROLE.search(t):
        return "제목에 직무 단어 없음"
    return ""


BACKEND_KEYWORDS = ["백엔드", "Backend", "백엔드 개발자", "서버 개발", "서버 개발자", "Java", "Spring", "Kotlin",
                    "Node.js", "NestJS", "Django", "FastAPI", "Go", "API 개발", "웹 개발자"]
BACKEND_WORD = re.compile(r"(백엔드|back-?end|서버|server|\bAPI\b|웹\s?개발|웹\s?서비스|java|spring|kotlin|node|nest|django|"
                          r"fastapi|\bgo\b|golang|php|ruby|풀스택|full-?stack|플랫폼|platform|개발자|engineer|엔지니어|개발)", re.IGNORECASE)
NOT_BACKEND = re.compile(r"(프론트|front|퍼블리셔|ios|안드로이드|android|임베디드|펌웨어|firmware|\bQA\b|\bDBA\b|데이터\s?엔지니어|"
                         r"devops|\bSRE\b|보안|security|영업|세일즈|마케팅|기획자|\bPM\b|\bPO\b|디자이너|강사|튜터)", re.IGNORECASE)
SENIOR = re.compile(r"(시니어|senior|\bsr\.?\b|리드|lead\b|팀장|manager|매니저|head of|principal|staff\b|director|디렉터|"
                    r"\b[2-9]\s*[~\-]\s*\d+\s*년|\b[2-9]\s*년\s*(이상|↑)|\b1\d\s*년)", re.IGNORECASE)   # 제목의 '(4~8년)', '3년 이상'
# 같은 단어(backend, server)를 쓰는 하드웨어·반도체·보안 직무
HW_OR_SEC = re.compile(r"(physical design|\bRTL\b|반도체|\bchip|\bSoC\b|BIOS|\bBMC\b|firmware|펌웨어|compatibility|"
                       r"취약점|진단|보안|security|모의해킹)", re.IGNORECASE)


def backend_judge(p: dict) -> str:
    """점핏 검색 결과 하나 → '' (포함) 또는 제외 이유."""
    if not _jumpit_newcomer(p):
        return "신입 아님"
    if "서버/백엔드 개발자" not in (p.get("jobCategory") or ""):
        return f"직무 분류 아님({p.get('jobCategory') or '-'})"
    t = p.get("title") or ""
    if SENIOR.search(t):
        return "시니어·리드(제목)"
    if NOT_BACKEND.search(t) and not re.search(r"(백엔드|back-?end|서버|server|풀스택|full-?stack)", t, re.I):
        return "백엔드 아닌 직무(제목)"
    if not BACKEND_WORD.search(t):
        return "개발 직무 아님(제목)"
    # 점핏은 한 공고에 직무 분류를 여러 개 붙인다 ('광학 설계' 공고에도 '서버/백엔드'가 붙음) → 제목에도 백엔드 단어가 있어야 한다
    return backend_title(t)


def backend_title(title: str) -> str:
    """회사 채용 페이지 공고 제목 → '' (백엔드) 또는 제외 이유. 직무 분류가 없어서 제목에 백엔드 단어가 꼭 있어야 한다."""
    if SENIOR.search(title):
        return "시니어·리드(제목)"
    if HW_OR_SEC.search(title):
        return "하드웨어·보안 직무(제목)"
    if not re.search(r"(백엔드|back-?end|서버\s?개발|server[\s\-]?(side|develop|engineer)|\bAPI\b|풀스택|full-?stack|java|spring|"
                     r"kotlin|node|golang|\bgo\b|django|플랫폼 개발)", title, re.I):
        return "제목에 백엔드 단어 없음"
    if NOT_BACKEND.search(title) and not re.search(r"(백엔드|back-?end|서버|server|풀스택|full-?stack)", title, re.I):
        return "백엔드 아닌 직무(제목)"
    return ""


# ── 풀스택·클라우드·피지컬 AI (2026-12-10) ──
def _title_judge(word: re.Pattern, not_word: re.Pattern | None = None):
    """제목 규칙 하나로 판정하는 함수를 만든다 (회사 채용 페이지·점핏 공통)."""
    def judge(title: str) -> str:
        if SENIOR.search(title):
            return "시니어·리드(제목)"
        if not_word and not_word.search(title):
            return "다른 직무(제목)"
        if not word.search(title):
            return "제목에 직무 단어 없음"
        return ""
    return judge


FULLSTACK_TITLE = _title_judge(re.compile(r"(풀\s?스택|full[\s\-]?stack)", re.I), HW_OR_SEC)
CLOUD_TITLE = _title_judge(
    re.compile(r"(클라우드|cloud|devops|데브옵스|\bSRE\b|site reliability|인프라|infra|platform engineer|플랫폼 엔지니어|"
               r"kubernetes|쿠버네티스|\bAWS\b|MLOps)", re.I),
    re.compile(r"(physical design|\bRTL\b|반도체|firmware|펌웨어|영업|세일즈|sales|기획|디자이너|강사|모의해킹|취약점|"
               r"admin|assistant|어시스턴트|\bIT engineer|헬프\s?데스크|helpdesk|보안|security)", re.I))
PHYSICAL_TITLE = _title_judge(
    re.compile(r"(로봇|robot|physical\s?ai|피지컬|자율\s?주행|autonomous|\bROS\b|SLAM|perception|manipulation|\bVLA\b|"
               r"embodied|드론|drone|모빌리티)", re.I),
    re.compile(r"(영업|세일즈|sales|기획|디자이너|강사|research|scientist|연구원|조립|생산|assembly|단기 계약)", re.I))


def _jumpit_title(title_judge):
    def judge(p: dict) -> str:
        if not _jumpit_newcomer(p):
            return "경력 2년 이상"
        return title_judge(p.get("title") or "")
    return judge


# 사람인 API: (검색어, 제목 판정, 사람인 직무명 정규식). 제목이 판정을 통과하거나, 사람인 직무명이 맞고 제목이 시니어·하드웨어가 아니면 넣는다
SARAMIN = {
    "ai_engineer": (["AI", "인공지능", "머신러닝", "딥러닝", "LLM", "AI 에이전트", "생성형"], ai_title,
                    re.compile(r"(인공지능|AI|머신러닝|딥러닝)", re.I)),
    "backend": (["백엔드", "서버 개발", "Java", "Spring", "Node.js", "Python 백엔드"], backend_title,
                re.compile(r"(백엔드|서버개발|서버 개발)")),
    "fullstack": (["풀스택", "웹 개발"], FULLSTACK_TITLE, re.compile(r"풀스택")),
    "cloud": (["클라우드", "DevOps", "SRE", "인프라 엔지니어", "AWS"], CLOUD_TITLE,
              re.compile(r"(클라우드|DevOps|SRE|인프라|시스템엔지니어)", re.I)),
    "physical_ai": (["로봇", "자율주행", "ROS", "피지컬 AI"], PHYSICAL_TITLE, re.compile(r"(로봇|자율주행)")),
}


def saramin_rows(job: str) -> list[dict]:
    from app.market.saramin import fetch

    keywords, title_judge, job_name = SARAMIN[job]
    keep = []
    for r in fetch(keywords):
        t = r["title"]
        by_name = any(job_name.search(n) for n in r["job_names"]) and not (SENIOR.search(t) or HW_OR_SEC.search(t))
        if not title_judge(t) or by_name:
            keep.append(r)
    print(f"사람인: 직무 판정 통과 {len(keep)}건")
    return keep


JOBS = {
    "ai_engineer": {"jumpit": {"keywords": AI_KEYWORDS, "judge": ai_judge}, "ats": True, "deep": AI_DEEP},
    "backend": {"jumpit": {"keywords": BACKEND_KEYWORDS, "judge": backend_judge},
                "ats": {"companies": "it", "target": backend_title}, "deep": None},
    "fullstack": {"jumpit": {"keywords": ["풀스택", "Full Stack", "풀스택 개발자", "웹 개발자"], "judge": _jumpit_title(FULLSTACK_TITLE)},
                  "ats": {"companies": "it", "target": FULLSTACK_TITLE}, "deep": None},
    "cloud": {"jumpit": {"keywords": ["클라우드", "Cloud", "DevOps", "SRE", "인프라", "AWS", "Kubernetes"],
                         "judge": _jumpit_title(CLOUD_TITLE)},
              "ats": {"companies": "it", "target": CLOUD_TITLE}, "deep": None},
    "physical_ai": {"jumpit": {"keywords": ["로봇", "Robot", "피지컬 AI", "자율주행", "ROS", "SLAM"],
                               "judge": _jumpit_title(PHYSICAL_TITLE)},
                    "ats": {"companies": "it", "target": PHYSICAL_TITLE}, "deep": None},
}


def min_years(r: dict) -> int | None:
    years = [int(m) for m in re.findall(r"(\d+)\s*년\s*이상", r.get("career_text") or "")]
    if r.get("min_career") is not None:
        years.append(int(r["min_career"]))
    if (r.get("career") or {}).get("min_years") is not None:      # 사람인 API: career는 이미 {"level", "min_years"}
        years.append(int(r["career"]["min_years"]))
    return max(years) if years else None


def why_excluded(r: dict, deep: re.Pattern | None = AI_DEEP) -> str:
    if r["id"] in FORCE_INCLUDE:
        return ""
    if r["id"] in FORCE_EXCLUDE:
        return "직접 제외"
    y = min_years(r)
    if y is not None and y > MAX_CAREER:
        return f"경력 {y}년 이상"
    if deep and deep.search(r.get("title") or ""):
        return "연구·인프라 심화 직무"
    return ""


def clean_tasks(lines: list[str]) -> list[str]:
    return [ln for ln in lines if len(ln) >= 6 and not NOT_TASK.search(ln.strip())]


def jumpit_rows(keywords: list[str] | None = None, judge=None) -> list[dict]:
    import crawl_jumpit

    rows, _excluded = crawl_jumpit.collect(keywords, judge, JUMPIT_CAREERS)
    segs = json.loads(SEGMENTS.read_text(encoding="utf-8")).get("companies", {}) if SEGMENTS.exists() else {}
    # 회사 구분표는 AI 회사만 있다. 모르는 회사는 비워 둔다
    return [{**r, "segment": (segs.get(r.get("company") or "") or {}).get("segment", ""),
             "career_text": "신입" if r.get("newcomer") else (f"경력 {r['min_career']}년 이상" if r.get("min_career") else ""),
             "responsibilities": r.get("responsibility", [])} for r in rows]


def ats_rows(companies: str | None = None, target=None) -> list[dict]:
    """companies: None = AI 회사 목록(평가용 크롤러에 있음), 'it' = IT 회사 목록(scripts/market/companies.py)."""
    import crawl_ats

    comp = None
    if companies == "it":
        from companies import IT_COMPANIES
        comp = IT_COMPANIES
    rows, _excluded, report, _hit = crawl_ats.collect(companies=comp, target=target)
    missing = [r for r in report if "페이지 없음" in r]
    if missing:
        print("페이지를 못 읽은 회사:\n  " + "\n  ".join(missing))
    return [{**r, "responsibilities": r.get("responsibility", [])} for r in rows.values()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--job", default="ai_engineer", choices=sorted(JOBS))
    ap.add_argument("--only", choices=["jumpit", "ats", "saramin"])
    ap.add_argument("--no-skills", action="store_true", help="AI 기술 뽑기를 건너뛴다")
    ap.add_argument("--skills-only", action="store_true", help="크롤링 없이 기술 뽑기만")
    a = ap.parse_args()
    cfg = JOBS[a.job]
    sources = [("jumpit", "점핏", lambda: jumpit_rows(**cfg["jumpit"]))]
    if cfg["ats"]:
        opts = cfg["ats"] if isinstance(cfg["ats"], dict) else {}
        sources.append(("ats", "회사 채용 페이지", lambda: ats_rows(**opts)))
    if os.environ.get("SARAMIN_API_KEY"):
        sources.append(("saramin", "사람인 API", lambda: saramin_rows(a.job)))
    else:
        print("사람인 API: SARAMIN_API_KEY가 없어 건너뜀 (승인 후 /etc/uca.env에 넣으면 같이 돈다)")
    store = MarketPostings(a.db)
    total_new = total_old = 0
    dropped: list[str] = []
    for key, name, fn in sources:
        if a.skills_only or (a.only and key != a.only):
            continue
        print(f"\n== {name} ==", flush=True)
        try:
            rows = fn()
        except Exception as e:  # noqa: BLE001 — 한 출처가 실패해도 다른 출처는 넣는다
            print(f"{name} 크롤링 실패: {e}", file=sys.stderr)
            continue
        keep = []
        for r in rows:
            why = why_excluded(r, cfg["deep"])
            if why:
                dropped.append(f"{why} | {r.get('company')} | {r.get('title')}")
            else:
                keep.append({**r, "responsibilities": clean_tasks(r.get("responsibilities") or []),
                             "career": career_of(r.get("career_text"), r.get("newcomer"), r.get("min_career"))})
        print(f"{name}: {len(rows)}건 중 {len(rows) - len(keep)}건 제외 (경력·심화 직무)")
        new, old = store.upsert(a.job, keep)
        total_new, total_old = total_new + new, total_old + old
        print(f"{name}: {len(keep)}건 → 새 공고 {new}건, 이미 있던 공고 {old}건", flush=True)
    if dropped:
        print("\n제외한 공고:\n  " + "\n  ".join(sorted(dropped)))
    print(f"\n합계: 새 공고 {total_new}건, 이미 있던 공고 {total_old}건")
    if not a.no_skills:
        from app.llm import ClaudeCLIProvider, Ledger
        from app.market.skills import extract

        print("\n== 기술 뽑기 (AI) ==", flush=True)
        r = extract(store, a.job, ClaudeCLIProvider(ledger=Ledger(a.db), effort="low"))
        print(f"기술 뽑기: {r['done']}건 완료, {r['failed']}건 실패 (실패분은 다음 실행 때 다시)")
    print("DB 현황:", json.dumps(store.summary(a.job), ensure_ascii=False))


if __name__ == "__main__":
    main()
