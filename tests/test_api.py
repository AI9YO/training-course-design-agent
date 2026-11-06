import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UCA_DB", str(tmp_path / "app.db"))
    import importlib

    import app.config
    import app.main
    importlib.reload(app.config)
    importlib.reload(app.main)
    return TestClient(app.main.app)


def test_index_and_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json()["provider"] == "mock"


def test_presets(client):
    ids = {p["id"] for p in client.get("/api/presets").json()}
    assert len(ids) == 7 and "kdt_8" in ids
    assert client.get("/api/presets/none").status_code == 404


def test_check_with_demo_sample(client):
    s = client.get("/api/samples/demo").json()
    r = client.post("/api/rules/check", json={"notice_text": s["notice_text"], "curriculum_f3": s["curriculum_f3"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["report"]["required_violations"] == 6
    assert "F1-07" in body["groups"]["conflict"]
    led = client.get("/api/ledger?project=demo").json()
    assert len(led["calls"]) == 1


def test_check_needs_curriculum(client):
    assert client.post("/api/rules/check", json={"notice_text": "x"}).status_code == 422
