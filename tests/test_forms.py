"""c10a 서식 원본 채우기: DOCX 라벨-빈칸·자리 표시, HWPX 자리 표시."""

import io
import time
import zipfile

from docx import Document

from tests.conftest import SAMPLES


def _form_docx() -> bytes:
    d = Document()
    d.add_paragraph("훈련 기간: {{훈련 기간}}")
    t = d.add_table(rows=3, cols=2)
    for i, label in enumerate(["과정명", "총 훈련시간", "기관명"]):
        t.rows[i].cells[0].text = label
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def _form_hwpx() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("Contents/section0.xml", '<hs:sec xmlns:hs="a" xmlns:hp="b"><hp:p><hp:run><hp:t>과정: {{과정명}}</hp:t>'
                                            '</hp:run></hp:p></hs:sec>')
    return b.getvalue()


def test_slots_and_fill_unit():
    from app.docio.forms import docx_slots, fill_docx, fill_hwpx, hwpx_slots

    data = _form_docx()
    slots = {s.label: s.id for s in docx_slots(data)}
    assert {"과정명", "총 훈련시간", "기관명", "훈련 기간"} <= set(slots)
    out = fill_docx(data, {slots["과정명"]: "게임 과정", "ph:훈련 기간": "23주"})
    doc = Document(io.BytesIO(out))
    assert doc.tables[0].rows[0].cells[1].text == "게임 과정" and "23주" in doc.paragraphs[0].text
    h = _form_hwpx()
    assert [s.label for s in hwpx_slots(h)] == ["과정명"]
    filled, skipped = fill_hwpx(h, {"ph:과정명": "A&B 과정"})
    z = zipfile.ZipFile(io.BytesIO(filled))
    assert z.infolist()[0].filename == "mimetype" and "A&amp;B 과정" in z.read("Contents/section0.xml").decode()
    assert skipped == []


def test_fill_form_via_api(client):
    p = client.post("/api/projects", json={"mode": "demo", "title": "서식"}).json()
    pid = p["id"]
    client.post(f"/api/projects/{pid}/docs/text", json={"text": (SAMPLES / "notice_fictional.md").read_text(encoding="utf-8")})

    def wait(job):
        for _ in range(300):
            j = client.get(f"/api/jobs/{job['id']}").json()
            if j["status"] not in ("queued", "running"):
                return j
            time.sleep(0.02)
        raise AssertionError

    wait(client.post(f"/api/projects/{pid}/rules/extract").json())
    proj = client.get(f"/api/projects/{pid}").json()
    for rid in proj["blockers"]:
        r = next(x for x in proj["rules"] if x["id"] == rid)
        client.post(f"/api/projects/{pid}/rules/{rid}/decision", json={"decision": "apply" if r["merge_flag"] == "conflict" else "exclude"})
    client.post(f"/api/projects/{pid}/rules/confirm")
    d = client.get(f"/api/projects/{pid}/conditions/defaults").json()
    client.put(f"/api/projects/{pid}/conditions", json={"conditions": d["conditions"], "roster": d["roster"], "runs": 1})
    assert wait(client.post(f"/api/projects/{pid}/generate").json())["status"] == "done"
    up = client.post(f"/api/projects/{pid}/docs", files={"file": ("신청서.docx", _form_docx())}, data={"kind": "form"}).json()
    j = wait(client.post(f"/api/projects/{pid}/versions/1/forms/{up['id']}").json())
    assert j["status"] == "done" and j["result"]["filled"] == 4, j
    f = client.get(f"/api/projects/{pid}/versions/1/forms/{up['id']}/file")
    doc = Document(io.BytesIO(f.content))
    cells = {r.cells[0].text: r.cells[1].text for r in doc.tables[0].rows}
    assert cells["총 훈련시간"] == "920시간" and cells["기관명"].startswith("[확인 필요")
    info = client.get(f"/api/projects/{pid}").json()["data"]["forms"][f"1:{up['id']}"]
    assert info["needed"] == ["기관명"]
    # '기관 정보' 서류를 올리면 기관 사실을 그 근거로 채운다
    client.post(f"/api/projects/{pid}/docs/text", json={"text": "기관명: 가상게임아카데미\n대표자: 홍길동", "kind": "institution",
                                                        "filename": "기관 정보"})
    j = wait(client.post(f"/api/projects/{pid}/versions/1/forms/{up['id']}").json())
    doc = Document(io.BytesIO(client.get(f"/api/projects/{pid}/versions/1/forms/{up['id']}/file").content))
    assert {r.cells[0].text: r.cells[1].text for r in doc.tables[0].rows}["기관명"] == "가상게임아카데미"
    pdf = client.post(f"/api/projects/{pid}/docs", files={"file": ("x.txt", "서식".encode())}, data={"kind": "form"}).json()
    assert client.post(f"/api/projects/{pid}/versions/1/forms/{pdf['id']}").status_code == 409



def test_delete_project_removes_workspace(client, tmp_path):
    p = client.post("/api/projects", json={"mode": "demo", "title": "삭제"}).json()
    client.post(f"/api/projects/{p['id']}/docs", files={"file": ("a.txt", "본문".encode())})
    folder = tmp_path / "ws" / p["id"]
    assert folder.is_dir()
    assert client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert not folder.exists() and client.get(f"/api/projects/{p['id']}").status_code == 404
