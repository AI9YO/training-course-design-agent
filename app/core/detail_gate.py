"""c5b 상세 설계 코드 관문 — LLM 없음 (p1).

1. 단원 시간 합 = 교과 시간 (다르면 `편성 이탈`)
2. 모든 KC가 어느 단원에서든 다뤄짐
3. 모든 목표에 기여하는 KC가 있음
4. 단원의 KC id가 실제 KC 목록에 있음
"""

from __future__ import annotations

from app.core.models import Curriculum

KIND = {"이론": "theory", "실습": "practice", "프로젝트": "project"}


def gate(cur: Curriculum, detail: dict) -> dict:
    subjects = {s.name: s for c in cur.courses for s in c.subjects}
    kc_ids = {k["id"] for k in detail["kcs"]}
    mismatch, unknown, covered, notes = [], [], set(), []
    for name, s in subjects.items():
        u = detail["units"].get(name)
        if u is None:
            mismatch.append({"subject": name, "schedule": s.hours.total, "units": 0})
            continue
        total = sum(x["hours"] for x in u["units"])
        if abs(total - s.hours.total) > 1e-9:
            mismatch.append({"subject": name, "schedule": s.hours.total, "units": total})
        for x in u["units"]:
            for k in x["kc_ids"]:
                (covered.add(k) if k in kc_ids else unknown.append(f"{name}: {k}"))
        if u.get("deviation"):
            notes.append(f"{name}: {u['deviation']}")
    goals_without = [i + 1 for i in range(len(detail["goals"]))
                     if not any(i + 1 in k.get("goal_ids", []) for k in detail["kcs"])]
    uncovered = sorted(kc_ids - covered)
    return {"ok": not (mismatch or uncovered or goals_without or unknown), "deviation": bool(mismatch),
            "hour_mismatch": mismatch, "uncovered_kcs": uncovered, "goals_without_kc": goals_without,
            "unknown_kcs": unknown, "notes": notes}


def fit_units(cur: Curriculum, detail: dict) -> dict:
    """편성 이탈 해결 ②: 상세 설계를 편성표에 맞춘다 — 단원 시간을 비례 조정(정수, 합계 보정)."""
    out = {**detail, "units": {k: {**v, "units": [dict(x) for x in v["units"]]} for k, v in detail["units"].items()}}
    for c in cur.courses:
        for s in c.subjects:
            u = out["units"].get(s.name)
            if not u or not u["units"]:
                continue
            total = sum(x["hours"] for x in u["units"])
            target = round(s.hours.total)
            if total == target or total == 0:
                continue
            for x in u["units"]:
                x["hours"] = max(1, int(x["hours"] * target / total))
            diff = target - sum(x["hours"] for x in u["units"])
            u["units"][max(range(len(u["units"])), key=lambda i: u["units"][i]["hours"])]["hours"] += diff
            u["deviation"] = ""
    return out


def schedule_from_units(cur: Curriculum, detail: dict) -> Curriculum:
    """편성 이탈 해결 ①: 편성표에 반영 — 교과의 이론·실습·프로젝트 시간을 단원 합으로 바꾼다(원격은 집체로 흡수)."""
    out = cur.model_copy(deep=True)
    for c in out.courses:
        for s in c.subjects:
            u = detail["units"].get(s.name)
            if not u:
                continue
            sums = {"theory": 0.0, "practice": 0.0, "project": 0.0}
            for x in u["units"]:
                sums[KIND.get(x["kind"], "practice")] += x["hours"]
            remote = s.hours.remote_live + s.hours.remote_async
            s.hours.theory, s.hours.practice, s.hours.project = sums["theory"], sums["practice"], sums["project"]
            total = sum(sums.values())
            if remote > total:
                s.hours.remote_live, s.hours.remote_async = total, 0
            s.hours.onsite = total - s.hours.remote_live - s.hours.remote_async
    return out
