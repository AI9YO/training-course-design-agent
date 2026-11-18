"""둘러보기 안내 과정 (app/tour.py · data/tour)."""

import re

from app import tour
from app.store.db import Store


def test_seed_adds_demo_copies_once_and_versions_load(tmp_path):
    st = Store(tmp_path / "app.db")
    added = tour.seed(st)
    assert sorted(added) == ["p_tour_game", "p_tour_physical"]
    assert tour.seed(st) == []                                   # 이미 있으면 그대로 (둘러보기에서 바꾼 것을 덮지 않음)
    assert {p["id"] for p in st.projects("demo")} == set(added) and st.projects("live") == []
    game = st.versions("p_tour_game")
    assert [v.no for v in game] == [1, 2, 3, 4, 5, 6]
    assert not game[4].verdict.passed and game[5].verdict.passed and game[5].verdict.coverage
    assert game[2].diagnosis["next"] == "conditions"
    v = st.version("p_tour_physical", 1)
    thread = next(d["thread"] for d in v.debates if d.get("thread"))
    assert thread["status"] == "agreed"
    assert st.docs("p_tour_physical") and all(d["id"].startswith("d_t") for d in st.docs("p_tour_physical"))


def test_every_stage_opens_an_existing_screen(tmp_path):
    st = Store(tmp_path / "app.db")
    tour.seed(st)
    view = tour.view()
    assert len(view["stages"]) >= 10
    for s in view["stages"]:
        assert s["title"] and s["problem"] and s["decision"] and s["look"] and s["branch"]
        m = re.fullmatch(r"#/p/(p_tour_\w+)/(\w+)(?:/v(\d+))?", s["href"])
        if not m:
            assert s["href"].startswith("#/templates/")
            continue
        assert st.project(m[1]) is not None, s["id"]
        if m[3]:
            assert st.version(m[1], int(m[3])) is not None, s["id"]
