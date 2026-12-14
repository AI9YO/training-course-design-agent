"""채용공고 저장소와 기술 뽑기 (app/market)."""

import sqlite3

from app.market.postings import MarketPostings, career_of
from app.market.skills import SkillBatch, extract, normalize

ROW = {"id": "jumpit-1", "source": "jumpit", "company": "A", "title": "백엔드 개발자",
       "career": {"level": "newcomer", "min_years": 0},
       "qualifications": ["Java, Spring 경험", "협업을 즐기는 분"], "preferred": ["AWS 경험"], "responsibilities": ["API 개발"]}


def test_shape_and_first_seen_kept(tmp_path):
    s = MarketPostings(tmp_path / "m.db")
    assert s.upsert("backend", [ROW], "2026-11-20") == (1, 0)
    assert s.upsert("backend", [{**ROW, "title": "백엔드(수정)"}], "2026-12-04") == (0, 1)
    assert s.upsert("fullstack", [ROW], "2026-12-04") == (1, 0)          # 같은 공고가 다른 직무에도 들어간다
    r = s.between("backend", "2026-11-01", "2026-12-01")[0]
    assert (r["first_seen"], r["title"]) == ("2026-11-20", "백엔드(수정)")
    assert r["career"] == {"level": "newcomer", "min_years": 0}
    assert r["qualifications"][0] == {"text": "Java, Spring 경험", "skills": []}
    assert "last_seen" not in r and "updated_at" not in r


def test_skills_kept_unless_sentences_change(tmp_path):
    s = MarketPostings(tmp_path / "m.db")
    s.upsert("backend", [ROW], "2026-12-01")
    s.set_skills("backend", "jumpit-1", [{"text": "Java, Spring 경험", "skills": ["Java", "Spring"]},
                                         {"text": "협업을 즐기는 분", "skills": []}],
                 [{"text": "AWS 경험", "skills": ["AWS"]}], "2026-12-01")
    s.upsert("backend", [{**ROW, "title": "제목만 바뀜"}], "2026-12-02")
    assert s.needing_skills("backend") == []
    assert s.between("backend", "2026-01-01", "2027-01-01")[0]["preferred"][0]["skills"] == ["AWS"]   # 기술 유지
    s.upsert("backend", [{**ROW, "preferred": ["AWS, Docker 경험"]}], "2026-12-03")
    assert [r["id"] for r in s.needing_skills("backend")] == ["jumpit-1"]


def test_career_of():
    assert career_of("신입") == {"level": "newcomer", "min_years": 0}
    assert career_of("경력 무관") == {"level": "any", "min_years": 0}
    assert career_of("경력 1년 이상") == {"level": "junior", "min_years": 1}
    assert career_of("", newcomer=True) == {"level": "newcomer", "min_years": 0}
    assert career_of("") == {"level": "unknown", "min_years": None}


def test_normalize_merges_spelling():
    assert normalize(["Spring", "spring ", "Node.js", "NodeJS", ""], {}) == ["Spring", "Node.js"]


class FakeProvider:
    def __init__(self):
        self.prompts = []

    def ask(self, system, user, schema, tier="default", ctx=None):
        self.prompts.append(user)
        return SkillBatch.model_validate({"postings": [
            {"id": "jumpit-1", "sentences": [{"n": "Q1", "skills": ["java", "Spring"]}, {"n": "p1", "skills": ["AWS"]}]}]})


def test_extract_per_sentence_with_existing_names(tmp_path):
    s = MarketPostings(tmp_path / "m.db")
    s.upsert("backend", [ROW, {**ROW, "id": "jumpit-2"}], "2026-12-01")
    s.set_skills("backend", "jumpit-2", [{"text": "Java", "skills": ["Java"]}], [], "2026-12-01")
    p = FakeProvider()
    assert extract(s, "backend", p, "2026-12-02", log=lambda *_: None) == {"done": 1, "failed": 0}
    assert "기존 이름: Java" in p.prompts[0] and "Q1. Java, Spring 경험" in p.prompts[0]
    r = next(x for x in s.between("backend", "2026-01-01", "2027-01-01") if x["id"] == "jumpit-1")
    assert r["qualifications"] == [{"text": "Java, Spring 경험", "skills": ["Java", "Spring"]},   # 'java' → 기존 이름
                                   {"text": "협업을 즐기는 분", "skills": []}]
    assert r["preferred"] == [{"text": "AWS 경험", "skills": ["AWS"]}]


def test_migrates_first_table(tmp_path):
    db = tmp_path / "old.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE market_postings (id TEXT NOT NULL, job TEXT NOT NULL, source TEXT NOT NULL, url TEXT, company TEXT, "
                  "segment TEXT, title TEXT, career_text TEXT, min_career INTEGER, newcomer INTEGER, responsibilities TEXT, "
                  "qualifications TEXT, preferred TEXT, qualification_skills TEXT, preferred_skills TEXT, skills_at TEXT, "
                  "first_seen TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (job, id))")
        c.execute("INSERT INTO market_postings VALUES ('j-1','backend','jumpit','u','A','','t','경력 1년 이상',1,0,'[\"일\"]',"
                  "'[\"Java\"]','[]','[\"Java\"]','[]','2026-12-09','2026-12-09','2026-12-10')")
    s = MarketPostings(db)
    r = s.between("backend", "2026-01-01", "2027-01-01")[0]
    assert r["career"] == {"level": "junior", "min_years": 1} and r["first_seen"] == "2026-12-09"
    assert r["qualifications"] == [{"text": "Java", "skills": []}] and r["skills_at"] is None


# 사람인 API 공식 문서의 예시 응답 모양 (https://oapi.saramin.co.kr/guide/job-search)
SARAMIN_JOB = {
    "url": "http://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=27614114", "active": 1, "id": "27614114",
    "company": {"detail": {"href": "http://www.saramin.co.kr/zf_user/company-info/view?csn=1", "name": "(주)사람인"}},
    "position": {"title": "백엔드 개발자 신입 채용", "job-mid-code": {"code": "2", "name": "IT개발·데이터"},
                 "job-code": {"code": "84,92", "name": "백엔드/서버개발,웹개발"},
                 "experience-level": {"code": 1, "min": 0, "max": 0, "name": "신입"}},
    "keyword": "Java,Spring,AWS", "posting-timestamp": "1764547200",
}


def test_saramin_row_and_storage(tmp_path):
    from app.market.saramin import career_from, to_row

    r = to_row(SARAMIN_JOB)
    assert r["id"] == "saramin-27614114" and r["company"] == "(주)사람인"
    assert r["tags"] == ["Java", "Spring", "AWS", "백엔드/서버개발", "웹개발"]
    assert r["career"] == {"level": "newcomer", "min_years": 0}
    assert r["first_seen"] == "2025-12-01"                                    # 게시일 (한국 시각)
    assert career_from({"code": 2, "min": 3}) == {"level": "experienced", "min_years": 3}
    assert career_from({"code": 2, "min": 1}) == {"level": "junior", "min_years": 1}
    s = MarketPostings(tmp_path / "m.db")
    s.upsert("backend", [r], "2026-12-10")
    got = s.between("backend", "2025-01-01", "2027-01-01")[0]
    assert got["first_seen"] == "2025-12-01" and got["tags"][:2] == ["Java", "Spring"]
    assert s.needing_skills("backend") == []                                  # 문장이 없으니 AI 기술 뽑기에서 빠진다


def test_saramin_job_judges():
    import sys
    sys.path[:0] = ["scripts/eval", "scripts/market"]
    import crawl as m

    assert m.why_excluded({"id": "x", "title": "t", "career": {"level": "experienced", "min_years": 3}}) == "경력 3년 이상"
    assert m.backend_title("백엔드 개발자 신입 채용") == ""


def test_market_trend_window_cap_and_small_sample(tmp_path):
    from datetime import date

    from app.market.trend import market_trend, window

    assert window(date(2026, 12, 10)) == ("2026-06-01", "2026-12-11")      # 6개월 전 1일 ~ 오늘(이번 달 공고 포함)
    s = MarketPostings(tmp_path / "m.db")
    rows = [{**ROW, "id": f"a-{i}", "company": "큰회사"} for i in range(5)] + [{**ROW, "id": "b-1", "company": "작은회사"}]
    s.upsert("backend", rows, "2026-11-15")
    s.upsert("backend", [{**ROW, "id": "c-1", "company": "이번달회사"}], "2026-12-05")
    for r in rows:
        s.set_skills("backend", r["id"], [{"text": "Java, Spring 경험", "skills": ["Java"]}], [{"text": "AWS 경험", "skills": ["AWS"]}],
                     "2026-11-15")
    s.upsert("backend", [{**ROW, "id": "d-1", "company": "옛날회사"}], "2026-05-20")
    t = market_trend(str(tmp_path / "m.db"), "backend", today=date(2026, 12, 10))
    assert t["postings"] == 5 and t["companies"] == 3                        # 큰회사 5건 → 3건, 이번 달 공고 포함, 6개월 전은 제외
    assert t["qualification_skills"] == ["Java 4/5건"] and "caution" in t   # 100건 미만이면 건수로
    assert t["common_tasks"] == []                                          # 10자 미만 문장은 예시로 쓰지 않는다
    assert market_trend(str(tmp_path / "m.db"), "game_dev")["available"] is False
    empty = market_trend(str(tmp_path / "none.db"), "cloud", today=date(2026, 12, 10))
    assert empty["available"] is False


def test_practitioner_rejects_by_criteria():
    """반려 (2026-12-13): 근거 확인된 필수 기준 지적이 있는 관점은 미충족이어야 하고, 미충족 관점이 있으면 반려."""
    from app.agents.agentic.practitioner import VIEWPOINTS, PractitionerToolbox

    tb = PractitionerToolbox.__new__(PractitionerToolbox)
    tb.issues, tb.verdicts, tb.view_text, tb.subjects = [], {}, "S06 모델 서빙 Docker 배포", {}
    ok = {v: "통과" for v in VIEWPOINTS}
    assert tb.report_issue("P3", "개인 기여 산출물 없음", "기여 문서 추가", "모델 서빙")["counts_for_rejection"] is False   # 권장
    assert tb.finish("-", ok)["rejects"] is False and tb.feedback() == []
    tb.issues, tb.verdicts = [], {}
    assert tb.report_issue("D1", "도구 몰림", "나누기", "모델 서빙")["counts_for_rejection"] is True                   # 필수 + 근거 확인
    assert "통과" in tb.finish("-", ok)["error"]                                         # 필수 지적이 있는데 통과 → 거절
    assert tb.finish("-", {**ok, "실무 깊이": "미충족"})["rejects"] is True and len(tb.feedback()) == 1
    tb.issues, tb.verdicts = [], {}
    assert "report_issue" in tb.finish("-", {**ok, "포트폴리오": "미충족"})["error"]     # 근거 없이 미충족 → 거절
    tb.report_issue("P1", "동작 결과 없음", "배포 URL", "편성표에 없는 말")                   # 근거 대조 실패 → 반려 사유 아님
    assert tb.blocking() == []
