"""담당자별 권한 분리 — 역할표(코드)와 API 차단."""

from urllib.parse import quote

from app.core import roles


def H(role: str | None, name: str = "신예은") -> dict:
    h = {"X-Operator": quote(name)}
    if role:
        h["X-Role"] = role
    return h


def test_each_role_has_its_own_permission():
    assert roles.can("staff", "work") and not roles.can("staff", "rules") and not roles.can("staff", "approve")
    assert roles.can("reviewer", "rules") and not roles.can("reviewer", "work") and not roles.can("reviewer", "approve")
    assert roles.can("approver", "approve") and not roles.can("approver", "work") and not roles.can("approver", "rules")


def test_no_role_keeps_legacy_behaviour():
    assert all(roles.can(None, p) for p in ("work", "rules", "approve"))


def test_catalog_lists_three_roles():
    c = roles.catalog()
    assert [r["id"] for r in c["roles"]] == ["staff", "reviewer", "approver"]
    assert roles.holders("approve") == "승인권자"


def test_api_blocks_other_roles(client):
    assert client.get("/api/roles").json()["roles"][0]["label"] == "실무자"
    new = {"mode": "demo", "title": "권한 시험", "preset_id": "kdt_regular"}
    # 과정 만들기는 실무자만
    assert client.post("/api/projects", json=new, headers=H("reviewer")).status_code == 403
    assert client.post("/api/projects", json=new, headers=H("approver")).status_code == 403
    r = client.post("/api/projects", json=new, headers=H("staff"))
    assert r.status_code == 201
    pid = r.json()["id"]
    # 보기는 누구나
    assert client.get(f"/api/projects/{pid}", headers=H("approver")).status_code == 200
    # 규정 확인 관문은 검토자만 — 실무자·승인권자는 403과 안내문
    for role in ("staff", "approver"):
        no = client.post(f"/api/projects/{pid}/rules/confirm", headers=H(role))
        assert no.status_code == 403 and "검토자" in no.json()["detail"]
    # 승인은 승인권자만(권한 검사가 버전 확인보다 먼저다)
    for role in ("staff", "reviewer"):
        no = client.post(f"/api/projects/{pid}/versions/1/approve", json={"note": ""}, headers=H(role))
        assert no.status_code == 403 and "승인권자" in no.json()["detail"]
    assert client.post(f"/api/projects/{pid}/versions/1/approve", json={"note": ""},
                       headers=H("approver")).status_code != 403
    # 없는 역할은 거부
    assert client.post(f"/api/projects/{pid}/rules/confirm", headers=H("boss")).status_code == 400


def test_gate_record_keeps_role(client):
    pid = client.post("/api/projects", json={"mode": "demo", "title": "기록 시험", "preset_id": "kdt_regular"},
                      headers=H("staff")).json()["id"]
    assert client.post(f"/api/projects/{pid}/rules/preset-only", headers=H("staff")).status_code == 200
    ok = client.post(f"/api/projects/{pid}/rules/confirm", headers=H("reviewer"))
    if ok.status_code == 200:      # 남은 결정이 없을 때만 관문이 열린다
        assert ok.json()["gates"][-1]["by"] == "신예은 (검토자)"


def test_turn_tells_whose_turn_it_is():
    assert roles.turn({"step": "rules", "tone": "gate"}) == "rules"          # 규정 확인 관문 → 검토자
    assert roles.turn({"step": "rules", "tone": "act"}) == "work"            # 규정 뽑기 → 실무자
    assert roles.turn({"step": "approve", "tone": "gate"}) == "approve"      # 승인 → 승인권자
    assert roles.turn({"step": "revise", "tone": "gate"}) == "work"          # 수정 → 실무자
    assert roles.turn({"step": None, "tone": "wait"}) is None
    assert roles.turn({"step": "exports", "tone": "done"}) is None


def test_project_list_carries_turn(client):
    client.post("/api/projects", json={"mode": "live", "title": "차례 시험", "preset_id": "kdt_regular"}, headers=H("staff"))
    rows = [r for r in client.get("/api/projects?mode=live").json() if r["title"] == "차례 시험"]
    assert rows and rows[0]["next_action"]["perm"] == "work"                 # 공고 올리기는 실무자 차례


def test_templates_and_timetable_follow_roles(client):
    # 사업 템플릿은 검토자만 고친다(권한 검사가 내용 검사보다 먼저다)
    new = {"id": "role_probe", "name": "권한 시험"}
    for role in ("staff", "approver"):
        no = client.post("/api/templates", json=new, headers=H(role))
        assert no.status_code == 403 and "검토자" in no.json()["detail"]
    assert client.post("/api/templates", json=new, headers=H("reviewer")).status_code != 403
    assert client.get("/api/templates", headers=H("staff")).status_code == 200      # 보기는 누구나
    # 일차별 편성표는 실무자만 고친다
    for role in ("reviewer", "approver"):
        assert client.put("/api/projects/none/versions/1/timetable", json={}, headers=H(role)).status_code == 403
    assert client.put("/api/projects/none/versions/1/timetable", json={}, headers=H("staff")).status_code != 403
