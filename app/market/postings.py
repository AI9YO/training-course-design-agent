"""채용공고 저장소 (app.db의 market_postings 표).

- 2주마다 크롤링한 공고를 쌓는다. 같은 공고는 (직무, id)로 한 줄: 내용은 새로 받은 것으로 바꾸고 first_seen은 처음 본 날 그대로.
  풀스택 공고처럼 한 공고가 두 직무에 들어갈 수 있다.
- first_seen으로 기간을 나눈다: 생성 에이전트 참고용은 최근 6개월(오늘까지). 직무 적합도 채점은 이 표가 아니라 data/eval/<직무>/weights.json을 쓴다.
  채용돼도 공고를 안 내리는 회사가 많아서 '마지막 본 날'은 두지 않는다.
- 지원 자격·우대사항은 문장마다 AI가 뽑은 기술을 붙인다: [{"text": 문장, "skills": ["Java", "Spring"]}]
- 개인정보는 없다: 공고 제목·경력 구분·주요 업무·지원 자격·우대사항 문장만.

한 공고의 모양 (as_json):
{"id", "source", "url", "first_seen", "company", "segment", "job", "title",
 "career": {"level": newcomer|any|junior|unknown, "min_years"},
 "responsibilities": [문장], "qualifications": [{"text", "skills"}], "preferred": [{"text", "skills"}]}
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_postings (
    id TEXT NOT NULL,                     -- 출처-공고번호 (예: jumpit-55424538)
    job TEXT NOT NULL,                    -- 직무: ai_engineer | backend | fullstack | physical_ai | cloud
    source TEXT NOT NULL,                 -- jumpit | greeting | ninehire | greenhouse
    url TEXT NOT NULL DEFAULT '',
    company TEXT NOT NULL DEFAULT '',
    segment TEXT NOT NULL DEFAULT '',     -- large(대기업) | sme(중소·스타트업) | '' (모름)
    title TEXT NOT NULL DEFAULT '',
    career TEXT NOT NULL DEFAULT '{}',    -- {"level": ..., "min_years": ...}
    responsibilities TEXT NOT NULL DEFAULT '[]',   -- 하는 일 [문장]
    qualifications TEXT NOT NULL DEFAULT '[]',     -- 지원 자격 [{"text", "skills"}]
    preferred TEXT NOT NULL DEFAULT '[]',          -- 우대사항 [{"text", "skills"}]
    tags TEXT NOT NULL DEFAULT '[]',               -- 회사가 붙인 키워드 태그 (사람인 API: 본문 대신 이것만 온다)
    first_seen TEXT NOT NULL,             -- 처음 본 날 (YYYY-MM-DD). 사람인은 게시일
    skills_at TEXT,                       -- 기술을 뽑은 날. 자격·우대 문장이 바뀌면 비워서 다시 뽑는다
    PRIMARY KEY (job, id)
);
CREATE INDEX IF NOT EXISTS market_postings_job_seen ON market_postings(job, first_seen);
"""

JSON_FIELDS = {"career": dict, "responsibilities": list, "qualifications": list, "preferred": list, "tags": list}
SENTENCE_FIELDS = ("qualifications", "preferred")


def _sentences(lines: list) -> list[dict]:
    """문장 목록 → [{"text", "skills": []}] (이미 그 모양이면 그대로)."""
    return [x if isinstance(x, dict) else {"text": str(x), "skills": []} for x in lines or []]


def _texts(items: list[dict]) -> list[str]:
    return [x["text"] for x in items]


class MarketPostings:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self._conn() as c:
            cols = {r["name"] for r in c.execute("PRAGMA table_info(market_postings)")}
            if cols and "career" not in cols:   # 첫 시험판 표 → 새 모양으로 옮긴다 (기술은 다시 뽑는다)
                old = [dict(r) for r in c.execute("SELECT * FROM market_postings")]
                c.execute("DROP TABLE market_postings")
                c.execute("DROP INDEX IF EXISTS market_postings_job_seen")
                c.executescript(SCHEMA)
                for r in old:
                    self._insert(c, r["job"], {
                        **r, "career": career_of(r.get("career_text"), r.get("newcomer"), r.get("min_career")),
                        **{k: json.loads(r.get(k) or "[]") for k in ("responsibilities", *SENTENCE_FIELDS)}}, r["first_seen"])
            c.executescript(SCHEMA)
            if "tags" not in {r["name"] for r in c.execute("PRAGMA table_info(market_postings)")}:
                c.execute("ALTER TABLE market_postings ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    @staticmethod
    def _values(job: str, r: dict) -> dict:
        return {"id": r["id"], "job": job, "source": r.get("source", ""), "url": r.get("url") or "",
                "company": r.get("company") or "", "segment": r.get("segment") or "", "title": r.get("title") or "",
                "career": json.dumps(r.get("career") or {}, ensure_ascii=False),
                "responsibilities": json.dumps(list(r.get("responsibilities") or []), ensure_ascii=False),
                "tags": json.dumps(list(r.get("tags") or []), ensure_ascii=False),
                **{k: json.dumps(_sentences(r.get(k)), ensure_ascii=False) for k in SENTENCE_FIELDS}}

    def _insert(self, c: sqlite3.Connection, job: str, r: dict, first_seen: str) -> None:
        vals = {**self._values(job, r), "first_seen": first_seen}
        if not (r.get("qualifications") or r.get("preferred")):
            vals["skills_at"] = first_seen     # 뽑을 문장이 없다 (사람인 API 공고) → AI 기술 뽑기에서 뺀다
        c.execute(f"INSERT INTO market_postings ({', '.join(vals)}) VALUES ({', '.join(':' + k for k in vals)})", vals)

    def upsert(self, job: str, rows: Iterable[dict], today: str | None = None) -> tuple[int, int]:
        """공고를 넣는다 (자격·우대는 문장 목록으로 받는다). 반환: (새 공고 수, 이미 있던 공고 수).
        이미 있던 공고는 내용을 바꾸되, 자격·우대 문장이 그대로면 뽑아 둔 기술을 남긴다."""
        today = today or date.today().isoformat()
        new = old = 0
        with self._conn() as c:
            for r in rows:
                prev = c.execute("SELECT qualifications, preferred FROM market_postings WHERE job = ? AND id = ?",
                                 (job, r["id"])).fetchone()
                if not prev:
                    self._insert(c, job, r, r.get("first_seen") or today)   # 게시일을 아는 출처(사람인)는 게시일
                    new += 1
                    continue
                old += 1
                vals = self._values(job, r)
                kept = {k: json.loads(prev[k]) for k in SENTENCE_FIELDS}
                if all(_texts(kept[k]) == _texts(_sentences(r.get(k))) for k in SENTENCE_FIELDS):
                    vals.update({k: json.dumps(kept[k], ensure_ascii=False) for k in SENTENCE_FIELDS})
                    reset = ""
                else:
                    reset = ", skills_at = NULL"   # 문장이 바뀌었다 → 기술을 다시 뽑는다
                sets = ", ".join(f"{k} = :{k}" for k in vals if k not in ("id", "job"))
                c.execute(f"UPDATE market_postings SET {sets}{reset} WHERE job = :job AND id = :id", vals)
        return new, old

    def between(self, job: str, start: str, end: str) -> list[dict]:
        """first_seen이 [start, end)인 공고 (as_json 모양)."""
        with self._conn() as c:
            rows = c.execute("SELECT * FROM market_postings WHERE job = ? AND first_seen >= ? AND first_seen < ? "
                             "ORDER BY first_seen, id", (job, start, end)).fetchall()
        return [as_json(r) for r in rows]

    def needing_skills(self, job: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM market_postings WHERE job = ? AND skills_at IS NULL ORDER BY id", (job,)).fetchall()
        return [as_json(r) for r in rows]

    def set_skills(self, job: str, pid: str, qualifications: list[dict], preferred: list[dict], today: str) -> None:
        with self._conn() as c:
            c.execute("UPDATE market_postings SET qualifications = ?, preferred = ?, skills_at = ? WHERE job = ? AND id = ?",
                      (json.dumps(qualifications, ensure_ascii=False), json.dumps(preferred, ensure_ascii=False), today, job, pid))

    def skill_names(self, job: str | None = None) -> list[str]:
        """이미 쓴 기술 이름 (AI가 같은 기술을 같은 이름으로 쓰게 보여 준다). 많이 쓴 순."""
        q = "SELECT qualifications, preferred FROM market_postings" + (" WHERE job = ?" if job else "")
        with self._conn() as c:
            rows = c.execute(q, (job,) if job else ()).fetchall()
        count: dict[str, int] = {}
        for r in rows:
            for k in SENTENCE_FIELDS:
                for item in json.loads(r[k]):
                    for name in item.get("skills", []):
                        count[name] = count.get(name, 0) + 1
        return sorted(count, key=lambda n: (-count[n], n))

    def summary(self, job: str) -> dict:
        with self._conn() as c:
            n, first, last = c.execute("SELECT COUNT(*), MIN(first_seen), MAX(first_seen) FROM market_postings WHERE job = ?",
                                       (job,)).fetchone()
            by_source = dict(c.execute("SELECT source, COUNT(*) FROM market_postings WHERE job = ? GROUP BY source", (job,)).fetchall())
            by_segment = dict(c.execute("SELECT segment, COUNT(*) FROM market_postings WHERE job = ? GROUP BY segment", (job,)).fetchall())
            with_resp = c.execute("SELECT COUNT(*) FROM market_postings WHERE job = ? AND responsibilities != '[]'", (job,)).fetchone()[0]
            companies = c.execute("SELECT COUNT(DISTINCT company) FROM market_postings WHERE job = ?", (job,)).fetchone()[0]
            no_skills = c.execute("SELECT COUNT(*) FROM market_postings WHERE job = ? AND skills_at IS NULL", (job,)).fetchone()[0]
        return {"postings": n, "companies": companies, "first_seen": first, "last_seen": last, "by_source": by_source,
                "by_segment": by_segment, "with_responsibilities": with_resp, "skills_pending": no_skills}


def career_of(text: str | None, newcomer=None, min_years: int | None = None) -> dict:
    """경력 표기 → {"level", "min_years"}. 2년 이상은 크롤링 단계에서 걸러져 여기 오지 않는다."""
    import re

    text = text or ""
    years = [int(m) for m in re.findall(r"(\d+)\s*년\s*이상", text)] + ([int(min_years)] if min_years is not None else [])
    y = max(years) if years else None
    if "무관" in text:
        return {"level": "any", "min_years": 0}
    if y:
        return {"level": "junior", "min_years": y}
    if newcomer or "신입" in text or "인턴" in text or y == 0:
        return {"level": "newcomer", "min_years": 0}
    return {"level": "unknown", "min_years": None}


def as_json(r: sqlite3.Row | dict) -> dict:
    d = dict(r)
    out = {k: d[k] for k in ("id", "source", "url", "first_seen", "company", "segment", "job", "title")}
    out.update({k: json.loads(d[k]) if isinstance(d[k], str) else d[k] for k in JSON_FIELDS})
    out["skills_at"] = d.get("skills_at")
    return out
