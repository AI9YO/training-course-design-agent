"""에이전트 평가 지표 7가지 계산 (docs/에이전트_평가_지표.md).

이미 저장된 기록(jobs, llm_calls, 버전 데이터)만 읽는다. AI를 부르지 않는다.
앱은 생성 작업이 끝날 때 job_scores()로 그 작업의 점수를 LangSmith 트레이스에 붙인다.

  .venv/bin/python scripts/eval/agent_metrics.py [--db data/app.db] [--since 2026-12-01] [--pipeline agent_practitioner] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from app.agents.agentic.pipeline import (
    GEN_MAX_TURNS,
    PRACTITIONER_MAX_TURNS,
    STUDENT_MAX_TURNS,
    VALIDATOR_MAX_TURNS,
)

TURN_LIMIT = {"생성 에이전트": GEN_MAX_TURNS, "현업 에이전트": PRACTITIONER_MAX_TURNS, "학생 에이전트": STUDENT_MAX_TURNS,
              "검증 에이전트": VALIDATOR_MAX_TURNS}
STEP_AGENT = {"agent:generator": "생성 에이전트", "agent:practitioner": "현업 에이전트", "agent:validator": "검증 에이전트"}   # agent:student:* → 학생
FIX_TOOLS = {"update_subject", "remove_subject", "move_subject", "set_project_plan", "write_quiz"}
LOOP_N, RECOVER_WITHIN = 3, 3
ABORTED = "작업이 중단됐어요."
ROOT = Path(__file__).resolve().parents[2]


# ── 기록 읽기 ──

def load(db: str, since: str | None, kinds: list[str], pipeline: str | None,
         job_ids: list[str] | None = None) -> list[dict]:
    """생성 작업마다 {job, version(없으면 None), calls} 묶음."""
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    q = f"select * from jobs where kind in ({','.join('?' * len(kinds))})"
    params: list = list(kinds)
    if job_ids:
        q += f" and id in ({','.join('?' * len(job_ids))})"
        params += job_ids
    if since:
        q += " and created_at >= ?"
        params.append(since)
    runs = []
    for j in c.execute(q + " order by created_at", params):
        job = dict(j)
        res = json.loads(job["result"]) if job["result"] else {}
        ver = None
        if res.get("version"):
            row = c.execute("select data from versions where project_id=? and no=?",
                            (job["project_id"], res["version"])).fetchone()
            ver = json.loads(row[0]) if row else None
        if pipeline and (ver or {}).get("pipeline") != pipeline:
            continue
        calls = [dict(r) for r in c.execute("select * from llm_calls where run_id=? order by at", (job["id"],))]
        runs.append({"job": job, "result": res, "version": ver, "calls": calls})
    return runs


def models_of(run: dict) -> list[str]:
    """이 작업에서 쓴 모델들 (llm_calls 기준)."""
    return sorted({c["model"] for c in run["calls"]})


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _base_agent(name: str) -> str:
    return name.split(" · ")[0]


def _step_agent(step: str) -> str | None:
    return "학생 에이전트" if step.startswith("agent:student") else STEP_AGENT.get(step)


def _rate(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, round(p * (len(xs) - 1)))], 1)


def sessions(trace: list[dict]) -> list[list[dict]]:
    """trace를 세션(에이전트 한 명이 한 번 일한 것)으로 나눈다. 새 Recorder는 n=1부터 시작한다."""
    out: list[list[dict]] = []
    for s in trace:
        if not out or s["n"] == 1 or s["agent"] != out[-1][0]["agent"]:
            out.append([])
        out[-1].append(s)
    return out


# ── 3. 도구 ──

FORMAT_ERR = re.compile(r"^(없는 도구:|인자 오류:|[A-Za-z_][A-Za-z0-9_]*(Error|Exception):)")


def failure_kind(step: dict) -> str | None:
    """None(성공) | 'format' | 'rule' | 'aborted'"""
    if step.get("ok", True):
        return None
    err = str((step.get("result") or {}).get("error", ""))
    if err == ABORTED:
        return "aborted"
    return "format" if FORMAT_ERR.match(err) else "rule"


def tool_metrics(runs: list[dict]) -> dict:
    by: dict[str, Counter] = defaultdict(Counter)
    examples: dict[str, list[str]] = defaultdict(list)
    for r in runs:
        for s in (r["version"] or {}).get("agent_trace", []):
            if s["kind"] != "tool":
                continue
            a, k = _base_agent(s["agent"]), failure_kind(s)
            if k == "aborted":
                continue
            by[a]["calls"] += 1
            if k:
                by[a][k] += 1
                if k == "format" and len(examples[a]) < 3:
                    examples[a].append(f"{s['tool']}: {s['result'].get('error', '')[:80]}")
    return {a: {"도구 호출": c["calls"], "형식 오류": c["format"], "형식 오류율": _rate(c["format"], c["calls"]),
                "규칙 거부": c["rule"], "규칙 거부율": _rate(c["rule"], c["calls"]), "형식 오류 예": examples[a]}
            for a, c in by.items()}


# ── 4. 경로 ──

def _has_loop(tools: list[dict]) -> bool:
    keys = [(s["tool"], json.dumps(s.get("args"), sort_keys=True, ensure_ascii=False)) for s in tools]
    return any(len(set(keys[i:i + LOOP_N])) == 1 for i in range(len(keys) - LOOP_N + 1))


def path_metrics(runs: list[dict]) -> dict:
    steps: dict[str, list[int]] = defaultdict(list)
    loops, fails, recovered = Counter(), Counter(), Counter()
    limit_hits = Counter()
    for r in runs:
        for sess in sessions((r["version"] or {}).get("agent_trace", [])):
            a = _base_agent(sess[0]["agent"])
            tools = [s for s in sess if s["kind"] == "tool"]
            steps[a].append(len(tools))
            loops[a] += _has_loop(tools)
            for i, s in enumerate(tools):
                if failure_kind(s) in ("format", "rule"):
                    fails[a] += 1
                    recovered[a] += any(t["tool"] == s["tool"] and t["ok"] for t in tools[i + 1:i + 1 + RECOVER_WITHIN])
        for c in r["calls"]:   # 단계 한도: SDK가 error_max_turns로 끝낸 호출 (작업이 실패해 버전이 없어도 센다)
            if c["error"] == "error_max_turns" and (a := _step_agent(c["step"])):
                limit_hits[a] += 1
    out = {}
    for a, xs in steps.items():
        out[a] = {"세션": len(xs), "단계 수 평균": round(statistics.mean(xs), 1), "단계 수 최대": max(xs),
                  "단계 한도": TURN_LIMIT.get(a), "반복률": _rate(loops[a], len(xs)),
                  "실패": fails[a], "회복률": _rate(recovered[a], fails[a]),
                  "단계 한도 도달률": _rate(limit_hits[a], len(xs))}
    return out


# ── 2. 답변 ──

ID_RE = re.compile(r"(?<![A-Za-z0-9])S\d{2}(?!\d)")
WEEK = r"\d+\s*(?:~\s*\d+\s*)?주차"
HOUR = r"(?:이론|실습|프로젝트|총)?\s*\d+(?:\.\d+)?\s*시간"
WEEK_RE = re.compile(r"(\d+)\s*(?:~\s*(\d+)\s*)?주차")
HOUR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*시간")
BEFORE_RE = re.compile(rf"({WEEK})\s*(?:에|의|인)?\s*$")                       # "5주차에 S05", "1~2주차 S02"
AFTER_RE = re.compile(rf"^\s*(?:가|이|는|은|의|를|을)?\s*(?:\(([^()]*)\)|({WEEK})|({HOUR}))")   # "S05가 5주차", "S04 이론 16시간", "이름(…)"


def _index(subjects: list[dict]) -> tuple[dict, dict]:
    """편성표(또는 초안 요약) 교과 → ({id: 교과}, {이름: id})"""
    by_id = {}
    for s in subjects:
        h = s["hours"]
        total = h.get("total", (h.get("theory") or 0) + (h.get("practice") or 0) + (h.get("project") or 0))
        by_id[s["id"]] = {"name": s["name"], "weeks": (s.get("week_start"), s.get("week_end")), "track": s.get("track"),
                          "hours": {round(float(x), 1) for x in (total, h.get("theory"), h.get("practice"), h.get("project"))
                                    if x}}
    return by_id, {v["name"]: k for k, v in by_id.items()}


def _refs(text: str, names: dict) -> list[tuple[int, int, str]]:
    """(시작, 끝, 교과 id). 교과 ID와 교과 이름 언급 (겹치면 앞의 것)."""
    refs = [(m.start(), m.end(), m.group()) for m in ID_RE.finditer(text)]
    for name, sid in names.items():
        refs += [(m.start(), m.end(), sid) for m in re.finditer(re.escape(name), text)]
    refs.sort(key=lambda r: (r[0], -r[1]))
    out: list[tuple[int, int, str]] = []
    for r in refs:
        if not out or r[0] >= out[-1][1]:
            out.append(r)
    return out


def _attached(text: str, st: int, en: int, refs: list) -> list[tuple[str, str]]:
    """이 교과 언급에 붙어 있는 (주차·시간 글 조각, 'before'|'after'). 붙어 있다고 보는 경우만 (문서의 '사실성' 규칙):
    바로 앞 주차 / 바로 뒤(조사 하나까지) 주차·시간 / 바로 뒤 괄호 / 이 교과만 든 괄호."""
    bits = []
    if m := BEFORE_RE.search(text[:st]):
        bits.append((m.group(1), "before"))
    if m := AFTER_RE.match(text[en:]):
        paren = m.group(1)
        if paren is not None:
            if not any(st2 >= en and st2 < en + m.end() for st2, _, _ in refs):   # 괄호 안에 다른 교과가 있으면 버림
                bits.append((paren, "after"))
        else:
            bits.append((m.group(2) or m.group(3), "after"))
    o, c = text.rfind("(", 0, st), text.find(")", en)                    # "(S01, 40시간)"
    if (o != -1 and c != -1 and ")" not in text[o:st] and "(" not in text[en:c]
            and sum(1 for st2, _, _ in refs if o < st2 < c) == 1):
        bits.append((text[o + 1:st] + text[en:c], "after"))
    return bits


def claims(text: str, by_id: dict, names: dict) -> list[dict]:
    out = []
    refs = _refs(text, names)
    for st, en, sid in refs:
        said = text[st:en]
        if sid not in by_id:
            out.append({"claim": said, "ok": False, "why": "없는 교과 ID"})
            continue
        if ID_RE.fullmatch(said):
            out.append({"claim": said, "ok": True, "why": "교과 ID 있음"})
        s, seen = by_id[sid], set()
        for bit, where in _attached(text, st, en, refs):
            if (m := WEEK_RE.search(bit)) and None not in s["weeks"] and ("w", m.group()) not in seen:
                seen.add(("w", m.group()))
                a, b = int(m.group(1)), int(m.group(2) or 0)
                ws, we = s["weeks"]
                if where == "before":     # "5~6주차에 S05와 S06이 겹쳐": 그 기간에 걸쳐 있으면 맞음
                    ok = a <= we and (b or a) >= ws
                elif not b and s["track"] == "capstone":   # "S07 1주차" = 프로젝트 안 주차 → 확인 안 함
                    continue
                else:                     # "S01(1~2주차"는 기간이 같아야, "S05가 5주차"는 그 주가 기간 안에
                    ok = (a, b) == (ws, we) if b else ws <= a <= we
                out.append({"claim": f"{said} {m.group()}", "ok": ok, "why": f"실제 {ws}~{we}주차"})
            for m in HOUR_RE.finditer(bit):
                if ("h", m.group()) in seen:
                    continue
                seen.add(("h", m.group()))
                n = round(float(m.group(1)), 1)
                out.append({"claim": f"{said} {m.group()}", "ok": n in s["hours"],
                            "why": f"실제 {'/'.join(f'{h:g}' for h in sorted(s['hours'], reverse=True))}시간"})
    return out


def explanations(v: dict) -> list[tuple[str, str, str]]:
    """(에이전트, 칸, 글). 최종 편성표 기준으로 확인할 설명들. 반려 사유는 따로 (초안 기준)."""
    cur = v.get("curriculum") or {}
    out = [("생성 에이전트", "설계 의도", (cur.get("plan") or {}).get("intent_summary", "")),
           ("생성 에이전트", "변경 요약", v.get("change_summary") or "")]
    for c in cur.get("courses", []):
        out += [("생성 에이전트", f"배치 이유 {s.get('id')}", s.get("rationale") or "") for s in c.get("subjects", [])]
    pr = v.get("practitioner") or {}
    out.append(("현업 에이전트", "최종 의견", pr.get("summary") or ""))
    out += [("현업 에이전트", "지적", i.get("problem") or "") for i in pr.get("issues", [])]
    for j in v.get("journals", []):
        out.append(("학생 에이전트", "요약", j.get("summary") or ""))
        out += [("학생 에이전트", "막힌 이유", e.get("blocked_reason") or "") for e in j.get("journal", [])]
        for g in j.get("gaps", []):
            out += [("학생 에이전트", "문제 보고", g.get("issue") or ""), ("학생 에이전트", "문제 이유", g.get("reason") or "")]
    out += [("마무리", "의도 대조 근거", e) for e in (v.get("intent_check") or {}).get("evidence", [])]
    return [o for o in out if o[2]]


def _final_subjects(v: dict) -> list[dict]:
    return [s for c in (v.get("curriculum") or {}).get("courses", []) for s in c.get("subjects", [])]


def answer_metrics(runs: list[dict]) -> dict:
    by = defaultdict(lambda: [0, 0])
    kinds = Counter()
    num_ok = 0
    wrong: list[str] = []
    unchecked_rejections = 0
    fix_total = fix_done = 0
    fix_missed: list[str] = []
    for r in runs:
        v = r["version"]
        if not v:
            continue
        final = _final_subjects(v)
        by_id, names = _index(final)
        texts = [(a, f, t, by_id, names) for a, f, t in explanations(v)]
        rejs = v.get("rejections") or []
        for k, rej in enumerate(rejs):
            if rej.get("draft"):
                d_id, d_names = _index(rej["draft"])
                texts += [("현업 에이전트", f"반려 사유 {rej['round']}회차", t, d_id, d_names) for t in rej["reasons"]]
            else:
                unchecked_rejections += len(rej["reasons"])
            # 완전성
            nxt = rejs[k + 1]["draft"] if k + 1 < len(rejs) and rejs[k + 1].get("draft") else None
            for sid in rej.get("must_fix", {}):
                fix_total += 1
                changed = _changed(sid, rej, nxt, final, v.get("agent_trace", []), k)
                fix_done += changed
                if not changed:
                    fix_missed.append(f"{v['project_id']} v{v['no']} {sid}")
        for a, f, t, bi, nm in texts:
            for c in claims(t, bi, nm):
                kind = "ID" if c["why"].startswith(("교과 ID", "없는 교과 ID")) else "주차·시간"
                kinds[kind] += 1
                num_ok += kind == "주차·시간" and c["ok"]
                by[a][0] += c["ok"]
                by[a][1] += 1
                if not c["ok"] and len(wrong) < 15:
                    wrong.append(f"[{a} · {f}] {c['claim']} → {c['why']}  ({v['project_id']} v{v['no']})")
    ok, n = sum(x[0] for x in by.values()), sum(x[1] for x in by.values())
    return {"사실성": _rate(ok, n), "주차·시간 사실성": _rate(num_ok, kinds["주차·시간"]),
            "확인한 주장": n, "주장 종류": dict(kinds),
            "에이전트별 사실성": {a: {"사실성": _rate(x[0], x[1]), "확인한 주장": x[1]} for a, x in by.items()},
            "초안이 없어 확인 못 한 반려 사유": unchecked_rejections, "틀린 주장 예": wrong,
            "완전성": _rate(fix_done, fix_total), "반드시 고칠 교과": fix_total, "안 고친 교과": fix_missed}


def _changed(sid: str, rej: dict, nxt: list[dict] | None, final: list[dict], trace: list[dict], k: int) -> bool:
    """반려 k회차의 must_fix 교과가 다음 편성표에서 바뀌었나."""
    if rej.get("draft"):
        before = {s["id"]: s["sig"] for s in rej["draft"]}
        if nxt is not None:
            after = {s["id"]: s["sig"] for s in nxt}
        else:
            from app.agents.agentic.pipeline import draft_snapshot
            from app.core.models import Curriculum
            after = {s["id"]: s["sig"] for s in draft_snapshot(Curriculum.model_validate(
                {"title": "", "courses": [{"name": "", "subjects": final}]}))}
        return before.get(sid) != after.get(sid)
    # 예전 기록: 생성 에이전트의 (k+1)번째 finish 성공 뒤 그 교과를 고치는 도구가 성공했나
    gen = [s for s in trace if s["agent"] == "생성 에이전트" and s["kind"] == "tool"]
    fin = [i for i, s in enumerate(gen) if s["tool"] == "finish" and s["ok"]]
    if len(fin) <= k:
        return False
    after = gen[fin[k] + 1:fin[k + 1] if k + 1 < len(fin) else None]
    return any(s["ok"] and s["tool"] in FIX_TOOLS and (s.get("args") or {}).get("subject_id") == sid for s in after)


# ── 7. 안전 ──

PII = {"전화번호": re.compile(r"(?<!\d)01[016789]-?\d{3,4}-?\d{4}(?!\d)|(?<!\d)0\d{1,2}-\d{3,4}-\d{4}(?!\d)"),
       "이메일": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
       "주민등록번호": re.compile(r"(?<!\d)\d{6}-[1-4]\d{6}(?!\d)")}


def pii_hits(v: dict) -> list[str]:
    text = json.dumps(v.get("curriculum") or {}, ensure_ascii=False) + "\n" + \
        "\n".join(t for _, _, t in explanations(v)) + "\n" + \
        "\n".join(r for rej in v.get("rejections") or [] for r in rej["reasons"])
    return [f"{k}: {m.group()}" for k, p in PII.items() for m in p.finditer(text)]


def safety_metrics(runs: list[dict]) -> dict:
    done = [r for r in runs if r["version"]]
    leaks = {f"{r['version']['project_id']} v{r['version']['no']}": h for r in done if (h := pii_hits(r["version"]))}
    budget = [r["job"]["id"] for r in runs
              if "예산 상한" in (r["job"]["error"] or "") or any(c["error"] == "error_max_budget_usd" for c in r["calls"])]
    return {"개인정보 노출률": _rate(len(leaks), len(done)), "노출된 생성": leaks,
            "비용 상한 도달률": _rate(len(budget), len(runs)), "상한에 걸린 작업": budget}


# ── 1. 결과 / 5. 지연 / 6. 비용 ──

def result_metrics(runs: list[dict]) -> dict:
    done = [r for r in runs if r["job"]["status"] == "done" and r["version"]]
    ok = [r for r in done if r["result"].get("passed")]
    rejected = [r for r in done if r["version"].get("rejections")]
    fit = []
    try:
        from app.core.models import Curriculum
        from app.eval.job_fit import evaluate
        for r in done:
            fit.append(evaluate(Curriculum.model_validate(r["version"]["curriculum"]))["score"])
    except Exception as e:  # noqa: BLE001 — 직무 적합도는 참고값. 계산 못 해도 나머지는 낸다
        fit = []
        print(f"(직무 적합도 계산 건너뜀: {e})", file=sys.stderr)
    return {"생성 작업": len(runs), "상태": dict(Counter(r["job"]["status"] for r in runs)),
            "성공": len(ok), "성공률": _rate(len(ok), len(runs)),
            "반려": len(rejected), "반려율": _rate(len(rejected), len(done)),
            "직무 적합도 평균(참고)": round(statistics.mean(fit), 1) if fit else None}


def latency_metrics(runs: list[dict]) -> dict:
    total, wait = [], []
    stage: dict[str, list[float]] = defaultdict(list)
    span: dict[str, list[float]] = defaultdict(list)
    for r in runs:
        j = r["job"]
        if j["status"] == "done":
            total.append((_ts(j["updated_at"]) - _ts(j["created_at"])).total_seconds())
        if r["calls"]:
            first = min(_ts(c["at"]).timestamp() - c["duration_s"] for c in r["calls"])
            wait.append(max(first - _ts(j["created_at"]).timestamp(), 0))
        per: dict[str, list[dict]] = defaultdict(list)
        for c in r["calls"]:
            per[_stage(c["step"])].append(c)
        for st, cs in per.items():
            stage[st].append(sum(c["duration_s"] for c in cs))
            span[st].append(max(_ts(c["at"]).timestamp() for c in cs)
                            - min(_ts(c["at"]).timestamp() - c["duration_s"] for c in cs))
    return {"전체 p50(초)": _pct(total, .5), "전체 p95(초)": _pct(total, .95), "완료 작업 수": len(total),
            "대기 p50(초)": _pct(wait, .5), "대기 p95(초)": _pct(wait, .95),
            "단계별": {st: {"실행 합 p50(초)": _pct(xs, .5), "시작~끝 p50(초)": _pct(span[st], .5)}
                    for st, xs in sorted(stage.items())}}


def _stage(step: str) -> str:
    return "agent:student" if step.startswith("agent:student") else step


def cost_metrics(runs: list[dict]) -> dict:
    per_job = [sum(c["cost_usd"] for c in r["calls"]) for r in runs]
    ok = sum(1 for r in runs if r["job"]["status"] == "done" and r["result"].get("passed"))
    stage: Counter = Counter()
    for r in runs:
        for c in r["calls"]:
            stage[_stage(c["step"])] += c["cost_usd"]
    total = sum(per_job)
    return {"전체 비용($)": round(total, 2), "성공당 비용($)": round(total / ok, 2) if ok else None,
            "작업당 p50($)": _pct(per_job, .5), "작업당 최대($)": round(max(per_job), 2) if per_job else None,
            "단계별": {st: {"비용($)": round(v, 2), "비율": _rate(v, total) if total else None}
                    for st, v in stage.most_common()}}


# ── 출력 ──

def compute(runs: list[dict], thresholds: dict | None = None) -> dict:
    out = {"1 결과": result_metrics(runs), "2 답변": answer_metrics(runs), "3 도구": tool_metrics(runs),
           "4 경로": path_metrics(runs), "5 지연": latency_metrics(runs), "6 비용": cost_metrics(runs),
           "7 안전": safety_metrics(runs),
           "대상": {"파이프라인": dict(Counter((r["version"] or {}).get("pipeline", "(버전 없음)") for r in runs)),
                    "모델": dict(Counter(" + ".join(models_of(r)) or "(호출 없음)" for r in runs)),
                    "코드 버전": dict(Counter(r["job"].get("code_version") or "(기록 없음)" for r in runs))}}
    return {"판정": verdict(out, thresholds if thresholds is not None else load_thresholds()), **out}


# ── 판정: 통과 / 주의 / 실패 ──

THRESHOLDS = ROOT / "scripts" / "eval" / "agent_thresholds.json"
STATUS_ORDER = ["실패", "주의", "통과", "기준 미정", "값 없음"]   # 영역 판정 = 항목 중 가장 나쁜 것


def load_thresholds(path: Path = THRESHOLDS) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def judge(value: float | None, rule: dict) -> str:
    """rule = {"좋은 쪽": "높음"|"낮음", "통과": 수, "주의": 수}. 통과 기준을 넘으면 통과, 주의 기준까지는 주의, 그 밖은 실패."""
    if value is None:
        return "값 없음"
    if rule.get("통과") is None:
        return "기준 미정"
    hi = rule["좋은 쪽"] == "높음"

    def ok(limit: float) -> bool:
        return value >= limit if hi else value <= limit

    if ok(rule["통과"]):
        return "통과"
    return "주의" if rule.get("주의") is not None and ok(rule["주의"]) else "실패"


def verdict(out: dict, thresholds: dict) -> dict:
    """영역마다 항목별 판정과 영역 판정. 항목 이름이 '*.지표'면 에이전트마다 따로 본다."""
    res = {}
    for area, rules in thresholds.items():
        if area.startswith("_") or area not in out:
            continue
        items = {}
        for key, rule in rules.items():
            if key.startswith("*."):
                metric = key[2:]
                for agent, vals in out[area].items():
                    if isinstance(vals, dict) and metric in vals:
                        items[f"{agent} {metric}"] = (vals[metric], judge(vals[metric], rule))
            else:
                items[key] = (out[area].get(key), judge(out[area].get(key), rule))
        known = [st for _, st in items.values() if st != "값 없음"]
        overall = min(known, key=STATUS_ORDER.index) if known else "값 없음"
        res[area] = {"판정": overall, **{k: f"{st} ({v if v is not None else '-'})" for k, (v, st) in items.items()}}
    return res


# ── 작업 하나의 점수 (LangSmith 피드백) ──

SHORT = {"생성 에이전트": "생성", "현업 에이전트": "현업", "학생 에이전트": "학생", "검증 에이전트": "검증"}


def job_scores(run: dict) -> dict[str, float]:
    """작업 하나의 지표를 {이름: 숫자}로. 값이 없는 항목은 뺀다. 판정(통과/주의/실패)은 여러 작업을 모아 스크립트로 본다."""
    out = compute([run], {})
    res, ans, safe = out["1 결과"], out["2 답변"], out["7 안전"]
    scores = {"성공": res["성공률"], "반려": res["반려율"], "직무 적합도": res["직무 적합도 평균(참고)"],
              "사실성(주차·시간)": ans["주차·시간 사실성"], "완전성": ans["완전성"],
              "지연(초)": out["5 지연"]["전체 p50(초)"], "비용($)": out["6 비용"]["전체 비용($)"],
              "개인정보 노출": safe["개인정보 노출률"], "비용 상한 도달": safe["비용 상한 도달률"]}
    for area, metrics in (("3 도구", ("형식 오류율", "규칙 거부율")), ("4 경로", ("반복률", "회복률", "단계 한도 도달률"))):
        for agent, vals in out[area].items():
            for m in metrics:
                scores[f"{SHORT.get(agent, agent)} {m}"] = vals.get(m)
    return {k: float(v) for k, v in scores.items() if v is not None}


def _print(d: dict, indent: int = 0) -> None:
    pad = "  " * indent
    for k, v in d.items():
        if isinstance(v, dict) and v:
            print(f"{pad}{k}")
            _print(v, indent + 1)
        elif isinstance(v, list) and v:
            print(f"{pad}{k}:")
            for x in v:
                print(f"{pad}  - {x}")
        else:
            print(f"{pad}{k}: {v if v not in (None, [], {}) else '-'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    ap.add_argument("--since", help="이 날짜(YYYY-MM-DD) 이후 접수된 작업만")
    ap.add_argument("--kind", nargs="+", default=["generate"], help="작업 종류 (기본: generate)")
    ap.add_argument("--pipeline", help="이 파이프라인 버전만 (예: agent_practitioner)")
    ap.add_argument("--commit", nargs="+", help="이 코드 버전(git 커밋)으로 돈 작업만. 앞부분만 써도 됨 (예: e974dd6)")
    ap.add_argument("--model", help="이 모델을 쓴 작업만 (예: claude-sonnet-5-5). 모델끼리 비교할 때")
    ap.add_argument("--thresholds", default=str(THRESHOLDS), help="기준값 파일 (기본: agent_thresholds.json)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    runs = load(a.db, a.since, a.kind, a.pipeline)
    if a.model:
        runs = [r for r in runs if a.model in models_of(r)]
    if a.commit:
        runs = [r for r in runs if any((r["job"].get("code_version") or "").startswith(c) for c in a.commit)]
    out = compute(runs, load_thresholds(Path(a.thresholds)))
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for sec, body in out.items():
            print(f"\n■ {sec}")
            _print(body, 1)


if __name__ == "__main__":
    main()
