"""흐름 서비스 경계 상황: 자동 재시도 · 진동 중단 · 예산 중단 · 관문 규칙 · 재시작."""

import time

import pytest

from app.core.models import PersonaSpec
from app.demo import _instruct, _intent, _persona, _review, _schedule, demo_conditions
from app.llm import Ledger, MockProvider
from app.services.workflow import FlowError, Workflow
from app.store.db import Store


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
