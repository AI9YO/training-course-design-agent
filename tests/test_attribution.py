"""출처 추적: 편성표 문장이 채용 시장·NCS·설계 의도 중 어디서 왔는지 단어 겹침으로 센다."""

from app.eval import attribution as at

CODE = "2001070304_19v1"          # 인공지능 데이터 전처리 (정제·통합·변환·축소)


def _cur(objectives, subject="데이터 전처리", plan=None):
    return {"courses": [{"subjects": [{"name": subject, "objectives": objectives, "topics": []}]}],
            "plan": plan or {"trend_decisions": [{"item": "PyTorch", "decision": "반영", "written_as": "PyTorch"},
                                                 {"item": "CUDA", "decision": "반영 안 함"}]}}


def test_tokens_drop_particles_and_common_words():
    assert at.tokens("데이터를 정제하고 모델을 학습한다") == ["데이터", "정제", "모델"]
    assert "ai" not in at.tokens("AI 서비스")


def test_vocab_keeps_only_source_specific_words():
    voc = at.vocab({"trend": ["PyTorch 데이터"], "ncs": ["데이터 정제"], "intent": ["문제 발굴"]})
    assert voc["trend"] == {"pytorch"} and voc["ncs"] == {"정제"}      # 두 자료에 다 있는 '데이터'는 뺀다
    assert "cuda" not in at.vocab(at.source_texts(_cur([])["plan"], [], ""))["trend"]   # 반영 안 함은 자료가 아니다


def test_version_attribution_primary_and_control():
    trace = [{"tool": "get_ncs_unit", "ok": True, "args": {"codes": [CODE, "없는코드"]}}]
    cur = _cur(["정제 보고서를 작성하고 데이터 통합 결과를 검증한다", "PyTorch로 신경망을 학습한다", "팀 회고를 한다"])
    r = at.version_attribution(cur, trace, "현업 문제를 발굴한다", control_codes=[CODE])
    assert r["ncs_codes"] == [CODE]
    prim = [x["primary"] for x in r["rows"]["objectives"]]
    assert prim == ["ncs", "trend", "none"]
    assert abs(sum(r["all"]["primary"].values()) - 1) < 1e-6

    off = at.version_attribution(cur, [], "현업 문제를 발굴한다", control_codes=[CODE])   # NCS를 안 본 버전
    assert off["ncs_codes"] == [] and off["by_part"]["objectives"]["primary"]["ncs"] == 0
    assert off["ncs_control"]["all"] > 0                          # 같은 잣대로 재면 우연히 겹친 만큼은 나온다


def test_attribution_api(client, monkeypatch):
    from app import config, deps
    from app.core.models import Curriculum, Version

    monkeypatch.setattr(config, "EVAL_API", True)
    pid = client.post("/api/projects", json={"title": "출처 추적", "preset_id": "knewdeal"}).json()["id"]
    cur = Curriculum.model_validate({"courses": [{"name": "과정", "subjects": [
        {"name": "데이터 전처리", "objectives": ["정제 보고서를 작성한다"]}]}]})
    deps.store.save_version(Version(project_id=pid, no=1, curriculum=cur,
                                    agent_trace=[{"tool": "get_ncs_unit", "ok": True, "args": {"codes": [CODE]}}]))
    deps.store.save_version(Version(project_id=pid, no=2, curriculum=cur))
    r = client.post("/api/eval/attribution", json={"project_id": pid, "versions": [1, 2]})
    assert r.status_code == 200, r.text
    v1, v2 = r.json()["results"]
    assert v1["ncs_codes"] == [CODE] and v2["ncs_codes"] == [] and "rows" not in v1
    assert "primary" in r.json()["guide"] and "ncs_control" in r.json()["guide"]      # 읽는 법이 같이 온다
    assert v2["ncs_control"]["codes"] == [CODE]                  # 끈 버전도 켠 버전이 본 묶음으로 잰다
    assert client.post("/api/eval/attribution", json={"project_id": pid, "versions": [9]}).status_code == 404


def test_ncs_common_words_and_stemming():
    common = at.ncs_common_words()
    assert {"모델", "데이터", "분석"} <= common and "정제" not in common     # NCS 어디에나 나오는 말은 출처를 못 가린다
    assert at.tokens("정제할 수 있다 분석된 결과") == ["정제", "분석"]       # 정제할·분석된 → 정제·분석 (결과는 흔한 말)
