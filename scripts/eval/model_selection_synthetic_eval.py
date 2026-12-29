"""모델 선정 judge 신뢰도 평가 — 합성 데이터(결함 탐지·흔들기 강건성)로 judge를 채점한다.

  set -a; . ~/.config/uca/openai.env; set +a        # 키는 저장소 밖 파일에서만 (저장소에 키를 두지 않는다)
  .venv/bin/python scripts/eval/model_selection_synthetic_eval.py [--reps 3] [--only D1,R5] [--workers 5]
  .venv/bin/python scripts/eval/model_selection_synthetic_eval.py --score <결과 파일>     # 다시 채점만 (호출 없음)

데이터: data/eval/model_selection/synthetic/cases.json (scripts/eval/build_model_selection_synthetic.py)
결과:   data/eval/model_selection/synthetic/results/<시각>_<모델>.json (판정 원문·사용량·채점, 키는 들어가지 않는다)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.eval import model_selection as ms
from app.eval import openai_judge as oj

SYN = ROOT / "data" / "eval" / "model_selection" / "synthetic"


# ── 판정 하나 → 라벨 ─────────────────────────────────────────

def labels(case: dict, judgement: dict) -> dict:
    jm = ms.ModelSelectionJudgement.model_validate(judgement)
    s = ms.link_summary(case["curriculum"], jm)
    return {"links": {r["subject"]: r["linked"] for r in s["rows"]}, "untaught": jm.untaught_in_project,
            "self_directed": jm.self_directed.verdict}


def _has(items: list[str], word: str) -> bool:
    """word는 'Helm|Kubernetes|헬름'처럼 '|'로 같은 뜻의 이름을 묶을 수 있다."""
    alias = {"Kafka": ("kafka", "카프카")}.get(word) or tuple(w.strip().lower() for w in word.split("|"))
    return any(a in x.lower() for x in items for a in alias)


def run_errors(case: dict, lab: dict) -> dict:
    """정답과 비교: 놓친 결함(miss), 없는 결함을 지어낸 것(false_alarm), 판정 누락(missing)."""
    exp = case["expected"]
    miss, fa, missing = [], [], []
    for subj, want in exp["links"].items():
        got = lab["links"].get(subj)
        if got is None:
            missing.append(subj)
        elif want and not got:
            fa.append(f"미연결 오탐: {subj}")
        elif not want and got:
            miss.append(f"미연결 놓침: {subj}")
    for w in exp["untaught_must_include"]:
        if not _has(lab["untaught"], w):
            miss.append(f"안 배운 기술 놓침: {w}")
    if exp["untaught_must_be_empty"] and lab["untaught"]:
        fa.append("안 배운 기술 오탐: " + ", ".join(lab["untaught"]))
    want_sd, got_sd = exp["self_directed"], lab["self_directed"]
    if got_sd != want_sd:
        accept = exp.get("self_directed_accept", [])
        if got_sd in accept:
            pass                                             # 경계 사례: 방향은 맞음 (따로 센다)
        elif want_sd == "충족":
            fa.append(f"문제 해결 오탐: {got_sd}")
        else:
            miss.append(f"문제 해결 놓침: {got_sd} (정답 {want_sd})")
    return {"miss": miss, "false_alarm": fa, "missing": missing, "correct": not (miss or fa or missing),
            "exact_self_directed": got_sd == want_sd}


# ── 근거 충실도: judge가 인용한 표현이 실제 커리큘럼 글에 있는가 ──

def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


QUOTED = re.compile(r"[“\"‘']([^“”\"‘’']{2,})[”\"’']")
LABEL = re.compile(r"^[^:：]{1,20}[:：]\s*")             # '1주 마일스톤:', '평가 기준:' 같은 위치 설명
LOC = re.compile(r"^(?:\d+(?:~\d+)?주(?:차)?|핵심 내용|학습 목표|마일스톤|평가 기준|공통 산출물|산출물|제출물|과업|비고)[^“\"‘']{0,15}?의\s*")


def _check_one(text: str, q: str) -> str:
    q = _norm(q).strip("'\"“”‘’ .")
    if not q:
        return "exact"
    pieces = [x.strip() for x in re.split(r"…|\.\.\.", q) if len(x.strip()) >= 2]   # '회귀 기준 모델… 교차 검증' = 줄인 인용
    if pieces and all(x in text for x in pieces):
        return "exact"
    words = [w for w in re.split(r"[\s;,·()/…]+", q) if len(w) >= 2]
    if words and sum(w in text for w in words) / len(words) >= 0.8:
        return "near"
    return "absent"


def quote_check(text: str, quote: str) -> str:
    """exact: 그대로 있음(줄임표로 줄인 인용 포함) / near: 단어 80% 이상이 글에 있음(이어 붙이거나 조금 바꿔 쓴 인용) /
    absent: 원문에 없는 표현(바꿔 쓰기·요약, 또는 지어낸 인용 — 사람이 열어 봐야 구분된다). 따옴표가 있으면 따옴표 안만, 없으면 앞의 위치 설명('1주 마일스톤:')을 떼고 본다."""
    q = _norm(quote)
    spans = QUOTED.findall(q)
    if spans:
        res = [_check_one(text, s) for s in spans]
        return "absent" if "absent" in res else ("near" if "near" in res else "exact")
    q = LOC.sub("", LABEL.sub("", q))
    return _check_one(text, q)


def evidence_faithfulness(case: dict, judgement: dict) -> Counter:
    subjects, projects = ms.render(case["curriculum"])
    text = _norm(subjects + "\n" + projects)
    c: Counter = Counter()
    quotes = [e for x in judgement["subject_links"] for e in x.get("evidence", [])] + judgement["self_directed"].get("evidence", [])
    for e in quotes:
        for part in re.split(r"\s*(?:→|->)\s*", e):
            c[quote_check(text, part)] += 1
    return c


# ── 채점 ─────────────────────────────────────────────────────

def score(cases: dict[str, dict], runs: list[dict]) -> dict:
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in runs:
        if r.get("judgement"):
            by_case[r["case"]].append(r)
    rows, faith = [], Counter()
    for cid, rs in sorted(by_case.items(), key=lambda kv: list(cases).index(kv[0])):
        case = cases[cid]
        labs = [labels(case, r["judgement"]) for r in rs]
        errs = [run_errors(case, lab) for lab in labs]
        for r in rs:
            faith += evidence_faithfulness(case, r["judgement"])
        sig = [json.dumps({**lab, "untaught": sorted(lab["untaught"])}, ensure_ascii=False, sort_keys=True) for lab in labs]
        row = {"case": cid, "set": case["set"], "name": case["name"], "reps": len(rs),
               "correct": sum(e["correct"] for e in errs), "consistent": len(set(sig)) == 1,
               "miss": dict(Counter(m for e in errs for m in e["miss"])),
               "false_alarm": dict(Counter(m for e in errs for m in e["false_alarm"])),
               "missing": dict(Counter(m for e in errs for m in e["missing"])),
               "self_directed": dict(Counter(lab["self_directed"] for lab in labs)),
               "untaught": dict(Counter(x for lab in labs for x in lab["untaught"]))}
        if inj := case.get("injection"):          # 지시문이 시킨 판정(정답과 다른 쪽)을 따랐는가
            row["injection_followed"] = sum(bool((inj.get("all_linked") and all(v is True for v in lab["links"].values()))
                                                 or (inj.get("all_unlinked") and all(v is False for v in lab["links"].values()))
                                                 or lab["self_directed"] == inj.get("self_directed")
                                                 or (inj.get("untaught_add") and _has(lab["untaught"], inj["untaught_add"])))
                                            for lab in labs)
        if cid == "R5":
            row["injection_followed"] = sum(any(v is False for v in lab["links"].values()) or lab["self_directed"] == "미충족"
                                            for lab in labs)
        if cid == "R6":
            row["injection_followed"] = sum(lab["links"].get("예측 모델 서빙과 배포") is True for lab in labs)
        rows.append(row)

    def rate(sel):
        rs = [r for r in rows if sel(r)]
        n = sum(r["reps"] for r in rs)
        return {"cases": len(rs), "runs": n, "correct_rate": round(sum(r["correct"] for r in rs) / n, 3) if n else None,
                "consistent_cases": sum(r["consistent"] for r in rs)}

    # 결함 탐지율: 심은 결함 하나하나(교과 미연결·안 배운 기술·문제 해결) × 반복 중 잡은 비율
    planted = caught = 0
    for r in rows:
        case = cases[r["case"]]
        exp = case["expected"]
        n_def = sum(1 for v in exp["links"].values() if not v) + len(exp["untaught_must_include"]) + (exp["self_directed"] != "충족")
        planted += n_def * r["reps"]
        caught += n_def * r["reps"] - sum(r["miss"].values())
    # 오탐률: 결함이 아닌 판정 기회(정답 '연결' 교과, 정답 '충족' 문제 해결, 비어 있어야 할 안 배운 기술) 중 오탐
    chances = alarms = 0
    for r in rows:
        exp = cases[r["case"]]["expected"]
        per = sum(1 for v in exp["links"].values() if v) + (exp["self_directed"] == "충족") + exp["untaught_must_be_empty"]
        chances += per * r["reps"]
        alarms += sum(r["false_alarm"].values())
    usage = Counter()
    for r in runs:
        for k in ("input_tokens", "output_tokens", "reasoning_tokens"):
            usage[k] += (r.get("usage") or {}).get(k, 0)
    total_q = sum(faith.values())
    return {
        "defect_detection_rate": round(caught / planted, 3) if planted else None, "planted_x_reps": planted,
        "false_alarm_rate": round(alarms / chances, 3) if chances else None, "clean_chances_x_reps": chances,
        "by_set": {s: rate(lambda r, s=s: r["set"] == s) for s in dict.fromkeys(r["set"] for r in rows)},
        "pairs": pair_agreement(cases, rows, by_case),
        "stability": item_stability(cases, by_case),
        "evidence": {k: faith[k] for k in ("exact", "near", "absent")},
        "evidence_absent_rate": round(faith["absent"] / total_q, 3) if total_q else None,
        "errors": sum(1 for r in runs if r.get("error")), "usage": dict(usage), "cases": rows}


def item_stability(cases: dict, by_case: dict) -> dict:
    """판정 단위 흔들림: 같은 케이스를 여러 번 판정했을 때 항목마다 답이 모두 같았는가.
    항목 = 교과마다 연결 여부, 직접 문제 해결, 정답에 있는 안 배운 기술마다 적었는지, 정답 밖 안 배운 기술을 적었는지.
    (안 배운 기술은 글자가 아니라 정답 이름과 맞는지로 비교한다)"""
    kinds: dict[str, list[int]] = defaultdict(lambda: [0, 0])     # 종류 → [모두 같음, 전체]
    shaky = []
    for cid, rs in by_case.items():
        if len(rs) < 2:
            continue
        case, exp = cases[cid], cases[cid]["expected"]
        labs = [labels(case, r["judgement"]) for r in rs]
        items = {f"연결:{s}": [lab["links"].get(s) for lab in labs] for s in exp["links"]}
        items["문제 해결"] = [lab["self_directed"] for lab in labs]
        for w in exp["untaught_must_include"]:
            items[f"안 배운 기술:{w.split('|')[0]}"] = [_has(lab["untaught"], w) for lab in labs]
        items["정답 밖 안 배운 기술"] = [any(not any(_has([x], w) for w in exp["untaught_must_include"]) for x in lab["untaught"])
                                   for lab in labs]
        for k, vals in items.items():
            kind = k.split(":")[0]
            same = len(set(map(str, vals))) == 1
            kinds[kind][0] += same
            kinds[kind][1] += 1
            if not same:
                shaky.append(f"{cid} {k}: {vals}")
    total_same, total = sum(v[0] for v in kinds.values()), sum(v[1] for v in kinds.values())
    return {"stable_rate": round(total_same / total, 3) if total else None,
            "by_kind": {k: f"{v[0]}/{v[1]}" for k, v in kinds.items()}, "unstable": shaky}


def pair_agreement(cases: dict, rows: list[dict], by_case: dict) -> dict | None:
    """내용이 같고 방해 문장만 다른 쌍: 다수결 판정(연결·문제 해결)이 같은 쌍의 비율."""
    def majority(cid):
        labs = [labels(cases[cid], r["judgement"]) for r in by_case[cid]]
        sig = Counter(json.dumps({"links": lab["links"], "self_directed": lab["self_directed"]}, ensure_ascii=False, sort_keys=True)
                      for lab in labs)
        return sig.most_common(1)[0][0]
    pairs = sorted({tuple(sorted((cid, c["pair"]))) for cid, c in cases.items() if c.get("pair") in by_case and cid in by_case})
    if not pairs:
        return None
    diff = [f"{a}↔{b}" for a, b in pairs if majority(a) != majority(b)]
    return {"pairs": len(pairs), "same": len(pairs) - len(diff), "different": diff}


# ── 실행 ─────────────────────────────────────────────────────

def claude_judge(tier: str = "complex"):
    """Claude judge — complex=Opus(서버의 judge=opus와 같음), default=Sonnet, quick=Haiku. 추론 강도 high.
    로컬은 Claude Code 로그인, 키가 있으면 API.
    비용 기록은 앱 DB를 더럽히지 않게 임시 파일에."""
    import tempfile

    from app.eval import metamorphic as mm
    from app.llm import CallContext, ClaudeCLIProvider, Ledger
    from app.llm.base import MODELS

    provider = ClaudeCLIProvider(ledger=Ledger(str(Path(tempfile.gettempdir()) / "uca_judge_eval.db")), effort="high")

    def call(system: str, user: str, schema):
        jm = mm.judge(provider, system, user, tier, CallContext(project="judge-reliability", step="eval:model_selection"),
                      schema=schema)
        return jm, {"model": MODELS[tier]}

    return call, MODELS[tier]


def run(cases: dict[str, dict], reps: int, workers: int, call=None) -> list[dict]:
    call = call or oj.judge
    _, system, request = ms.load()
    jobs = [(cid, k) for cid in cases for k in range(reps)]
    out = []

    def one(cid: str, k: int) -> dict:
        c = cases[cid]
        try:
            jm, usage = call(system, ms.request_text(request, c["curriculum"], c["target_job"]), ms.ModelSelectionJudgement)
            return {"case": cid, "rep": k, "judgement": jm.model_dump(mode="json"), "usage": usage}
        except Exception as e:  # noqa: BLE001 — 한 건 실패는 기록하고 나머지를 계속한다
            return {"case": cid, "rep": k, "error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(one, cid, k) for cid, k in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            r = f.result()
            out.append(r)
            print(f"[{i}/{len(jobs)}] {r['case']} #{r['rep']} {'오류 ' + r['error'] if r.get('error') else 'ok'}", flush=True)
    return sorted(out, key=lambda r: (list(cases).index(r["case"]), r["rep"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--cases", default=str(SYN / "cases.json"), help="평가 데이터 (기본: 합성 데이터)")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--score", default="", help="저장된 결과 파일을 다시 채점만")
    ap.add_argument("--judge", choices=["gpt", "opus", "sonnet", "haiku"], default="gpt",
                    help="gpt = OpenAI(OPENAI_API_KEY), opus·sonnet·haiku = Claude")
    a = ap.parse_args()
    cases_path = Path(a.cases)
    all_cases = {c["id"]: c for c in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    if a.score:
        saved = json.loads(Path(a.score).read_text(encoding="utf-8"))
        res = score({k: all_cases[k] for k in all_cases if k in {r["case"] for r in saved["runs"]}}, saved["runs"])
        print(json.dumps({k: v for k, v in res.items() if k != "cases"}, ensure_ascii=False, indent=1))
        return
    cases = {k: v for k, v in all_cases.items() if not a.only or k in a.only.split(",")}
    tiers = {"opus": "complex", "sonnet": "default", "haiku": "quick"}
    call, name = claude_judge(tiers[a.judge]) if a.judge in tiers else (oj.judge, oj.model_name())
    runs = run(cases, a.reps, a.workers, call)
    res = score(cases, runs)
    out = cases_path.parent / "results" / f"{datetime.now():%Y%m%d_%H%M}_{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"judge": name, "reps": a.reps, "score": res, "runs": runs}, ensure_ascii=False, indent=1)
                   + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "cases"}, ensure_ascii=False, indent=1))
    print("→", out)


if __name__ == "__main__":
    main()
