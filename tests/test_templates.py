"""템플릿(사업 프리셋) 관리: 기본판 → 저장(새 판) → 기록·비교·추적·충돌·보관·사용 과정."""

from app.core.models import RulePreset
from app.core.rules.catalog import builtin_ids, load_builtin
from app.core.rules.template_ops import check_template, diff_templates, trace


def test_builtin_presets_link_every_evidence_to_a_source():
    for pid in builtin_ids():
        t = load_builtin(pid)
        chk = check_template(t)
        assert chk["errors"] == [], (pid, chk["errors"])
        assert all(e.source_id for r in t.rules for e in r.evidence), pid


def test_knewdeal_preset_is_primary_sourced():
    t = load_builtin("knewdeal")
    assert {s.grade for s in t.sources} == {"1차"}
    assert any(s.number == "고용노동부 공고 제2026-238호" for s in t.sources)
    by = {r.id: r for r in t.rules}
    assert by["knewdeal-01"].condition.value == 400
    assert by["knewdeal-04"].condition.metric == "remote_realtime_ratio"
    assert check_template(t)["warnings"] == []


def test_check_catches_bad_metric_and_dangling_source():
    t = load_builtin("knewdeal").model_copy(deep=True)
    t.rules[0].condition.metric = "no_such_metric"
    t.rules[1].evidence[0].source_id = "missing"
    errs = check_template(t)["errors"]
    assert any("no_such_metric" in e for e in errs)
    assert any("missing" in e for e in errs)


def test_check_rejects_script_urls():
    t = load_builtin("knewdeal").model_copy(deep=True)
    t.sources[0].url = "javascript:alert(1)"
    t.rules[0].evidence[0].url = " JavaScript:alert(1)"
    errs = check_template(t)["errors"]
    assert sum("http" in e for e in errs) == 2


def test_diff_and_trace():
    a = load_builtin("knewdeal")
    b = a.model_copy(deep=True)
    b.rules[0].condition.value = 450
    b.rules = b.rules[:-1]
    d = diff_templates(a, b)
    assert [c["id"] for c in d["rules"]["changed"]] == ["knewdeal-01"]
    assert [x["id"] for x in d["rules"]["removed"]] == ["knewdeal-15"]
    tr = trace(a)
    assert len(tr["by_source"]["knd_notice_2026_238"]) >= 10 and tr["unlinked"] == []


def test_api_save_history_diff_conflict_archive_usage(client):
    lst = client.get("/api/templates").json()
    assert any(x["id"] == "knewdeal" and x["rev"] == 0 for x in lst)

    d = client.get("/api/templates/knewdeal").json()
    t = d["template"]
    assert d["history"][-1]["rev"] == 0 and d["check"]["errors"] == []

    # 과정을 만들면 그때의 판이 남는다
    pid = client.post("/api/projects", json={"title": "추적 확인", "preset_id": "knewdeal"}).json()["id"]

    t["rules"][0]["condition"]["value"] = 420
    r = client.put("/api/templates/knewdeal", json={"template": t, "base_rev": 0, "note": "2027 공고 반영 시험",
                                                    "author": "테스터"})
    assert r.status_code == 200 and r.json()["rev"] == 1 and "규칙 수정 1" in r.json()["summary"]

    # 같은 판을 기준으로 또 저장하면 충돌
    assert client.put("/api/templates/knewdeal", json={"template": t, "base_rev": 0, "note": "늦은 저장"}).status_code == 409

    # 오류가 있으면 저장하지 않는다
    bad = {**t, "rules": [{**t["rules"][0], "condition": {**t["rules"][0]["condition"], "metric": "nope"}}]}
    assert client.put("/api/templates/knewdeal", json={"template": bad, "base_rev": 1, "note": "잘못"}).status_code == 422

    d = client.get("/api/templates/knewdeal").json()
    assert d["template"]["rules"][0]["condition"]["value"] == 420
    assert [h["rev"] for h in d["history"]] == [1, 0] and d["history"][0]["author"] == "테스터"
    assert d["usage"][0]["id"] == pid and d["usage"][0]["rev"] == 0
    df = client.get("/api/templates/knewdeal/diff?a=0&b=1").json()
    assert df["rules"]["changed"][0]["fields"][0]["field"] == "condition"
    assert client.get("/api/presets/knewdeal").json()["rules"][0]["condition"]["value"] == 420

    # 복사 → 새 템플릿, 보관하면 새 과정 목록에서 빠진다
    r = client.post("/api/templates", json={"id": "knewdeal_2027", "name": "K-뉴딜 2027 초안", "copy_from": "knewdeal"})
    assert r.status_code == 201
    new = RulePreset.model_validate(client.get("/api/templates/knewdeal_2027").json()["template"])
    assert new.rules[0].id == "knewdeal_2027-01" and len(new.sources) == 2
    assert client.post("/api/templates/knewdeal_2027/archive",
                       json={"archived": True, "note": "시험 끝"}).status_code == 200
    assert "knewdeal_2027" not in [p["id"] for p in client.get("/api/presets").json()]
    assert client.get("/api/templates/knewdeal/export").json()["id"] == "knewdeal"


def test_builtin_quotes_match_archived_source_text():
    """근거 문서에 보관 파일(data/regulations/)이 있으면, 그 문서를 인용한 문장이 원문에 그대로 있어야 한다(공백 무시)."""
    import re
    from functools import cache

    from pypdf import PdfReader

    from app.config import DATA

    norm = lambda s: re.sub(r"\s+", "", s)

    @cache
    def text(name: str) -> str:
        p = DATA / "regulations" / name
        if p.suffix == ".pdf":
            return norm("".join(pg.extract_text() or "" for pg in PdfReader(p).pages))
        return norm(p.read_text(encoding="utf-8"))

    checked = 0
    for pid in builtin_ids():
        t = load_builtin(pid)
        files = {s.id: s.file for s in t.sources if s.file}
        for r in t.rules:
            for e in r.evidence:
                name = files.get(e.source_id)
                if not name or e.quote == next(s.title for s in t.sources if s.id == e.source_id):
                    continue
                body = text(name)
                if e.source_id == "card_reg_2026_39":          # 별표는 법제처 전문 텍스트에 있다
                    body += text("card_reg_2026_39_fulltext.txt")
                assert norm(e.quote) in body, (pid, r.id, e.quote)
                checked += 1
    assert checked >= 60


def test_check_rejects_bad_condition_values():
    t = load_builtin("knewdeal").model_copy(deep=True)
    t.rules[0].condition.value = ""                       # 숫자 아님
    t.rules[1].condition.op, t.rules[1].condition.value = "between", [3]
    errs = check_template(t)["errors"]
    assert any("knewdeal-01" in e and "숫자" in e for e in errs)
    assert any("knewdeal-02" in e and "between" in e for e in errs)


def test_engine_compare_never_raises():
    from app.core.rules.engine import compare
    assert compare(400, ">=", "") is None and compare(400, "between", [400]) is None


def test_api_guards(client):
    import json as _json

    from app.core.rules.catalog import builtin_sha
    assert client.post("/api/templates", json={"id": "meta", "name": "x"}).status_code == 422
    assert client.post("/api/templates", json={"id": "evil_copy", "name": "x",
                                               "copy_from": "../../../../etc/x"}).status_code == 404
    t = client.get("/api/templates/knewdeal").json()["template"]
    t["rules"][0]["condition"]["value"] = ""
    assert client.put("/api/templates/knewdeal", json={"template": t, "base_rev": 0, "note": "빈 값"}).status_code == 422
    # 저장 때 기본판 파일 해시를 남기고, 파일이 그대로면 '파일 바뀜'이 아니다
    t["rules"][0]["condition"]["value"] = 410
    assert client.put("/api/templates/knewdeal", json={"template": t, "base_rev": 0, "note": "정상"}).status_code == 200
    import app.deps
    row = app.deps.templates.latest("knewdeal")
    assert row["file_sha"] == builtin_sha("knewdeal")
    assert client.get("/api/templates/knewdeal").json()["brief"]["file_changed"] is False
    with app.deps.templates._c() as c:                    # 파일이 바뀐 상황을 흉내 낸다
        c.execute("UPDATE template_revisions SET file_sha='old' WHERE template_id='knewdeal'")
    assert client.get("/api/templates/knewdeal").json()["brief"]["file_changed"] is True
    assert _json.loads(row["body"])["id"] == "knewdeal"
