"""흐름 서비스 경계 상황: 자동 재시도 · 진동 중단 · 예산 중단 · 관문 규칙 · 재시작."""

import time

import pytest

from app.core.models import PersonaSpec
from app.demo import _instruct, _intent, _persona, _review, _schedule, demo_conditions
from app.llm import Ledger, MockProvider
from app.services.workflow import FlowError, Workflow
from app.store.db import Store
from tests.conftest import SAMPLES


def wait(store, job, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        j = store.job(job["id"])
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.02)
    raise AssertionError("timeout")


def setup(tmp_path, schedule=_schedule, cost=0.0, project_limit=None, run_limit=None):
    store = Store(tmp_path / "t.db")
    ledger = Ledger(tmp_path / "t.db", project_limit=project_limit, run_limit=run_limit)
    calls = {"schedule": 0}

    def counted(step, system, user):
        calls["schedule"] += 1
        return schedule(step, system, user)

    prov = MockProvider({"schedule": counted, "persona": _persona, "review": _review, "instruct": _instruct,
                         "intent": _intent},
                        ledger=ledger, cost_per_call=cost)
    wf = Workflow(store, lambda mode: prov)
    p = store.create_project(mode="demo", title="t", preset_id="kdt_8")
    wf.use_preset_only(p["id"])
    for r in wf.store.project(p["id"])["data"]["rules"]:
        if r.get("merge_flag") == "missing_suspect":
            wf.decide_rule(p["id"], r["id"], "apply", "op")
    wf.confirm_rules(p["id"], "op")
    roster = [PersonaSpec(id="nonmajor", name="비전공", profile="p"), PersonaSpec(id="csmajor", name="전공", profile="p")]
    wf.set_conditions(p["id"], demo_conditions(), roster, runs=1, threshold=3.1)
    return wf, p["id"], calls, ledger


def test_auto_retry_fixes_objective_violation(tmp_path):
    def bad_then_good(step, system, user):
        d = _schedule(step, system, user)
        if "[수정 요청]" not in user:
            d["subjects"][0]["theory"] += 40      # 총 시간 초과 → 객관 위반
        return d

    wf, pid, calls, _ = setup(tmp_path, bad_then_good)
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done", j
    v = wf.store.version(pid, 1)
    assert calls["schedule"] == 2
    assert v.auto_fixes and v.auto_fixes[0].violations and v.auto_fixes[0].remaining == []
    assert v.verdict.rules.passed


def test_oscillation_stops_auto_retry(tmp_path):
    """위반 A → 위반 B(A 해결) → 위반 A 재발: 진동으로 보고 운영자 검토로 넘긴다."""
    extra = {1: 40, 2: 80, 3: 40}
    state = {"n": 0}

    def flip(step, system, user):
        d = _schedule(step, system, user)
        state["n"] += 1
        d["subjects"][0]["theory"] += extra.get(state["n"], 0)
        return d

    wf, pid, calls, _ = setup(tmp_path, flip)
    wait(wf.store, wf.start_generation(pid))
    v = wf.store.version(pid, 1)
    assert calls["schedule"] == 3
    assert any("진동" in x for x in v.operator_review)


def test_budget_stop_keeps_partial_version(tmp_path):
    wf, pid, _, _ = setup(tmp_path, cost=1.0, run_limit=1.5)   # 생성 1 + 페르소나 1 뒤 상한
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "stopped" and "예산" in j["error"]
    v = wf.store.version(pid, 1)
    assert v is not None and v.status == "validating"      # 학습자 평가 전 저장된 버전은 남는다


def test_gates_and_approval_rules(tmp_path):
    wf, pid, _, _ = setup(tmp_path)
    with pytest.raises(KeyError):
        wf.start_revision(pid, 1, [], "", "op")             # 버전 없음 → API에서 404
    j = wait(wf.store, wf.start_generation(pid))
    assert j["status"] == "done"
    v = wf.store.version(pid, 1)
    if not v.verdict.passed:
        with pytest.raises(FlowError, match="사유"):
            wf.approve(pid, 1, "op")
    wf.approve(pid, 1, "op", note="확정")
    with pytest.raises(FlowError, match="승인"):
        wf.start_revision(pid, 1, ["i1"], "", "op")
    wf.unapprove(pid, "op")
    assert wf.store.project(pid)["status"] == "in_review"


def test_one_job_at_a_time(tmp_path):
    wf, pid, _, _ = setup(tmp_path)
    wf.start_generation(pid)
    with pytest.raises(FlowError, match="진행 중"):
        wf.start_generation(pid)


def test_rule_decision_validation(tmp_path):
    store = Store(tmp_path / "t.db")
    wf = Workflow(store, lambda m: None)
    p = store.create_project(mode="demo", title="t", preset_id="kdt_regular")
    wf.use_preset_only(p["id"])
    rid = next(r["id"] for r in store.project(p["id"])["data"]["rules"] if r.get("merge_flag") == "missing_suspect")
    with pytest.raises(FlowError):
        wf.decide_rule(p["id"], rid, "use_preset", "op")    # 누락 의심에는 '프리셋 값 사용' 없음
    with pytest.raises(FlowError, match="확인하지 않은"):
        wf.confirm_rules(p["id"], "op")


def test_stale_jobs_marked_stopped_on_restart(tmp_path):
    store = Store(tmp_path / "t.db")
    p = store.create_project(mode="demo", title="t", preset_id="kdt_8")
    j = store.create_job(p["id"], "generate")
    store.update_job(j["id"], status="running")
    assert Store(tmp_path / "t.db").fail_stale_jobs() == 1
    assert store.job(j["id"])["status"] == "stopped"


def test_locked_subject_is_restored_if_changed(tmp_path):
    def change_all(step, system, user):
        d = _schedule(step, system, user)
        if "[수정 요청]" in user:   # 수정본에서 잠근 교과까지 건드리는 생성기
            d["subjects"][0]["theory"] -= 8
            d["subjects"][0]["practice"] += 8
        return d

    wf, pid, _, _ = setup(tmp_path, change_all)
    wait(wf.store, wf.start_generation(pid))
    base = wf.store.version(pid, 1)
    locked = base.curriculum.courses[0].subjects[0].name
    j = wait(wf.store, wf.start_revision(pid, 1, ["i1"], "", "op", locks=[locked]))
    assert j["status"] == "done", j
    v2 = wf.store.version(pid, 2)
    s0 = next(s for s in v2.curriculum.courses[0].subjects if s.name == locked)
    assert s0.hours == base.curriculum.courses[0].subjects[0].hours
    assert v2.locks == [locked] and any("되돌림" in x for x in v2.operator_review)
    assert locked not in v2.diff["changed"]


# ── c2b 합본 분할 · c4b 조문 검색 · c6f 대상 요건 ──

def test_split_fictional_notice_parts():
    from app.docio.split import find_parts, split

    text = (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")
    parts = find_parts(text)
    assert [p["kind"] for p in parts] == ["announcement", "criteria", "regulation", "form", "form", "form"]
    pieces = split(text, parts)
    assert len(pieces) == 6 and "\n".join(x["text"] for x in pieces).count("\n") >= text.strip().count("\n") - 6
    bracket = "공고 본문\n내용\n[서식 1] 훈련과정 신청서\n성명:\n<붙임 2>\n심사 기준표\n배점 100"
    assert [p["kind"] for p in find_parts(bracket)] == ["announcement", "form", "criteria"]
    assert len(find_parts("본문만 있는 공고\n붙임①에 따라 운영함. 이 문장은 길어서 구분 표시로 보지 않아야 하는 본문 문장입니다.")) == 1


def test_regulation_articles_and_crosscheck():
    from app.core.models import CheckReport, ComplianceNote, Conditions
    from app.core.rules.crosscheck import crosscheck
    from app.docio.regulations import builtin_articles, search, split_articles

    arts = split_articles("제1조(목적) 이 규정은 목적을 정한다.\n제2조(훈련시간) 프로젝트 편성 시간은 30% 이상 실시한다.", "내 지침")
    assert [a["article"] for a in arts] == ["제1조(목적)", "제2조(훈련시간)"]
    assert len(builtin_articles()) > 50          # 기본 규정집(고용노동부 고시 2종)
    c = Conditions(course_name="게임 프로그래머 과정", total_hours=920, months=6, target="미취업 청년")
    hits = search(c, "kdt_regular", [{"filename": "내 지침", "text": "제2조(훈련시간) 프로젝트 편성 시간은 30% 이상 실시한다."}])
    assert hits and any(h["source"] == "내 지침" for h in hits)
    assert sum(len(h["text"]) for h in hits) <= 8000

    from app.core.models import Course, Curriculum, Subject
    notes = [ComplianceNote(rule_id="", article="제2조(훈련시간)", claim="프로젝트 비율"),
             ComplianceNote(rule_id="", article="제99조(없는 조문)", claim="지어낸 근거")]
    cur = Curriculum(courses=[Course(name="과정", subjects=[Subject(name="팀 프로젝트", compliance_notes=notes)])])
    empty = CheckReport(passed=True, required_violations=0, conditional_violations=0, courses=[])
    fs = crosscheck(cur, empty, [], ["제2조(훈련시간)"])
    assert [f.tags for f in fs] == [["근거 조문 불일치"]] and "제99조" in fs[0].problem
    assert crosscheck(cur, empty, [], None) == []   # 검색을 안 한 버전(가져온 편성표)은 대조 안 함


def test_split_and_eligibility_via_api(client):
    p = client.post("/api/projects", json={"mode": "demo", "title": "합본"}).json()
    pid = p["id"]
    d = client.post(f"/api/projects/{pid}/docs/text", json={"text": (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")}).json()
    view = client.get(f"/api/projects/{pid}").json()
    assert next(x for x in view["docs"] if x["id"] == d["id"])["split_hint"] == 6
    parts = client.get(f"/api/projects/{pid}/docs/{d['id']}/split").json()["parts"]
    r = client.post(f"/api/projects/{pid}/docs/{d['id']}/split",
                    json={"parts": [{k: x[k] for k in ("name", "kind", "start_line")} for x in parts]})
    assert r.status_code == 201 and len(r.json()["docs"]) == 6
    docs = client.get(f"/api/projects/{pid}").json()["docs"]
    assert next(x for x in docs if x["id"] == d["id"])["kind"] == "other"
    assert sorted(x["kind"] for x in docs if x["source_format"] == "split") == \
        ["announcement", "criteria", "form", "form", "form", "regulation"]
    assert all(x["split_hint"] == 0 for x in docs)

    cond = client.get(f"/api/projects/{pid}/conditions/defaults").json()
    roster = cond["roster"] + [
        {"id": "op_a", "name": "재직 개발자", "profile": "중소기업 재직 3년차 웹 개발자", "origin": "operator", "status": "active"},
        {"id": "op_b", "name": "정보 없음", "profile": "게임을 좋아함", "origin": "operator", "status": "active"}]
    res = client.post(f"/api/projects/{pid}/personas/eligibility", json={"conditions": cond["conditions"], "roster": roster})
    assert res.status_code == 200, res.text
    got = {x["id"]: x for x in res.json()}
    assert got["op_a"]["eligible"] is False and "미취업" in got["op_a"]["eligibility_note"]
    assert got["op_b"]["eligible"] is None and got["op_b"]["eligibility_note"]


def test_job_log_typical_and_cancel(client):
    import app.deps as deps

    p = client.post("/api/projects", json={"mode": "demo", "title": "작업"}).json()

    def slow(progress, jid):
        for i in range(200):
            progress(f"단계 {i}")
            time.sleep(0.01)
        return {"ok": True}

    j = deps.workflow.start_job(p["id"], "generate", slow)
    time.sleep(0.15)
    assert client.post(f"/api/jobs/{j['id']}/cancel").status_code == 202
    for _ in range(200):
        g = client.get(f"/api/jobs/{j['id']}").json()
        if g["status"] not in ("queued", "running"):
            break
        time.sleep(0.02)
    assert g["status"] == "stopped" and "취소" in g["error"]
    assert g["log"] and g["log"][0]["msg"] and "at" in g["log"][0]
    assert client.post(f"/api/jobs/{j['id']}/cancel").status_code == 409

    done = deps.workflow.start_job(p["id"], "generate", lambda progress, jid: progress("한 번") or {"ok": 1})
    for _ in range(100):
        if client.get(f"/api/jobs/{done['id']}").json()["status"] == "done":
            break
        time.sleep(0.02)
    assert client.get(f"/api/jobs/{done['id']}").json()["typical_s"] is not None


def test_ai_findings_cite_schedule_text(client):
    from app.agents.design import cite
    from app.core.debate import evidence_rank
    from app.core.models import Evidence, Finding

    assert cite("C# 프로그래밍", "1주 | C#  프로그래밍 기초 | 40시간") == {"quote": "C# 프로그래밍", "matched": True}
    assert cite("없는 교과", "1주 | C# 기초")["matched"] is False and cite("", "x") is None
    # 편성표 인용은 d1 근거 순위를 올리지 않는다(2순위 = 공고 원문 인용만)
    f = Finding(source="persona", nature="ambiguous", severity="critical", problem="p",
                evidence=[Evidence(location="편성표 · C#", quote="C#", matched=True)])
    assert evidence_rank(f) == 5

    p = client.post("/api/projects", json={"mode": "demo", "title": "인용"}).json()
    pid = p["id"]
    client.post(f"/api/projects/{pid}/docs/text", json={"text": (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")})

    def wait(job):
        for _ in range(300):
            j = client.get(f"/api/jobs/{job['id']}").json()
            if j["status"] not in ("queued", "running"):
                return j
            time.sleep(0.02)

    wait(client.post(f"/api/projects/{pid}/rules/extract").json())
    proj = client.get(f"/api/projects/{pid}").json()
    for rid in proj["blockers"]:
        r = next(x for x in proj["rules"] if x["id"] == rid)
        client.post(f"/api/projects/{pid}/rules/{rid}/decision", json={"decision": "apply" if r["merge_flag"] == "conflict" else "exclude"})
    client.post(f"/api/projects/{pid}/rules/confirm")
    d = client.get(f"/api/projects/{pid}/conditions/defaults").json()
    client.put(f"/api/projects/{pid}/conditions", json={"conditions": d["conditions"], "roster": d["roster"], "runs": 1})
    assert wait(client.post(f"/api/projects/{pid}/generate").json())["status"] == "done"
    v = client.get(f"/api/projects/{pid}/versions/1").json()
    ai = [f for f in v["findings"] if f["source"] in ("persona", "reviewer")]
    assert ai and any(e["matched"] for f in ai for e in f["evidence"])
    assert all(e["location"].startswith("편성표") for f in ai for e in f["evidence"])
