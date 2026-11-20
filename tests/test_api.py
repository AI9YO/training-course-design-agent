import json

from app.agents.notice_rules import f1_ko_to_en
from tests.conftest import SAMPLES


def test_live_page_and_demo_page(client):
    assert client.get("/").status_code == 200
    assert client.get("/demo").status_code == 200


def test_health_reports_claude(client, monkeypatch):
    import app.main
    monkeypatch.setattr(app.main, "claude_status", lambda: {"installed": True, "logged_in": True})
    assert client.get("/api/health").json()["claude"]["logged_in"] is True


def test_presets(client):
    ids = {p["id"] for p in client.get("/api/presets").json()}
    assert len(ids) == 8 and {"kdt_8", "knewdeal"} <= ids
    assert client.get("/api/presets/none").status_code == 404


def _demo_body(client, mode):
    s = client.get("/api/samples/demo").json()
    return {"mode": mode, "notice_text": s["notice_text"], "curriculum_f3": s["curriculum_f3"]}


def test_demo_mode_uses_fixed_response(client):
    r = client.post("/api/rules/check", json=_demo_body(client, "demo"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["report"]["required_violations"] == 6
    assert "F1-07" in body["groups"]["conflict"]
    calls = client.get("/api/ledger?project=demo").json()["calls"]
    assert len(calls) == 1 and calls[0]["provider"] == "mock"


def test_live_mode_calls_claude_headless_not_mock(client, monkeypatch):
    seen = []

    class R:
        stdout = json.dumps({"is_error": False, "total_cost_usd": 0.05, "duration_ms": 1000,
                             "structured_output": f1_ko_to_en(json.loads((SAMPLES / "f1_notice_rules_mock.json").read_text()))})
        stderr = ""

    def fake_run(cmd, **kw):
        seen.append(cmd)
        return R()

    monkeypatch.setattr("subprocess.run", fake_run)
    r = client.post("/api/rules/check", json=_demo_body(client, "live"))
    assert r.status_code == 200, r.text
    assert seen and seen[0][:2] == ["claude", "-p"]
    calls = client.get("/api/ledger?project=live").json()["calls"]
    assert calls[0]["provider"] == "claude_cli" and calls[0]["cost_usd"] == 0.05


def test_live_mode_error_is_shown(client, monkeypatch):
    def missing(cmd, **kw):
        raise FileNotFoundError

    monkeypatch.setattr("subprocess.run", missing)
    r = client.post("/api/rules/check", json=_demo_body(client, "live"))
    assert r.status_code == 502 and "설치" in r.json()["detail"]


def test_check_validation(client):
    assert client.post("/api/rules/check", json={"notice_text": "x"}).status_code == 422
    body = _demo_body(client, "demo") | {"notice_text": "  "}
    assert client.post("/api/rules/check", json=body).status_code == 422


def test_basic_auth_when_configured(tmp_path, monkeypatch):
    import base64
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("UCA_DB", str(tmp_path / "a.db"))
    monkeypatch.setenv("UCA_BASIC_AUTH", "ops:s3cret")
    import app.api.projects
    import app.config
    import app.deps
    import app.main
    for m in (app.config, app.deps, app.api.projects, app.main):
        importlib.reload(m)
    c = TestClient(app.main.app)
    assert c.get("/api/presets").status_code == 401
    good = {"Authorization": "Basic " + base64.b64encode(b"ops:s3cret").decode()}
    assert c.get("/api/presets", headers=good).status_code == 200
    monkeypatch.delenv("UCA_BASIC_AUTH")
    importlib.reload(app.config)
    importlib.reload(app.main)


def test_static_revalidates(client):
    assert client.get("/static/js/app.js").headers["cache-control"] == "no-cache"
    assert client.get("/").headers["cache-control"] == "no-cache"


def test_oversized_request_rejected_early(client):
    r = client.post("/api/projects/x/docs/text", content=b"{}",
                    headers={"Content-Type": "application/json", "Content-Length": str(30 * 1024 * 1024)})
    assert r.status_code == 413


def test_intro_landing_page(client):
    r = client.get("/intro")
    assert r.status_code == 200 and "훈련과정 설계 에이전트" in r.text and r.headers["cache-control"] == "no-cache"
    for path in ("/static/styles/landing.css", "/static/js/landing.js"):
        assert client.get(path).status_code == 200, path


def test_domains_listed_and_project_domain_checked(client):
    ds = {d["id"]: d for d in client.get("/api/domains").json()}
    assert {"game_dev", "physical_ai"} <= set(ds) and ds["physical_ai"]["name"]
    assert not any(k.startswith(".") for k in ds)
    r = client.post("/api/projects", json={"title": "분야 테스트", "preset_id": "knewdeal", "domain_id": "physical_ai"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["domain_id"] == "physical_ai"
    assert client.get(f"/api/projects/{pid}").json()["domain_id"] == "physical_ai"
    bad = client.post("/api/projects", json={"title": "x", "preset_id": "knewdeal", "domain_id": "nope"})
    assert bad.status_code == 422
