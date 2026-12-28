from app.eval import model_selection as ms


def _sub(name, ws, we, h, track="common", **kw):
    return {"name": name, "track": track, "week_start": ws, "week_end": we,
            "hours": {"theory": 0, "practice": h, "project": 0}, "objectives": ["목표"], **kw}


def _cur(subs):
    return {"courses": [{"daily_hours": 8, "days_per_week": 5, "subjects": subs}]}


def test_render_and_link_summary():
    cur = _cur([_sub("파이썬 기초", 1, 1, 40, topics=["pandas"]),
                _sub("시계열 예측", 2, 2, 40),
                _sub("팀 프로젝트", 3, 4, 80, track="capstone",
                     project_plan={"milestones": [{"weeks": "1", "goal": "데이터 정제", "output": "정제 데이터"}],
                                   "deliverables": ["예측표"], "rubric": [{"name": "정확도", "points": 10, "good": "MAPE 10% 이하"}]})])
    subjects, projects = ms.render(cur)
    assert "파이썬 기초" in subjects and "팀 프로젝트" not in subjects and "시간" not in subjects + projects
    assert "마일스톤" in projects and "예측표" in projects and "MAPE" in projects
    jm = ms.ModelSelectionJudgement.model_validate({
        "subject_links": [{"subject": "파이썬 기초", "linked": True, "evidence": ["pandas → 데이터 정제"], "reason": "r"}],
        "untaught_in_project": ["MAPE"], "self_directed": {"verdict": "충족", "reason": "r"}})
    s = ms.link_summary(cur, jm)
    assert s["judged"] == 1 and s["missing"] == 1 and s["link_rate"] == 1.0 and s["untaught_in_project"] == ["MAPE"]
    _, system, request = ms.load()
    assert "{subjects}" in request and "subject_links" in system
