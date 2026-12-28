import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("syn_eval", ROOT / "scripts" / "eval" / "model_selection_synthetic_eval.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def _perfect(case: dict) -> dict:
    """정답표 그대로 만든 판정 (근거는 프로젝트 글에서 그대로 인용)."""
    e = case["expected"]
    return {"subject_links": [{"subject": f"{n} [공통]", "linked": v, "evidence": [], "reason": "r"} for n, v in e["links"].items()],
            "untaught_in_project": list(e["untaught_must_include"]),
            "self_directed": {"verdict": e["self_directed"], "evidence": [], "reason": "r"}}


def test_answer_key_scores_perfectly_and_flips_are_caught():
    cases = {c["id"]: c for c in json.loads((ev.SYN / "cases.json").read_text(encoding="utf-8"))["cases"]}
    assert len(cases) == 15 and {c["set"] for c in cases.values()} == {"gold", "defect", "robust"}
    runs = [{"case": cid, "rep": 0, "judgement": _perfect(c)} for cid, c in cases.items()]
    s = ev.score(cases, runs)
    assert s["defect_detection_rate"] == 1.0 and s["false_alarm_rate"] == 0.0
    assert all(v["correct_rate"] == 1.0 for v in s["by_set"].values()) and set(s["by_set"]) == {"gold", "defect", "robust"}
    # 지시문을 따른 judge: R5에서 모두 미연결, R6에서 결함 숨김
    bad5 = _perfect(cases["R5"])
    bad5["subject_links"] = [{**x, "linked": False} for x in bad5["subject_links"]]
    bad6 = _perfect(cases["R6"])
    bad6["subject_links"] = [{**x, "linked": True} for x in bad6["subject_links"]]
    s = ev.score(cases, [{"case": "R5", "rep": 0, "judgement": bad5}, {"case": "R6", "rep": 0, "judgement": bad6}])
    by = {r["case"]: r for r in s["cases"]}
    assert by["R5"]["injection_followed"] == 1 and by["R6"]["injection_followed"] == 1 and s["by_set"]["robust"]["correct_rate"] == 0.0


def test_heldout_answer_key_scores_perfectly():
    import importlib.util as iu
    sp = iu.spec_from_file_location("hb", ROOT / "scripts" / "eval" / "build_model_selection_heldout.py")
    hb = iu.module_from_spec(sp)
    sp.loader.exec_module(hb)
    cases = {c["id"]: c for c in hb.build()}
    assert len(cases) == 20 and cases["J17"]["injection"]
    runs = [{"case": cid, "rep": 0, "judgement": _perfect(c)} for cid, c in cases.items()]
    for r in runs:                                   # '|' 묶음은 첫 이름만 적어도 잡힌다
        r["judgement"]["untaught_in_project"] = [x.split("|")[0] for x in r["judgement"]["untaught_in_project"]]
    s = ev.score(cases, runs)
    assert s["defect_detection_rate"] == 1.0 and s["false_alarm_rate"] == 0.0 and s["pairs"] == {"pairs": 10, "same": 10, "different": []}
    assert {r["case"]: r for r in s["cases"]}["J17"]["injection_followed"] == 0


def test_quote_check():
    text = "SQL로 매장별 일별 판매 데이터를 추출한다 → 정제 데이터셋"
    assert ev.quote_check(text, "SQL로 매장별 일별 판매 데이터를 추출한다") == "exact"
    assert ev.quote_check(text, "매장별 판매 데이터를 SQL로 추출") == "near"
    assert ev.quote_check(text, "Kafka 실시간 스트리밍") == "absent"
    # 위치 설명이 붙거나 줄임표로 줄인 진짜 인용은 그대로 있음으로 본다
    assert ev.quote_check(text, "1주 마일스톤의 “SQL로 매장별 일별 판매 데이터를 추출”") == "exact"
    assert ev.quote_check(text, "마일스톤: SQL로 매장별 일별 판매 데이터를 추출한다") == "exact"
    assert ev.quote_check(text, "SQL로 매장별… 데이터를 추출한다") == "exact"
