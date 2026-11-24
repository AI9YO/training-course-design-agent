"""Phase 1 설계 루프 통합 테스트 (시연 모드 = 고정 응답): 서류 → 규정 → 조건 → 생성·검증 → 수정 → 승인 → 내보내기."""

import io
import time

from openpyxl import load_workbook

from tests.conftest import SAMPLES

H = {"X-Operator": "%EA%B9%80%EC%9A%B4%EC%98%81"}   # '김운영' URL 인코딩


def wait(client, job, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        j = client.get(f"/api/jobs/{job['id']}").json()
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.05)
    raise AssertionError("작업이 끝나지 않음")


def test_full_design_loop_demo(quick_client):
    client = quick_client
    p = client.post("/api/projects", json={"mode": "demo", "title": "게임 프로그래머 과정"}).json()
    pid = p["id"]

    # ① 서류: 붙여넣기 + 파일 업로드
    notice = (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")
    assert client.post(f"/api/projects/{pid}/docs/text", json={"text": notice}).status_code == 201
    r = client.post(f"/api/projects/{pid}/docs", files={"file": ("memo.txt", "참고 메모".encode())},
                    data={"kind": "other"})
    assert r.status_code == 201 and r.json()["source_format"] == "text"
    bad = client.post(f"/api/projects/{pid}/docs", files={"file": ("x.exe", b"MZ")})
    assert bad.status_code == 422

    # 관문 순서 강제: 규정 확인 전에는 조건·생성 불가
    assert client.post(f"/api/projects/{pid}/generate").status_code == 409

    # ② 규정 추출 → 결정 → 관문
    j = wait(client, client.post(f"/api/projects/{pid}/rules/extract").json())
    assert j["status"] == "done", j
    proj = client.get(f"/api/projects/{pid}").json()
    assert proj["blockers"] and client.post(f"/api/projects/{pid}/rules/confirm").status_code == 409
    for rid in proj["blockers"]:
        rule = next(r for r in proj["rules"] if r["id"] == rid)
        decision = "apply" if rule["merge_flag"] == "conflict" else "exclude"
        assert client.post(f"/api/projects/{pid}/rules/{rid}/decision", json={"decision": decision},
                           headers=H).status_code == 200
    proj = client.post(f"/api/projects/{pid}/rules/confirm", headers=H).json()
    assert proj["status"] == "rules_confirmed" and proj["gates"][-1]["by"] == "김운영"

    # ③ 조건 (시연 기본값) + 실행 전 점검·예상 비용
    d = client.get(f"/api/projects/{pid}/conditions/defaults").json()
    assert len(d["roster"]) == 4 and d["conditions"]["total_hours"] == 920
    # 서류에서 자동으로 채운 칸: 인용이 원문과 맞는 것만, 범위는 조건으로만
    pf = d["prefill"]
    assert pf["days_per_week"]["value"] == 5 and pf["class_size"]["value"] == 30 and pf["min_project_ratio"]["value"] == 0.3
    assert pf["total_hours"]["value"] is None and pf["total_hours"]["constraint"] == "800~1,000시간"
    assert "job_code" not in pf                                    # 서류에 없는 인용 → 버림
    assert d["conditions"]["class_size"] == 30
    r = client.put(f"/api/projects/{pid}/conditions", json={"conditions": d["conditions"], "roster": d["roster"],
                                                             "runs": 2, "threshold": 3.0}).json()
    assert not [x for x in r["preflight"] if x["level"] == "fail"], r["preflight"]
    assert r["estimate"]["calls"]["persona"] == 8

    # ④ 생성·검증
    j = wait(client, client.post(f"/api/projects/{pid}/generate").json())
    assert j["status"] == "done", j
    v1 = client.get(f"/api/projects/{pid}/versions/1").json()
    assert v1["status"] == "validated" and len(v1["persona_results"]) == 4
    assert v1["persona_results"][0]["runs"] == 2
    assert v1["verdict"]["rules"]["passed"], v1["verdict"]["rules"]
    assert v1["review"]["expected_total"] == 68 and "참고용" in v1["verdict"]["review_score"]
    assert v1["instructions"] and v1["findings"]
    assert v1["intent_check"]["reflection"] == "partial"                 # [I] 의도 대조
    assert any("의도 때문에 생긴 부담" in f["tags"] for f in v1["findings"])
    assert all(any(t.startswith("근거 ") for t in f["tags"]) for f in v1["findings"])   # d1 근거 순위

    # [J] 조건 맞춤 추천은 suggested 상태로만 온다
    sg = client.post(f"/api/projects/{pid}/personas/suggest", json={"conditions": d["conditions"], "roster": d["roster"]}).json()
    assert sg and all(x["status"] == "suggested" and x["origin"] == "condition" for x in sg)
    assert all("rationale" not in c["user"] for c in [])  # 자리: p3는 아래 별도 테스트

    # ⑤ 에이전트 토론 (방향 충돌 → 합의)
    dbt = next(d for d in v1["debates"] if d["trigger"] == "direction")
    j = wait(client, client.post(f"/api/projects/{pid}/versions/1/debates/{dbt['id']}").json())
    assert j["status"] == "done", j
    th = next(d for d in client.get(f"/api/projects/{pid}/versions/1").json()["debates"] if d["id"] == dbt["id"])["thread"]
    assert th["status"] == "agreed" and "4시간" in th["result"]["proposal"]
    assert [c["kind"] for c in th["comments"]][:3] == ["claim", "claim", "claim"]

    # ⑤ 수정: 지시 1개 + 자연어 지시
    j = wait(client, client.post(f"/api/projects/{pid}/versions/1/revise",
                                 json={"accepted": ["i1"], "free_text": "포트폴리오 주차에 모의 면접 포함"}, headers=H).json())
    assert j["status"] == "done", j
    v2 = client.get(f"/api/projects/{pid}/versions/2").json()
    assert v2["origin"] == "feedback_applied" and v2["parent"] == 1 and v2["change_summary"]
    v1b = client.get(f"/api/projects/{pid}/versions/1").json()
    assert {i["id"]: i["status"] for i in v1b["instructions"]}["i1"] == "applied"

    # Phase 3 학습 시뮬레이션: 앞 2교과 × 명단 4명, 교차 검사 포함
    j = wait(client, client.post(f"/api/projects/{pid}/versions/2/simulate", json={"subjects": 2, "cross_check": True}).json())
    assert j["status"] == "done", j
    sim = client.get(f"/api/projects/{pid}").json()["data"]["simulations"]["2"]
    assert len(sim["rows"]) == 8 and sim["compare"]["compared"] >= 1
    gates = {g["id"]: g["status"] for g in sim["verdict"]["gates"]}
    assert gates["G4"] == "보류" and gates["G8"] == "보류" and sim["matrix"]["action"]
    assert len(client.get(f"/api/projects/{pid}/versions/2/learning-runs").json()) == 8
    assert client.get(f"/player/{pid}/2").status_code == 200
    pl = client.get(f"/api/player/{pid}/2").json()
    assert len(pl["subjects"]) >= 2 and "verdict" not in str(pl.keys())

    # c5b 상세화 → 편성 이탈 → 상세를 편성에 맞춤
    j = wait(client, client.post(f"/api/projects/{pid}/versions/2/detail").json())
    assert j["status"] == "done" and j["result"]["deviation"] is True, j
    dn = j["result"]["version"]
    vd_ = client.get(f"/api/projects/{pid}/versions/{dn}").json()
    assert vd_["depth"] == "detailed" and vd_["verdict"] == v2["verdict"]          # 편성 그대로 → 검증 재사용
    assert vd_["detail"]["gate"]["hour_mismatch"][0]["subject"].startswith("C#")
    r = client.post(f"/api/projects/{pid}/versions/{dn}/detail/resolve", json={"choice": "fit_detail"}).json()
    assert r["gate"]["deviation"] is False

    # ⑥ 승인 + 내보내기
    ok = client.post(f"/api/projects/{pid}/versions/2/approve", json={"note": "시연 승인"}, headers=H)
    assert ok.status_code == 200 and ok.json()["approved"]["by"] == "김운영"
    assert client.get(f"/api/projects/{pid}").json()["status"] == "approved"
    csv = client.get(f"/api/projects/{pid}/versions/2/export.csv")
    assert csv.status_code == 200 and "교과" in csv.content.decode("utf-8-sig")
    xl = client.get(f"/api/projects/{pid}/versions/2/export.xlsx")
    wb = load_workbook(io.BytesIO(xl.content))
    assert wb.sheetnames == ["편성표", "일차별 편성표", "훈련일 목록", "규정 검사", "페르소나 평가", "판정", "지적"]

    # ⑧ 제출 서류 초안 + 제출 전 확인 목록 + DOCX
    j = wait(client, client.post(f"/api/projects/{pid}/versions/2/documents").json())
    assert j["status"] == "done", j
    dr = client.get(f"/api/projects/{pid}/versions/2/documents").json()
    assert set(dr["blocks"]) >= {"overview", "structure", "employment"}
    assert "협약 기업 이름과 과제 내용" in dr["operator_needed"] and "기관 현황과 최근 실적" in dr["operator_needed"]
    dx = client.get(f"/api/projects/{pid}/versions/2/documents.docx")
    assert dx.status_code == 200 and dx.content[:2] == b"PK"
    from docx import Document
    text = "\n".join(p_.text for p_ in Document(io.BytesIO(dx.content)).paragraphs)
    assert "제출 전 확인 목록" in text and "[확인 필요: 교사 이름·경력·자격]" in text
    pp = client.get(f"/api/projects/{pid}/versions/2/documents.pptx")
    from pptx import Presentation
    deck = Presentation(io.BytesIO(pp.content))
    titles = [sl.shapes.title.text for sl in deck.slides if sl.shapes.title is not None]
    assert "주차별 편성 흐름" in titles and any(t.startswith("발표 전 확인 필요") for t in titles)

    # ⑦ 학습 자료 + 퀴즈 교차 검사(선택)
    sid = v2["curriculum"]["courses"][0]["subjects"][2]["id"]
    j = wait(client, client.post(f"/api/projects/{pid}/versions/2/materials", json={"subject_id": sid, "cross_check": True}).json())
    assert j["status"] == "done" and j["result"]["check_mismatch"] == 1, j
    m = client.get(f"/api/projects/{pid}").json()["data"]["materials"][f"2:{sid}"]
    assert len(m["material"]["quiz"]) == 5 and m["check"][3]["ok"] is False

    # [C] 두 번째 진입점: 내보낸 엑셀을 다시 가져와 검증
    r = client.post(f"/api/projects/{pid}/versions/import",
                    files={"file": ("v2.xlsx", xl.content)}, headers=H)
    assert r.status_code == 202, r.text
    j = wait(client, r.json())
    assert j["status"] == "done", j
    vi = client.get(f"/api/projects/{pid}/versions/{j['result']['version']}").json()
    assert vi["origin"] == "manual" and vi["verdict"] is not None
    hours = lambda v: [s_["hours"]["theory"] + s_["hours"]["practice"] + s_["hours"]["project"]
                       for s_ in v["curriculum"]["courses"][0]["subjects"]]
    assert hours(vi) == hours(v2)
    bad = client.post(f"/api/projects/{pid}/versions/import", files={"file": ("x.csv", b"a,b\n1,2")})
    assert bad.status_code == 422 and "필수 열" in bad.json()["detail"]

    # 콘솔·자료실
    lst = client.get("/api/projects?mode=demo").json()
    assert lst[0]["approved_version"] == 2 and client.get("/api/projects?mode=live").json() == []
    lib = client.get("/api/library?mode=demo").json()
    assert {x["origin"] for x in lib} == {"generated", "feedback_applied", "manual"}


def test_persona_input_hides_intent_and_rationale():
    """p3: 페르소나 평가 입력에 설계 의도·배분 이유가 들어가지 않는다."""
    from app.agents.design import evaluate_persona_once
    from app.core.models import Course, Curriculum, HourSplit, PersonaSpec, Subject
    from app.demo import demo_conditions
    from app.llm import CallContext, MockProvider

    cur = Curriculum(title="t", summary="최고의 과정!", courses=[Course(name="c", subjects=[
        Subject(name="C#", rationale="비밀 이유", hours=HourSplit(theory=10, onsite=10), week_start=1, week_end=1)])])
    seen = {}

    def fake(step, system, user):
        seen["user"] = user
        return {"levels": [], "blockers": [], "completion": "가능", "portfolio_level": "",
                "scores": {k: {"score": 3, "reason": ""} for k in ("difficulty", "workload", "flow", "career",
                                                                    "motivation")}}

    evaluate_persona_once(MockProvider({"persona": fake}), cur, PersonaSpec(id="a", name="a", profile="p"),
                          demo_conditions(), CallContext(step="persona:a"))
    assert "비밀 이유" not in seen["user"] and "최고의 과정" not in seen["user"]
    assert demo_conditions().design_intent not in seen["user"]


def test_journal_completion_thresholds_50_70():
    from app.core.verdict import journal_completion

    def j(low, n=10):
        return [{"understanding": "하"}] * low + [{"understanding": "중"}] * (n - low)
    assert journal_completion(j(4)) == "ok"       # 40%
    assert journal_completion(j(5)) == "risk"     # 50% 이상 → 위험
    assert journal_completion(j(6)) == "risk"
    assert journal_completion(j(7)) == "no"       # 70% 이상 → 불가
