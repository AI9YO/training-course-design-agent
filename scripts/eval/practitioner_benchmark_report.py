"""practitioner_benchmark.py 결과로 표를 만든다.

    .venv/bin/python scripts/eval/practitioner_benchmark_report.py /tmp/bench.json

- 혼동 행렬: 정답(반려해야 함/통과해야 함) × 판정(반려/통과). 경계 사례는 빼고 따로 본다.
  반려 정밀도 = TP / (TP + FP), 문제 검출률 = TP / (TP + FN), 정상 통과율 = TN / (TN + FP)
- 실행 단위(사례 × 회차)와 다수결 단위(사례마다 3회 중 2회 이상) 둘 다 낸다.
- 기준별 검출률: 그 기준만 어긴 사례에서 그 기준을 '필수 미충족'으로 짚은 비율 (반려는 했지만 다른 기준을 짚으면 못 짚은 것으로 센다).
- 반복 일치율: 사례마다 3회 반려 판정이 모두 같은 비율.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict


def pct(a: int, b: int) -> str:
    return f"{a / b:.0%} ({a}/{b})" if b else "-"


def matrix(pairs: list[tuple[bool, bool]]) -> dict:
    tp = sum(e and p for e, p in pairs)
    fn = sum(e and not p for e, p in pairs)
    fp = sum((not e) and p for e, p in pairs)
    tn = sum((not e) and not p for e, p in pairs)
    return {"TP": tp, "FN": fn, "FP": fp, "TN": tn,
            "정밀도": pct(tp, tp + fp), "검출률": pct(tp, tp + fn), "정상 통과율": pct(tn, tn + fp)}


def main(path: str) -> None:
    d = json.load(open(path, encoding="utf-8"))
    cases = {c["id"]: c for c in d["cases"]}
    runs = defaultdict(list)
    for r in d["runs"]:
        runs[r["case"]].append(r)

    scored = [cid for cid, c in cases.items() if c["expected"] is not None]
    run_pairs = [(cases[cid]["expected"], r["rejects"]) for cid in scored for r in runs[cid]]
    maj = {cid: sum(r["rejects"] for r in runs[cid]) * 2 > len(runs[cid]) for cid in cases}
    case_pairs = [(cases[cid]["expected"], maj[cid]) for cid in scored]

    print("## 1. 혼동 행렬\n")
    for label, pairs in (("실행 단위 (사례 × 3회)", run_pairs), ("다수결 단위 (사례마다 3회 중 2회 이상)", case_pairs)):
        m = matrix(pairs)
        print(f"### {label}\n")
        print("| | 판정: 반려 | 판정: 통과 |\n|---|---|---|")
        print(f"| **정답: 반려** (필수 위반) | TP {m['TP']} | FN {m['FN']} |")
        print(f"| **정답: 통과** (정상·권장 위반) | FP {m['FP']} | TN {m['TN']} |\n")
        print(f"| 지표 | 값 |\n|---|---|\n| 반려 정밀도 | {m['정밀도']} |\n| 문제 검출률 | {m['검출률']} |\n| 정상 통과율 | {m['정상 통과율']} |\n")

    print("## 2. 기준별 검출률과 반복 일치율 (필수 위반 사례)\n")
    print("| 기준 | 반려한 비율 | 그 기준을 정확히 짚은 비율 | 반복 일치율 |\n|---|---|---|---|")
    by = defaultdict(list)
    for cid, c in cases.items():
        if c["kind"] == "필수 위반":
            by[c["criterion"]].append(cid)
    for crit, cids in by.items():
        rs = [r for cid in cids for r in runs[cid]]
        same = sum(len({r["rejects"] for r in runs[cid]}) == 1 for cid in cids)
        print(f"| {crit} | {pct(sum(r['rejects'] for r in rs), len(rs))} | {pct(sum(crit in r['failed'] for r in rs), len(rs))} "
              f"| {pct(same, len(cids))} |")

    print("\n## 3. 사례별 결과\n")
    print("| 사례 | 정답 | 3회 판정 | 짚은 필수 기준 (회차별) | 맞음 |\n|---|---|---|---|---|")
    for cid, c in cases.items():
        rs = sorted(runs[cid], key=lambda r: r["run"])
        exp = {True: "반려", False: "통과", None: "경계"}[c["expected"]]
        got = " ".join("반려" if r["rejects"] else "통과" for r in rs)
        crit = " / ".join(",".join(r["failed"]) or "-" for r in rs)
        ok = "-" if c["expected"] is None else ("O" if maj[cid] == c["expected"] else "X")
        print(f"| {cid} | {exp} | {got} | {crit} | {ok} |")

    agree = sum(len({r["rejects"] for r in runs[cid]}) == 1 for cid in cases)
    print(f"\n전체 반복 일치율 (3회 판정이 모두 같은 사례): {pct(agree, len(cases))}")
    print(f"끝내지 못한 검토: {sum(not r['finished'] for r in d['runs'])}회 / {len(d['runs'])}회")


if __name__ == "__main__":
    main(sys.argv[1])
