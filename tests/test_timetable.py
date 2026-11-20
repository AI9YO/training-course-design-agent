"""일차별 편성표(달력 배치): 공휴일 자료, 배치 규칙, API, 엑셀 시트."""

import io
import json
from datetime import date

import pytest
from openpyxl import load_workbook

from app import config
from app.core.models import Conditions, Course, HourSplit, Subject
from app.core.timetable import SlotPin, TimetableSettings, build, holidays_between
from tests.test_flow import H, wait

HOL = json.loads((config.DATA / "calendar" / "kr_holidays.json").read_text(encoding="utf-8"))


def _subj(i, name, ws, we, th=0, pr=0, pj=0, track="common"):
    return Subject(id=f"s{i}", name=name, track=track, week_start=ws, week_end=we,
                   hours=HourSplit(theory=th, practice=pr, project=pj))


def _cond(**kw):
    return Conditions(**({"total_hours": 160, "months": 2, "days_per_week": 5, "daily_hours": 8} | kw))


def _train(r):
    return [d for d in r["days"] if d["status"] == "train"]


# ── 공휴일 자료 ──

def test_holiday_file_is_well_formed():
    seen = set()
    for h in HOL["holidays"]:
        d = date.fromisoformat(h["date"])
        assert d.year in HOL["years"] and h["name"] and h["kind"]
        assert h["date"] not in seen
        seen.add(h["date"])
        if h["kind"] == "대체공휴일":
            assert d.weekday() < 5, h          # 대체공휴일은 평일(토요일이면 다음 평일로 넘긴다)
    assert HOL["sources"] and all(s["title"] for s in HOL["sources"])


def test_2026_reference_calendar_dates():
    """참고 편성표(2026년 하반기)에 적힌 휴일: 광복절 대체 8/17, 추석 9/24·25, 개천절 대체 10/5, 한글날 10/9."""
    got = {h["date"]: h["name"] for h in holidays_between(date(2026, 7, 27), date(2026, 10, 23))}
    for d in ("2026-08-17", "2026-09-24", "2026-09-25", "2026-10-05", "2026-10-09"):
        assert d in got, d
    # 2026년 개정: 제헌절 다시 공휴일, 노동절 관공서 공휴일
    assert {"2026-07-17", "2026-05-01"} <= {h["date"] for h in HOL["holidays"]}


# ── 배치 규칙 ──

def test_skips_weekends_and_holidays_and_places_all_hours():
    subs = [_subj(1, "A", 1, 2, th=40, pr=40), _subj(2, "B", 3, 4, pr=40, pj=40)]
    r = build(Course(name="c", subjects=subs), _cond(), TimetableSettings(start_date="2026-07-27"))
    train = _train(r)
    hol = {h["date"] for h in HOL["holidays"]}
    assert all(d["weekday"] < 5 and d["date"] not in hol for d in train)
    assert r["totals"]["placed_hours"] == 160 and r["totals"]["train_days"] == 20
    assert "2026-08-17" in {d["date"] for d in r["days"] if d["status"] == "holiday"}
    assert r["end_date"] == "2026-08-24"      # 20 훈련일 + 광복절 대체 1일
    assert all(sum(g["hours"] for g in s["segments"]) <= s["hours"] for d in train for s in d["slots"])
    assert [x["day_no"] for x in train] == list(range(1, 21))


def test_overlapping_subjects_interleave_am_theory_pm_project():
    subs = [_subj(1, "이론 많은 교과", 1, 2, th=30, pr=10), _subj(2, "프로젝트 교과", 1, 2, pj=40)]
    r = build(Course(name="c", subjects=subs), _cond(total_hours=80), TimetableSettings(start_date="2027-03-08"))
    first = _train(r)[0]["slots"]
    assert first[0]["segments"][0]["subject_id"] == "s1" and first[1]["segments"][0]["subject_id"] == "s2"


def test_fractional_hours_share_a_slot():
    subs = [_subj(1, "A", 1, 1, th=6), _subj(2, "B", 1, 1, pr=10)]
    r = build(Course(name="c", subjects=subs), _cond(total_hours=16), TimetableSettings(start_date="2027-03-08"))
    segs = [s["segments"] for d in _train(r) for s in d["slots"]]
    assert any(len(x) == 2 for x in segs)
    assert r["totals"]["placed_hours"] == 16


def test_event_pin_and_closure_push_schedule():
    subs = [_subj(1, "A", 1, 2, th=80)]
    base = build(Course(name="c", subjects=subs), _cond(total_hours=80), TimetableSettings(start_date="2027-03-08"))
    st = TimetableSettings(start_date="2027-03-08", closures=[{"date": "2027-03-10", "label": "개원기념일"}],
                           pins=[SlotPin(date="2027-03-08", slot="am", event="입교식")])
    r = build(Course(name="c", subjects=subs), _cond(total_hours=80), st)
    assert r["totals"]["event_hours"] == 4 and r["totals"]["closure_days"] == 1
    assert r["end_date"] > base["end_date"] and r["totals"]["placed_hours"] == 80
    d0 = _train(r)[0]
    assert d0["slots"][0]["event"] == "입교식" and d0["slots"][0]["pinned"]


def test_subject_pin_moves_subject_earlier():
    subs = [_subj(1, "A", 1, 1, th=40), _subj(2, "B", 2, 2, pr=40)]
    st = TimetableSettings(start_date="2027-03-08", pins=[SlotPin(date="2027-03-08", slot="day", subject_id="s2")])
    r = build(Course(name="c", subjects=subs), _cond(total_hours=80), st)
    d0 = _train(r)[0]
    assert [s["segments"][0]["subject_id"] for s in d0["slots"]] == ["s2", "s2"]
    assert r["totals"]["placed_hours"] == 80


def test_issues_over_period_project_floor_and_provisional_start():
    subs = [_subj(1, "A", 1, 8, th=320)]
    r = build(Course(name="c", subjects=subs), _cond(total_hours=320, months=1), TimetableSettings(),
              project_floor=0.3, today=date(2026, 11, 17))
    codes = {x["code"] for x in r["issues"]}
    assert {"over_period", "project_ratio", "provisional_start"} <= codes
    assert r["start_date"] == "2026-11-23" and r["provisional_start"]


def test_outside_holiday_data_is_flagged():
    r = build(Course(name="c", subjects=[_subj(1, "A", 1, 1, th=40)]), _cond(total_hours=40),
              TimetableSettings(start_date="2031-03-03"))
    assert "holiday_coverage" in {x["code"] for x in r["issues"]}


# ── API ──

@pytest.fixture
def demo_project(client):
    from tests.conftest import SAMPLES
    pid = client.post("/api/projects", json={"mode": "demo", "title": "달력 과정"}).json()["id"]
    client.post(f"/api/projects/{pid}/docs/text", json={"text": (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")})
    wait(client, client.post(f"/api/projects/{pid}/rules/extract").json())
    proj = client.get(f"/api/projects/{pid}").json()
    for rid in proj["blockers"]:
        rule = next(r for r in proj["rules"] if r["id"] == rid)
        client.post(f"/api/projects/{pid}/rules/{rid}/decision",
                    json={"decision": "apply" if rule["merge_flag"] == "conflict" else "exclude"}, headers=H)
    client.post(f"/api/projects/{pid}/rules/confirm", headers=H)
    d = client.get(f"/api/projects/{pid}/conditions/defaults").json()
    client.put(f"/api/projects/{pid}/conditions", json={"conditions": d["conditions"], "roster": d["roster"], "runs": 1})
    assert wait(client, client.post(f"/api/projects/{pid}/generate").json())["status"] == "done"
    return pid


def test_timetable_api_roundtrip_and_export(client, demo_project):
    pid = demo_project
    t = client.get(f"/api/projects/{pid}/versions/1/timetable").json()
    c = t["courses"][0]
    assert c["start_date"] == "2027-03-02" and not c["provisional_start"]
    assert c["totals"]["placed_hours"] == c["totals"]["need_hours"] == 920
    assert {"2027-05-03", "2027-05-05", "2027-05-13"} <= {h["date"] for h in c["holidays"]}

    first = next(d for d in c["days"] if d["status"] == "train")
    sid = c["subjects"][-1]["id"]
    body = {**t["settings"], "closures": [{"date": "2027-03-04", "label": "개원기념일"}],
            "pins": [{"date": first["date"], "slot": "am", "event": "입교식"},
                     {"date": "2027-03-05", "slot": "pm", "subject_id": sid}]}
    r = client.put(f"/api/projects/{pid}/versions/1/timetable", json=body, headers=H)
    assert r.status_code == 200, r.text
    c2 = r.json()["courses"][0]
    assert c2["end_date"] > c["end_date"] and r.json()["meta"]["updated_by"] == "김운영"
    assert client.get(f"/api/projects/{pid}/versions/1/timetable").json()["settings"]["closures"][0]["label"] == "개원기념일"

    bad = client.put(f"/api/projects/{pid}/versions/1/timetable",
                     json={**body, "pins": [{"date": "2027-03-05", "slot": "am", "subject_id": "nope"}]})
    assert bad.status_code == 422
    both = client.put(f"/api/projects/{pid}/versions/1/timetable",
                      json={**body, "pins": [{"date": "2027-03-05", "slot": "am", "subject_id": sid, "event": "x"}]})
    assert both.status_code == 422
    assert client.put(f"/api/projects/{pid}/versions/1/timetable", json={"start_date": "2027-02-30"}).status_code == 422

    x = client.get(f"/api/projects/{pid}/versions/1/export.xlsx")
    wb = load_workbook(io.BytesIO(x.content))
    assert {"일차별 편성표", "훈련일 목록"} <= set(wb.sheetnames)
    ws = wb["일차별 편성표"]
    assert ws["A2"].value == "일정" and ws["B2"].value == "월" and "1주차" in ws["A3"].value   # 하루 단위: 오전·오후 열 없음
    assert "오전" not in str(ws["A4"].value or "") and ws["A4"].value and "2주차" in ws["A4"].value  # 주마다 한 줄
    rows = list(wb["훈련일 목록"].iter_rows(min_row=2, values_only=True))
    assert wb["훈련일 목록"]["F1"].value == "교과·일정"
    assert any(r[4] == "기관 휴강" and r[7] == "개원기념일" for r in rows)
    assert any("[입교식]" in (r[5] or "") for r in rows)

    hol = client.get("/api/calendar/holidays?year=2027").json()
    assert hol["holidays"] and client.get("/api/calendar/holidays?year=1999").status_code == 404


def test_approved_version_timetable_is_locked(client, demo_project):
    pid = demo_project
    assert client.post(f"/api/projects/{pid}/versions/1/approve", json={"note": "ok"}, headers=H).status_code == 200
    t = client.get(f"/api/projects/{pid}/versions/1/timetable").json()
    assert t["locked"]
    r = client.put(f"/api/projects/{pid}/versions/1/timetable", json=t["settings"])
    assert r.status_code == 409


# ── 출시 전 점검에서 나온 경우 ──

def test_pinning_exhausted_subject_does_not_drop_other_hours():
    subs = [_subj(1, "A", 1, 1, th=40), _subj(2, "B", 2, 2, pr=40)]
    pins = [SlotPin(date=f"2027-03-{d:02d}", slot="day", subject_id="s1") for d in (15, 16)]
    r = build(Course(name="c", subjects=subs), _cond(total_hours=80), TimetableSettings(start_date="2027-03-08", pins=pins))
    b = next(x for x in r["subjects"] if x["id"] == "s2")
    assert b["placed"] == 40 and r["totals"]["placed_hours"] == 80
    assert r["totals"]["over_hours"] == 16 and "over_pinned" in {x["code"] for x in r["issues"]}


def test_ignored_pins_useless_closures_and_far_pin_are_reported():
    subs = [_subj(1, "A", 1, 1, th=40)]
    st = TimetableSettings(start_date="2027-03-08", closures=[{"date": "2027-03-13", "label": "토요일"}],
                           pins=[SlotPin(date="2027-03-01", slot="am", event="x"), SlotPin(date="2027-05-03", slot="am", event="늦은 일정")])
    r = build(Course(name="c", subjects=subs), _cond(total_hours=40), st)
    codes = {x["code"] for x in r["issues"]}
    assert {"ignored_pin", "useless_closure", "empty_tail"} <= codes


def test_weekend_start_counts_weeks_from_first_training_monday():
    r = build(Course(name="c", subjects=[_subj(1, "A", 1, 1, th=40)]), _cond(total_hours=40),
              TimetableSettings(start_date="2027-03-06"))
    assert _train(r)[0]["date"] == "2027-03-08" and _train(r)[0]["week"] == 1
    assert r["subjects"][0]["shift"] == 0


def test_duplicate_subject_ids_keep_their_hours_and_days_per_week_warning():
    subs = [_subj(1, "A", 1, 1, th=40), _subj(1, "B", 2, 2, pr=40)]
    r = build(Course(name="c", subjects=subs), _cond(total_hours=80, days_per_week=3), TimetableSettings(start_date="2027-03-08"))
    assert r["totals"]["placed_hours"] == 80
    assert {"dup_subject_id", "days_per_week"} <= {x["code"] for x in r["issues"]}


def test_period_end_follows_month_end_rule():
    from app.core.timetable import period_end
    assert period_end(date(2027, 3, 2), 6) == date(2027, 9, 1)
    assert period_end(date(2027, 1, 31), 1) == date(2027, 2, 28)


def test_settings_inherit_lock_snapshot_and_conflict(client, demo_project):
    pid = demo_project
    t = client.get(f"/api/projects/{pid}/versions/1/timetable").json()
    sid = t["courses"][0]["subjects"][0]["id"]
    body = {**t["settings"], "closures": [{"date": "2027-04-15", "label": "개원기념일"}],
            "pins": [{"date": "2027-03-02", "slot": "am", "event": "입교식"}, {"date": "2027-03-03", "slot": "am", "subject_id": sid}]}
    r = client.put(f"/api/projects/{pid}/versions/1/timetable?base=", json=body)
    assert r.status_code == 200
    # 낡은 base로 저장하면 409
    assert client.put(f"/api/projects/{pid}/versions/1/timetable?base=old", json=body).status_code == 409
    # 다른 과정 번호·먼 날짜·오전 시간 ≥ 1일 시간은 422
    for bad in ({"pins": [{"date": "2027-03-03", "slot": "am", "course": 9, "event": "x"}]},
                {"pins": [{"date": "2099-01-01", "slot": "am", "event": "x"}]},
                {"am_hours": 8}, {"observe_optional": ["junk"]}):
        assert client.put(f"/api/projects/{pid}/versions/1/timetable", json={**body, **bad}).status_code == 422, bad

    # 새 버전은 앞 버전 설정을 이어받는다(교과 고정 제외)
    from app import deps
    v1 = deps.store.version(pid, 1)
    deps.store.save_version(v1.model_copy(update={"no": 2, "parent": 1, "approved": None}))
    t2 = client.get(f"/api/projects/{pid}/versions/2/timetable").json()
    assert t2["meta"]["inherited_from"] == 1 and t2["settings"]["closures"][0]["label"] == "개원기념일"
    assert [x.get("event") for x in t2["settings"]["pins"]] == ["입교식"]

    # 승인하면 배치를 얼린다. 조건이 바뀌어도 승인된 배치를 보여 주고 차이를 알린다
    assert client.post(f"/api/projects/{pid}/versions/1/approve", json={"note": "ok"}, headers=H).status_code == 200
    frozen = client.get(f"/api/projects/{pid}/versions/1/timetable").json()["courses"][0]
    proj = client.get(f"/api/projects/{pid}").json()
    cond = {**proj["data"]["conditions"], "months": 5}
    deps.store.update_project(pid, data={"conditions": cond})
    after = client.get(f"/api/projects/{pid}/versions/1/timetable").json()["courses"][0]
    assert after["end_date"] == frozen["end_date"] and after["issues"][0]["code"] == "approved_drift"


def test_provisional_start_is_frozen_on_first_save(client, demo_project):
    pid = demo_project
    from app import deps
    proj = deps.store.project(pid)
    deps.store.update_project(pid, data={"conditions": {**proj["data"]["conditions"], "start_date": None}})
    t = client.get(f"/api/projects/{pid}/versions/1/timetable").json()
    assert t["courses"][0]["provisional_start"]
    r = client.put(f"/api/projects/{pid}/versions/1/timetable?base=", json=t["settings"]).json()
    assert r["settings"]["start_date"] and r["settings"]["start_provisional"] and r["courses"][0]["provisional_start"]


def test_day_parts_merge_two_slots_into_one_day():
    from app.docio.export import day_parts, day_text
    seg = lambda sid, n, h: {"subject_id": sid, "name": n, "hours": h}
    same = {"slots": [{"slot": "am", "hours": 4, "event": None, "segments": [seg("S1", "ROS 2", 4)]},
                      {"slot": "pm", "hours": 4, "event": None, "segments": [seg("S1", "ROS 2", 4)]}]}
    assert day_parts(same) == [{"key": "S1", "name": "ROS 2", "hours": 8, "event": False}] and day_text(same) == "ROS 2"
    mixed = {"slots": [{"slot": "am", "hours": 4, "event": "입교식", "segments": []},
                       {"slot": "pm", "hours": 4, "event": None, "segments": [seg("S1", "ROS 2", 4)]}]}
    assert day_text(mixed) == "[입교식](4h) / ROS 2(4h)"
