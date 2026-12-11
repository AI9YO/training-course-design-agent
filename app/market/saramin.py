"""사람인 채용공고 API (https://oapi.saramin.co.kr/guide/job-search) → market_postings.

- 공식 API라 약관 문제가 없다. 키(access-key)는 서버 /etc/uca.env의 SARAMIN_API_KEY에만 둔다.
- 하루 500회, 한 번에 최대 110건. 공고 본문(자격·우대 문장)은 주지 않는다 → 회사가 붙인 키워드 태그(tags)만 저장한다.
- 게시일(posting-timestamp)을 first_seen으로 쓴다: 처음 받는 날에도 지난 6개월 공고를 날짜대로 나눌 수 있다.
- 상위 직무 2(IT개발·데이터)로 받고, 우리 직무(백엔드 등)는 제목·직무명으로 나눈다 (scripts/market/crawl.py의 판정 규칙).
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

API = "https://oapi.saramin.co.kr/job-search"
IT_MID = "2"            # 상위 직무: IT개발·데이터
PAGE = 110              # 한 번에 받을 수 있는 최대 건수
DELAY = 0.5
KST = timezone(timedelta(hours=9))


class SaraminError(RuntimeError):
    pass


def _get(params: dict, key: str) -> dict:
    url = API + "?" + urllib.parse.urlencode({"access-key": key, **params})
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    time.sleep(DELAY)
    if "result" in data and "jobs" not in data:   # 오류 응답: {"result": {"code": 2, "message": ...}}
        raise SaraminError(f"사람인 API 오류 {data['result'].get('code')}: {data['result'].get('message')}")
    return data


def _names(v) -> list[str]:
    """'게임개발,기술지원' 또는 {"name": ...} → 이름 목록."""
    if isinstance(v, dict):
        v = v.get("name") or ""
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def career_from(level: dict) -> dict:
    """experience-level {code: 1 신입 | 2 경력 | 3 신입/경력 | 0 무관, min, max} → {"level", "min_years"}."""
    code, lo = int(level.get("code") or 0), level.get("min")
    lo = int(lo) if str(lo or "").isdigit() else None
    if code == 0:
        return {"level": "any", "min_years": 0}
    if code in (1, 3) or lo == 0:
        return {"level": "newcomer", "min_years": 0}
    return {"level": "junior" if lo == 1 else "experienced", "min_years": lo}


def to_row(job: dict) -> dict:
    pos = job.get("position") or {}
    ts = int(job.get("posting-timestamp") or 0)
    posted = datetime.fromtimestamp(ts, KST).date().isoformat() if ts else date.today().isoformat()
    tags = _names(job.get("keyword")) + _names(pos.get("job-code"))
    return {
        "id": f"saramin-{job['id']}", "source": "saramin", "url": job.get("url") or "",
        "company": ((job.get("company") or {}).get("detail") or {}).get("name") or "",
        "segment": "", "title": (pos.get("title") or "").strip(),
        "career": career_from(pos.get("experience-level") or {}),
        "job_names": _names(pos.get("job-code")), "first_seen": posted,
        "tags": list(dict.fromkeys(tags)), "responsibilities": [], "qualifications": [], "preferred": [],
    }


def fetch(keywords: list[str], days: int = 180, max_calls: int = 60, key: str | None = None, log=print) -> list[dict]:
    """IT개발·데이터 공고 중 검색어에 걸리는 지난 days일 게시 공고. 호출 수는 max_calls 이하 (하루 한도 500)."""
    key = key or os.environ.get("SARAMIN_API_KEY", "")
    if not key:
        raise SaraminError("SARAMIN_API_KEY가 없어요 (/etc/uca.env에 넣고 앱을 다시 켜세요)")
    since = (date.today() - timedelta(days=days)).isoformat() + " 00:00:00"
    rows: dict[str, dict] = {}
    calls = 0
    for kw in keywords:
        start = 0
        while calls < max_calls:
            data = _get({"job_mid_cd": IT_MID, "keywords": kw, "published_min": since, "count": PAGE, "start": start,
                         "sort": "pd"}, key)
            calls += 1
            jobs = (data.get("jobs") or {}).get("job") or []
            for j in jobs:
                r = to_row(j)
                rows.setdefault(r["id"], r)
            total = int((data.get("jobs") or {}).get("total") or 0)
            start += 1
            if not jobs or start * PAGE >= total:
                break
        log(f"  '{kw}': 누적 {len(rows)}건 (호출 {calls}회)")
    return list(rows.values())
