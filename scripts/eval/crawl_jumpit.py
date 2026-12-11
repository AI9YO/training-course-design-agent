"""점핏 신입 AI·ML 엔지니어 공고 수집 (평가 지표용 원자료).

- 출처: 점핏 공개 공고 페이지가 쓰는 API (robots.txt에서 /position 허용). 로그인·개인정보 없음.
- 요청 간격 1초 이상, 공고 상세는 한 번씩만 가져온다.
- 결과: data/eval/ai_engineer/postings_raw.jsonl (원문 그대로), candidates_excluded.jsonl (제외된 후보와 이유)

    python scripts/eval/crawl_jumpit.py
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

API = "https://jumpit-api.saramin.co.kr/api"
UA = "Mozilla/5.0 (curriculum-eval research; low-rate)"
OUT = Path(__file__).resolve().parents[2] / "data" / "eval" / "ai_engineer"
KEYWORDS = ["AI 엔지니어", "AI Engineer", "ML 엔지니어", "ML Engineer", "머신러닝 엔지니어",
            "Machine Learning Engineer", "인공지능 엔지니어", "AI 개발자", "머신러닝",
            "LLM", "LLM 엔지니어", "MLOps", "딥러닝", "AI 서비스", "컴퓨터 비전", "NLP", "생성형 AI", "AI 모델"]
DELAY = 1.2
MAX_PAGES = 20

AI_WORD = re.compile(r"(\bAI\b|\bML\b|머신\s?러닝|machine\s?learning|인공지능|딥\s?러닝|deep\s?learning|AI/ML|\bLLM\b)", re.IGNORECASE)
ROLE_WORD = re.compile(r"(엔지니어|engineer|개발자|developer|개발)", re.IGNORECASE)
NOT_ROLE = re.compile(r"(영업|세일즈|sales|마케팅|기획자|PM\b|디자이너|강사|튜터|데이터\s?라벨)", re.IGNORECASE)


def get(path: str, **params) -> dict:
    url = f"{API}/{path}" + (("?" + urllib.parse.urlencode(params)) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    time.sleep(DELAY)
    return data["result"]


def search(keywords: list[str] | None = None, careers: tuple[int, ...] = (0,)) -> dict[int, dict]:
    """careers: 점핏 career 값 — N이면 '경력 N년인 사람이 지원할 수 있는 공고' (0 = 신입만)."""
    found: dict[int, dict] = {}
    for kw, career in [(k, c) for k in keywords or KEYWORDS for c in careers]:
        for page in range(1, MAX_PAGES + 1):
            r = get("positions", keyword=kw, career=career, page=page)
            ps = r.get("positions") or []
            for p in ps:
                # 검색 결과는 검색어에 강조 태그를 붙여 준다 ('서버/<span>백엔드</span> 개발자') → 지워야 분류 비교가 된다
                p = {**p, **{k: re.sub(r"<[^>]+>", "", p.get(k) or "") for k in ("title", "jobCategory", "companyName")}}
                found.setdefault(p["id"], {**p, "_keywords": []})["_keywords"].append(kw)
            if len(ps) == 0 or page * len(ps) >= r.get("totalCount", 0):
                break
        print(f"  '{kw}': 누적 {len(found)}건")
    return found


def classify(p: dict) -> str:
    """'' = 포함, 그 외 = 제외 이유."""
    if not (p.get("newcomer") or (p.get("minCareer") in (0, None))):
        return "신입 아님"
    if "인공지능/머신러닝" not in (p.get("jobCategory") or ""):
        return f"직무 분류 아님({p.get('jobCategory') or '-'})"
    t = p.get("title") or ""
    if NOT_ROLE.search(t):
        return "엔지니어 직무 아님(제목)"
    if not (AI_WORD.search(t) and ROLE_WORD.search(t)):
        return "제목이 AI·ML 엔지니어 아님"
    return ""


def lines(text: str | None) -> list[str]:
    out = []
    for ln in re.split(r"[\n\r]+", text or ""):
        ln = re.sub(r"^(?:[\s•·\-\*▪■□◦●○※>✔✓]|\d{1,2}[\.\)](?!\d))+", "", ln).strip()   # '2D'의 2는 남긴다
        if ln:
            out.append(re.sub(r"\s+", " ", ln))
    return out


def collect(keywords: list[str] | None = None, judge=None, careers: tuple[int, ...] = (0,)) -> tuple[list[dict], list[tuple[dict, str]]]:
    """지금 열려 있는 신입 공고를 모은다. 기본은 AI·ML (검색어 KEYWORDS, 판정 classify).
    다른 직무는 keywords와 judge(공고 → '' 또는 제외 이유)를 넘긴다. 반환: (포함 공고, [(제외 후보, 이유)]) — 파일에 쓰지 않는다."""
    print("1) 신입 공고 검색")
    found = search(keywords, careers)
    keep, excluded = [], []
    for p in found.values():
        why = (judge or classify)(p)
        (excluded if why else keep).append((p, why))
    print(f"2) 후보 {len(found)}건 → 포함 {len(keep)}건, 제외 {len(excluded)}건. 상세 수집")
    today = date.today().isoformat()
    rows = []
    for p, _ in keep:
        d = get(f"position/{p['id']}")
        rows.append({
            "id": f"jumpit-{p['id']}", "source": "jumpit", "url": f"https://jumpit.saramin.co.kr/position/{p['id']}",
            "collected": today, "company": d.get("companyName"), "title": d.get("title"),
            "job_category": p.get("jobCategory"), "newcomer": d.get("newcomer"),
            "min_career": d.get("minCareer"), "max_career": d.get("maxCareer"), "closed_at": d.get("closedAt"),
            "tech_stack_tags": [s["stack"] for s in d.get("techStacks") or []],
            "responsibility": lines(d.get("responsibility")),
            "qualifications": lines(d.get("qualifications")),
            "preferred": lines(d.get("preferredRequirements")),
            "matched_keywords": p["_keywords"],
        })
    return rows, excluded


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows, excluded = collect()
    # 이전에 모은 공고는 마감돼도 남긴다 (같은 id면 새로 받은 내용으로 바꿈)
    old = {}
    if (OUT / "postings_raw.jsonl").exists():
        for ln in (OUT / "postings_raw.jsonl").read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln); old[r["id"]] = r
    new_ids = {r["id"] for r in rows} - set(old)
    old.update({r["id"]: r for r in rows})
    rows = list(old.values())
    with (OUT / "postings_raw.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (OUT / "candidates_excluded.jsonl").open("w", encoding="utf-8") as f:
        for p, why in excluded:
            f.write(json.dumps({"id": p["id"], "title": p.get("title"), "company": p.get("companyName"),
                                "job_category": p.get("jobCategory"), "min_career": p.get("minCareer"),
                                "reason": why}, ensure_ascii=False) + "\n")
    print(f"3) 저장: {OUT / 'postings_raw.jsonl'} (전체 {len(rows)}건, 새로 추가 {len(new_ids)}건)")


if __name__ == "__main__":
    main()
