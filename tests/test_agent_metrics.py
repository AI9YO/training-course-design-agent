"""에이전트 평가 지표 스크립트 (scripts/eval/agent_metrics.py) — 판정 규칙 확인."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "eval"))

import agent_metrics as m

SUBJECTS = [
    {"id": "S01", "name": "파이썬 데이터 분석 기초", "track": "common", "week_start": 1, "week_end": 1,
     "hours": {"theory": 12, "practice": 28, "project": 0}},
    {"id": "S05", "name": "AI 서비스 배포", "track": "common", "week_start": 4, "week_end": 5,
     "hours": {"theory": 16, "practice": 24, "project": 0}},
    {"id": "S06", "name": "실무 AI 팀 프로젝트", "track": "capstone", "week_start": 5, "week_end": 8,
     "hours": {"theory": 0, "practice": 0, "project": 112}},
]
BY_ID, NAMES = m._index(SUBJECTS)


def verdicts(text):
    return [(c["claim"], c["ok"]) for c in m.claims(text, BY_ID, NAMES) if "ID" not in c["why"]]


def test_right_claims():
    assert verdicts("파이썬 입문(S01, 40시간)이 있다") == [("S01 40시간", True)]
    assert verdicts("실무 AI 팀 프로젝트(5~8주차, 프로젝트 112시간)") == [
        ("실무 AI 팀 프로젝트 5~8주차", True), ("실무 AI 팀 프로젝트 112시간", True)]
    assert verdicts("S05 이론 16시간 중 일부를") == [("S05 16시간", True)]
    assert verdicts("S05가 5주차에 몰려") == [("S05 5주차", True)]


def test_wrong_claims():
    assert verdicts("(S01, 48시간)") == [("S01 48시간", False)]
    assert verdicts("S05가 7주차에 몰려") == [("S05 7주차", False)]
    assert verdicts("실무 AI 팀 프로젝트(6~8주차)") == [("실무 AI 팀 프로젝트 6~8주차", False)]
    assert verdicts("7~8주차에 S05가 겹친다") == [("S05 7~8주차", False)]
    assert [c["ok"] for c in m.claims("S09를 고쳤다", BY_ID, NAMES)] == [False]


def test_not_claims():
    """교과 시간이 아닌 숫자, 프로젝트 안 주차는 확인하지 않는다."""
    assert verdicts("5주차에 S05와 겹쳐 복습 가능 시간은 주 5시간이다") == [("S05 5주차", True)]
    assert verdicts("S05 새 주제가 겹쳐 복습 2시간이 부족하다") == []
    assert verdicts("S06 1주차 산출물이 배포 URL이다") == []
    # 붙어 있는 교과만: S06은 주차와 떨어져 있어 확인하지 않는다 (덜 세더라도 잘못 세지 않게)
    assert verdicts("5~6주차에 S05와 S06이 겹쳐") == [("S05 5~6주차", True)]
    assert verdicts("1주차에 파이썬 입문(S01, 40시간)") == [("S01 40시간", True)]


def test_failure_kind():
    def step(err):
        return {"ok": False, "result": {"ok": False, "error": err}}
    assert m.failure_kind({"ok": True, "result": {}}) is None
    assert m.failure_kind(step("없는 도구: foo")) == "format"
    assert m.failure_kind(step("인자 오류: unexpected keyword 'issue'")) == "format"
    assert m.failure_kind(step("KeyError: 'S09'")) == "format"
    assert m.failure_kind(step("이 교과에는 퀴즈가 있음. view_quiz로 보고 quiz_fit을 적으세요")) == "rule"
    assert m.failure_kind(step("작업이 중단됐어요.")) == "aborted"


def test_sessions_and_loop():
    t = [{"agent": "A", "n": 1}, {"agent": "A", "n": 2}, {"agent": "B", "n": 1}, {"agent": "A", "n": 1}]
    assert [len(x) for x in m.sessions(t)] == [2, 1, 1]
    same = {"tool": "view_subject", "args": {"subject_id": "S01"}}
    assert m._has_loop([same, same, same])
    assert not m._has_loop([same, same, {"tool": "view_subject", "args": {"subject_id": "S02"}}])


def test_pii():
    v = {"curriculum": {"title": "강사 연락처 010-1234-5678, a@b.co"}, "rejections": []}
    assert sorted(h.split(":")[0] for h in m.pii_hits(v)) == ["이메일", "전화번호"]
    assert m.pii_hits({"curriculum": {"title": "총 350시간, 2026-12-01 시작"}, "rejections": []}) == []


def test_judge_and_verdict():
    low = {"좋은 쪽": "낮음", "통과": 0.01, "주의": 0.05}
    assert m.judge(0.005, low) == "통과"
    assert m.judge(0.03, low) == "주의"
    assert m.judge(0.2, low) == "실패"
    assert m.judge(0.5, {"좋은 쪽": "높음", "통과": 0.8, "주의": None}) == "실패"
    assert m.judge(0.5, {"좋은 쪽": "높음", "통과": None, "주의": None}) == "기준 미정"
    assert m.judge(None, low) == "값 없음"
    out = {"3 도구": {"학생 에이전트": {"형식 오류율": 0.0005}, "생성 에이전트": {"형식 오류율": 0.03}}}
    v = m.verdict(out, {"3 도구": {"*.형식 오류율": low}})["3 도구"]
    assert v["판정"] == "주의"                                    # 영역 판정 = 가장 나쁜 항목
    assert v["학생 에이전트 형식 오류율"].startswith("통과")


def test_thresholds_file_matches_metrics():
    """기준값 파일의 항목 이름이 실제 지표 이름과 맞는지 (오타면 '값 없음'으로 조용히 빠지므로)."""
    th = m.load_thresholds()
    out = m.compute([], th)
    for area, rules in th.items():
        if area.startswith("_"):
            continue
        for key in rules:
            if not key.startswith("*."):
                assert key in out[area], (area, key)


def test_job_records_code_version(tmp_path):
    """작업마다 코드 버전(git 커밋)을 저장하고, 예전 DB에도 칸이 추가된다."""
    import sqlite3

    from app.store.db import Store

    db = tmp_path / "old.db"
    with sqlite3.connect(db) as c:   # code_version 칸이 없던 예전 jobs 표
        c.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, kind TEXT NOT NULL, "
                  "status TEXT NOT NULL, progress TEXT NOT NULL DEFAULT '', result TEXT, error TEXT, "
                  "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
    s = Store(str(db))
    assert s.create_job("p1", "generate", code_version="e974dd6")["code_version"] == "e974dd6"
    assert s.create_job("p1", "generate")["code_version"] == ""
