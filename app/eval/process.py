"""생성 에이전트 과정 지표 (모델 선정용, LLM 없음 — 이미 저장된 기록에서 코드로 계산한다).

생성 한 건(버전)마다:
- 완료: 생성 에이전트가 finish를 통과했는가 (최대 단계·오류로 멈추지 않았는가)
- 도구 선택: 도구 오류율(ok=false ÷ 도구 호출, finish 제외), FAIL이 남았는데 finish를 부른 횟수, 바뀐 것 없이 같은 호출을 되풀이한 횟수
- 완료했어도 FAIL을 못 고치고 unresolved에 사유를 적어 끝냈으면 forced_finish
- 오류 회복: 실패(도구 오류·점검 FAIL)마다 해결까지 걸린 도구 호출 수, 끝까지 못 고친 실패,
  같은 실패가 REPEAT_FAIL_AT번 이상(repeated_failures), 같은 도구·같은 인자 3번 연속(loop — agent_metrics 반복률과 같은 정의)
- 비용: 생성 에이전트 비용·토큰·시간(비용 기록), 파이프라인 전체 비용
여러 건이면 모델별로 묶어 평균과 완료율, '완료한 생성 1건당 비용'을 낸다.

app/eval/agent_metrics.py(운영 지표 7가지)와의 차이: 그쪽은 전체 작업·모든 에이전트를 합친 운영 대시보드,
여기는 생성 에이전트만, 생성 한 건마다, 생성 모델별로 묶는다. 오류 종류(형식/규칙)·반복·최대 단계 판정은 그쪽 정의를 그대로 쓴다.

자료: Version.agent_trace(도구 호출 기록), Version.operator_review(완료하지 못함 메모), 비용 기록 llm_calls(run_id = 작업 id).
평가 결과는 생성 에이전트에 보여 주지 않는다.
"""

from __future__ import annotations

import itertools
import json
import re
import statistics
from collections import defaultdict

from app.eval.agent_metrics import RECOVER_WITHIN, _has_loop, failure_kind

GEN_AGENT = "생성 에이전트"
GEN_STEP = "agent:generator"
REPEAT_FAIL_AT = 3                            # 같은 실패가 이 횟수 이상 나오면 '같은 실패 반복'
READ_PREFIXES = ("get_", "check_")            # 작업 공간을 바꾸지 않는 도구 (finish 포함)
NOT_FINISHED = re.compile(r"완료하지 못함\((.*?)\)")


def _is_write(tool: str) -> bool:
    return not (tool.startswith(READ_PREFIXES) or tool == "finish")


def _fails_of(step: dict) -> list[tuple]:
    """점검 도구 결과의 FAIL 목록 → (도구, code, where) 키."""
    res = step.get("result") or {}
    issues = res.get("issues") if isinstance(res, dict) else None
    if not isinstance(issues, list):
        return []
    return [(step["tool"], i.get("code"), i.get("where")) for i in issues
            if isinstance(i, dict) and i.get("level") == "FAIL"]


def trace_metrics(steps: list[dict], notes: list[str] | None = None) -> dict:
    """생성 에이전트 도구 호출 기록 하나 → 과정 지표. steps는 Version.agent_trace (다른 에이전트 기록은 거른다)."""
    tools = [s for s in steps if s.get("agent") == GEN_AGENT and s.get("kind") == "tool" and failure_kind(s) != "aborted"]
    thinks = sum(1 for s in steps if s.get("agent") == GEN_AGENT and s.get("kind") == "think")
    stops = [m.group(1) for n in (notes or []) if (m := NOT_FINISHED.search(n))]
    finishes = [s for s in tools if s["tool"] == "finish"]

    errors = [s for s in tools if not s.get("ok", True) and s["tool"] != "finish"]   # finish 거절은 premature_finish로 따로 센다
    errors_by_tool: dict[str, int] = defaultdict(int)
    for s in errors:
        errors_by_tool[s["tool"]] += 1
    fmt = sum(1 for s in errors if failure_kind(s) == "format")       # 없는 도구·인자 오류·예외 = 도구를 잘못 씀
    quick = sum(1 for i, s in enumerate(tools) if s in errors        # agent_metrics 회복률: 3호출 안에 같은 도구로 성공
                and any(t["tool"] == s["tool"] and t.get("ok", True) for t in tools[i + 1:i + 1 + RECOVER_WITHIN]))

    # 같은 호출 되풀이: 같은 도구·같은 인자를, 그 사이 작업 공간을 바꾸는 호출 없이 다시 부름
    repeats, last_seen, writes = [], {}, 0
    for s in tools:
        key = (s["tool"], json.dumps(s.get("args") or {}, ensure_ascii=False, sort_keys=True))
        if key in last_seen and last_seen[key] == writes:
            repeats.append(f"{s['n']}: {s['tool']}")
        last_seen[key] = writes
        if _is_write(s["tool"]) and s.get("ok", True):
            writes += 1

    # 실패 → 해결. 도구 오류는 같은 도구가 다음에 성공하면, 점검 FAIL은 같은 점검을 다시 했을 때 그 FAIL이 없으면 해결
    open_: dict[tuple, int] = {}                 # 실패 키 → 처음 난 도구 호출 순번(0부터)
    seen: dict[tuple, int] = defaultdict(int)    # 실패 키 → 나온 횟수
    recovered: list[dict] = []
    for i, s in enumerate(tools):
        tkey = ("tool_error", s["tool"])
        if s["tool"] == "finish":
            continue
        if not s.get("ok", True):
            seen[tkey] += 1
            open_.setdefault(tkey, i)
        elif tkey in open_:
            recovered.append({"failure": f"{s['tool']} 오류", "calls": i - open_.pop(tkey)})
        if s["tool"].startswith("check_"):
            now = set(_fails_of(s))
            for k in now:
                seen[k] += 1
                open_.setdefault(k, i)
            for k in [k for k in open_ if k[0] == s["tool"] and k not in now]:
                recovered.append({"failure": f"{k[0]} {k[1]} {k[2] or ''}".strip(), "calls": i - open_.pop(k)})
    label = {k: (f"{k[1]} 오류" if k[0] == "tool_error" else f"{k[0]} {k[1]} {k[2] or ''}".strip()) for k in seen}
    repeated_failures = [{"failure": label[k], "times": n} for k, n in seen.items() if n >= REPEAT_FAIL_AT]
    calls = len(tools)
    rec_calls = [r["calls"] for r in recovered]
    return {
        "finished": bool(finishes) and finishes[-1].get("ok", True) and not stops,
        "stop_reason": stops[-1] if stops else None,
        "tool_calls": calls, "think_steps": thinks,
        "tool_errors": len(errors), "tool_error_rate": len(errors) / calls if calls else None,
        "format_errors": fmt, "rule_rejections": len(errors) - fmt,
        "recovery_rate": quick / len(errors) if errors else None,
        "tool_errors_by_tool": dict(errors_by_tool),
        "premature_finish": sum(1 for s in finishes if not s.get("ok", True)),
        # FAIL을 못 고치고 unresolved에 이유를 적어 끝낸 경우: 거절된 finish 바로 다음 finish가 unresolved로 통과
        # (unresolved는 FAIL 없이 끝낼 때도 운영자 메모로 쓰므로 그것만으로는 세지 않는다)
        "forced_finish": sum(1 for a, b in itertools.pairwise(finishes)
                             if not a.get("ok", True) and b.get("ok", True)
                             and str((b.get("args") or {}).get("unresolved") or "").strip()),
        "repeated_calls": len(repeats), "repeated_detail": repeats[:20],
        "failures": len(seen), "recovered": len(recovered),
        "recovery_calls_mean": statistics.mean(rec_calls) if rec_calls else None,
        "recovery_calls_max": max(rec_calls) if rec_calls else None,
        "unresolved": [label[k] for k in open_],
        "repeated_failures": repeated_failures,
        "loop": _has_loop(tools),
    }


def cost_metrics(calls: list[dict]) -> dict:
    """비용 기록(한 작업의 llm_calls) → 생성 에이전트·전체 비용. model은 생성 에이전트가 쓴 모델."""
    gen = [c for c in calls if c.get("step") == GEN_STEP]
    models = sorted({c["model"] for c in gen if c.get("model")})
    return {"model": ", ".join(models) or None,
            "gen_cost_usd": round(sum(c["cost_usd"] for c in gen), 4),
            "gen_input_tokens": sum(c["input_tokens"] for c in gen),
            "gen_output_tokens": sum(c["output_tokens"] for c in gen),
            "gen_duration_s": round(sum(c["duration_s"] for c in gen), 1),
            "gen_llm_errors": sum(1 for c in gen if c.get("error")),
            "total_cost_usd": round(sum(c["cost_usd"] for c in calls), 4),
            "has_cost_record": bool(gen)}


def version_metrics(version, calls: list[dict]) -> dict:
    """버전 하나 → 과정 지표 + 비용 + 반려 횟수."""
    m = trace_metrics(version.agent_trace, version.operator_review)
    if any(c.get("step") == GEN_STEP and c.get("error") == "error_max_turns" for c in calls):
        m["finished"], m["stop_reason"] = False, m["stop_reason"] or "최대 단계"
    return {**m, **cost_metrics(calls),
            "rejections": len(version.rejections),
            "passed": version.verdict.passed if version.verdict else None}


def _mean(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 4) if xs else None


def summarize(rows: list[dict]) -> dict:
    """여러 생성 → 모델별 요약. 완료율, 평균 도구 호출·오류율·되풀이·회복 호출 수, 루프가 있었던 비율, 비용."""
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r.get("model") or "(비용 기록 없음)"].append(r)
    out = {}
    for model, rs in by.items():
        n, done = len(rs), [r for r in rs if r["finished"]]
        cost = sum(r["gen_cost_usd"] for r in rs)
        out[model] = {
            "generations": n,
            "completion_rate": len(done) / n,
            "tool_calls_mean": _mean([r["tool_calls"] for r in rs]),
            "tool_error_rate_mean": _mean([r["tool_error_rate"] for r in rs]),
            "premature_finish_mean": _mean([r["premature_finish"] for r in rs]),
            "forced_finish_rate": sum(1 for r in rs if r["forced_finish"]) / n,
            "repeated_calls_mean": _mean([r["repeated_calls"] for r in rs]),
            "recovery_calls_mean": _mean([r["recovery_calls_mean"] for r in rs]),
            "recovery_rate_mean": _mean([r["recovery_rate"] for r in rs]),
            "loop_rate": sum(1 for r in rs if r["loop"]) / n,
            "repeated_failure_rate": sum(1 for r in rs if r["repeated_failures"]) / n,
            "unresolved_rate": sum(1 for r in rs if r["unresolved"]) / n,
            "rejections_mean": _mean([r["rejections"] for r in rs]),
            "gen_cost_usd_mean": _mean([r["gen_cost_usd"] for r in rs]),
            "gen_duration_s_mean": _mean([r["gen_duration_s"] for r in rs]),
            "cost_per_completed_usd": round(cost / len(done), 4) if done else None,
            "total_cost_usd_mean": _mean([r["total_cost_usd"] for r in rs]),
        }
    return out
