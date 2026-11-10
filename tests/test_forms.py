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
    # 미리보기·고치기: 운영자가 고친 값을 원본에서 다시 써 넣는다
    pv = client.get(f"/api/projects/{pid}/versions/1/forms/{up['id']}/preview").json()
    org = next(x for x in pv["slots"] if x["label"] == "기관명")
    assert org["needs_check"] and not next(x for x in pv["slots"] if x["label"] == "과정명")["needs_check"]
    pv2 = client.put(f"/api/projects/{pid}/versions/1/forms/{up['id']}/preview", json={"values": {org["id"]: "운영자가 고친 기관", "nope": "x"}}).json()
    assert next(x for x in pv2["slots"] if x["id"] == org["id"])["value"] == "운영자가 고친 기관"
    doc = Document(io.BytesIO(client.get(f"/api/projects/{pid}/versions/1/forms/{up['id']}/file").content))
    assert {r.cells[0].text: r.cells[1].text for r in doc.tables[0].rows}["기관명"] == "운영자가 고친 기관"
    assert client.get(f"/api/projects/{pid}").json()["data"]["forms"][f"1:{up['id']}"]["needed"] == []
    assert client.get(f"/api/projects/{pid}/versions/1/forms/nope/preview").status_code == 404
    # '기관 정보' 서류를 올리면 기관 사실을 그 근거로 채운다
    client.post(f"/api/projects/{pid}/docs/text", json={"text": "기관명: 가상게임아카데미\n대표자: 홍길동", "kind": "institution",
                                                        "filename": "기관 정보"})
    j = wait(client.post(f"/api/projects/{pid}/versions/1/forms/{up['id']}").json())
    doc = Document(io.BytesIO(client.get(f"/api/projects/{pid}/versions/1/forms/{up['id']}/file").content))
    assert {r.cells[0].text: r.cells[1].text for r in doc.tables[0].rows}["기관명"] == "가상게임아카데미"
    # HWPX 표 칸도 같은 흐름으로 채운다
    hw = client.post(f"/api/projects/{pid}/docs", files={"file": ("신청서.hwpx", _table_hwpx())}, data={"kind": "form"}).json()
    j = wait(client.post(f"/api/projects/{pid}/versions/1/forms/{hw['id']}").json())
    assert j["status"] == "done" and j["result"]["slots"] >= 8, j
    from app.docio.extract import extract
    text = extract("x.hwpx", client.get(f"/api/projects/{pid}/versions/1/forms/{hw['id']}/file").content).text
    assert "가상게임아카데미" in text
    pdf = client.post(f"/api/projects/{pid}/docs", files={"file": ("x.txt", "서식".encode())}, data={"kind": "form"}).json()
    assert client.post(f"/api/projects/{pid}/versions/1/forms/{pdf['id']}").status_code == 409



def test_delete_project_removes_workspace(client, tmp_path):
    p = client.post("/api/projects", json={"mode": "demo", "title": "삭제"}).json()
    client.post(f"/api/projects/{p['id']}/docs", files={"file": ("a.txt", "본문".encode())})
    folder = tmp_path / "ws" / p["id"]
    assert folder.is_dir()
    assert client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert not folder.exists() and client.get(f"/api/projects/{p['id']}").status_code == 404


HPNS = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def _tc(r, c, text="", cs=1, rs=1, extra=""):
    t = f"<hp:t>{text}</hp:t>" if text else "<hp:t/>"
    return (f'<hp:tc borderFillIDRef="3"><hp:subList vertAlign="CENTER"><hp:p id="0" paraPrIDRef="4">'
            f'<hp:run charPrIDRef="7">{t}{extra}</hp:run><hp:linesegarray><hp:lineseg textpos="0"/></hp:linesegarray>'
            f'</hp:p></hp:subList><hp:cellAddr colAddr="{c}" rowAddr="{r}"/><hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/>'
            f'<hp:cellSz width="100" height="100"/></hp:tc>')


def _table_hwpx() -> bytes:
    """한글이 저장한 모양을 본뜬 표: 라벨|빈칸, 병합 칸, 머리행 표, 표시만 있는 칸, 표 안의 표, 그림 칸."""
    inner = f'<hp:tbl rowCnt="1" colCnt="2"><hp:tr>{_tc(0, 0, "안쪽")}{_tc(0, 1)}</hp:tr></hp:tbl>'
    t1 = ('<hp:tbl rowCnt="4" colCnt="3">'
          f'<hp:tr>{_tc(0, 0, "기관명")}{_tc(0, 1, cs=2)}</hp:tr>'
          f'<hp:tr>{_tc(1, 0, "대표자")}{_tc(1, 1, "[작성 필요: 대표자]")}{_tc(1, 2, "000만원")}</hp:tr>'
          f'<hp:tr>{_tc(2, 0, "그림")}{_tc(2, 1, extra="<hp:pic/>")}{_tc(2, 2, "값 있음")}</hp:tr>'
          f'<hp:tr>{_tc(3, 0, "중첩")}{_tc(3, 1, extra=inner, cs=2)}</hp:tr></hp:tbl>')
    t2 = ('<hp:tbl rowCnt="3" colCnt="2">'
          f'<hp:tr>{_tc(0, 0, "성 명")}{_tc(0, 1, "직위")}</hp:tr>'
          f'<hp:tr>{_tc(1, 0)}{_tc(1, 1)}</hp:tr><hp:tr>{_tc(2, 0)}{_tc(2, 1)}</hp:tr></hp:tbl>')
    sec = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?><hs:sec xmlns:hs="h" xmlns:hp="{HPNS}">'
           f'<hp:p id="0"><hp:run charPrIDRef="0">{t1}</hp:run></hp:p>'
           f'<hp:p id="0"><hp:run charPrIDRef="0">{t2}<hp:t>제목: {{{{과정명}}}}</hp:t></hp:run></hp:p></hs:sec>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("Contents/header.xml", "<hh:head xmlns:hh='x'/>")
        z.writestr("Contents/section0.xml", sec)
    return b.getvalue()


def test_hwpx_table_cells():
    from lxml import etree

    from app.docio.extract import extract
    from app.docio.forms import fill_hwpx, hwpx_slots

    data = _table_hwpx()
    slots = {s.id: s.label for s in hwpx_slots(data)}
    # 표 0: 병합 빈칸·표시만 있는 칸·'000만원' 자리·표 안의 표 빈칸 / 그림 칸·값 있는 칸·표를 품은 칸은 제외
    assert slots["h0t0r0c1"] == "기관명" and slots["h0t0r1c1"] == "대표자" and slots["h0t0r1c2"] == "대표자"
    assert slots["h0t1r0c1"] == "안쪽"
    assert not {"h0t0r2c1", "h0t0r2c2", "h0t0r3c1"} & set(slots)
    # 머리행 표: 열 이름으로
    assert slots["h0t2r1c0"] == "성 명" and slots["h0t2r2c1"] == "직위"
    assert slots["ph:과정명"] == "과정명"

    out, skipped = fill_hwpx(data, {"h0t0r0c1": "가상<아카데미>", "h0t0r1c1": "홍길동\n(대표)", "h0t2r1c0": "김교사",
                                    "h0t1r0c1": "안쪽값", "ph:과정명": "게임"})
    assert skipped == []
    z = zipfile.ZipFile(io.BytesIO(out))
    assert z.infolist()[0].filename == "mimetype" and z.read("Contents/header.xml") == b"<hh:head xmlns:hh='x'/>"
    raw = z.read("Contents/section0.xml")
    assert raw.startswith(b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>')
    root = etree.fromstring(raw)
    hp = "{" + HPNS + "}"
    cell = next(tc for tc in root.iter(hp + "tc") if "".join(tc.itertext()).startswith("홍길동"))
    t = cell.find(f".//{hp}t")
    assert t.text == "홍길동" and t[0].tag == hp + "lineBreak" and t[0].tail == "(대표)"
    assert cell.find(f".//{hp}run").get("charPrIDRef") == "7"  # 칸의 글자 서식 유지
    assert cell.find(f".//{hp}linesegarray") is None  # 바꾼 문단만 배치 캐시 제거
    assert len(list(root.iter(hp + "linesegarray"))) == len(list(etree.fromstring(_table_hwpx_section()).iter(hp + "linesegarray"))) - 4
    text = extract("x.hwpx", out).text
    assert "가상<아카데미>" in text and "김교사" in text and "안쪽값" in text and "제목: 게임" in text
    assert "000만원" in text  # 값을 주지 않은 칸은 그대로


def _table_hwpx_section() -> bytes:
    return zipfile.ZipFile(io.BytesIO(_table_hwpx())).read("Contents/section0.xml")
