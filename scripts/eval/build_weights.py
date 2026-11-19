"""수집한 공고 → 기술 추출 → 기술별 가중치. (평가 지표용, 생성 에이전트에는 보여 주지 않는다)

입력: data/eval/ai_engineer/postings_raw*.jsonl, skills.json
출력: postings.jsonl (공고별 기술과 근거 문장), weights.json (기술별 등장률·가중치·등급), unmatched.txt (이름표 보강 후보)

    python scripts/eval/build_weights.py
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

DIR = Path(__file__).resolve().parents[2] / "data" / "eval" / "ai_engineer"
PREF_WEIGHT = 0.5          # 우대사항 등장은 자격요건의 절반으로 센다
CORE_REQ_RATE = 0.30       # 자격요건 등장률이 이 이상이면 핵심
MIN_WEIGHT = 0.10          # 가중치가 이 미만이면 드문 기술(점수 제외)
NON_TECH = re.compile(r"(학위|석사|박사|학사|졸업|경력|연차|병역|전문연구요원|해외|영어|english|degree|years|논문|학회|저널|"
                      r"커뮤니케이션|협업|communication|collaborat|포트폴리오|우대합니다|결격)", re.IGNORECASE)
ALT = re.compile(r"(또는|\bor\b|중 하나|하나 이상|one of)", re.IGNORECASE)  # "PyTorch 또는 JAX" — 같은 그룹 기술을 하나만 요구
TECHY = re.compile(r"([A-Za-z]{3,}|경험|활용|구현|개발|이해)")


def load_taxonomy() -> tuple[dict, list[tuple[str, re.Pattern]], list[dict]]:
    tax = json.loads((DIR / "skills.json").read_text(encoding="utf-8"))
    pats = []
    for sid, s in tax["skills"].items():
        for p in s.get("patterns", []):
            pats.append((sid, re.compile(p, re.IGNORECASE)))
        for p in s.get("patterns_cs", []):
            pats.append((sid, re.compile(p)))
    rules = [{**r, "_p": re.compile(r["pattern"], re.IGNORECASE), "_c": re.compile(r["if_line_matches"], re.IGNORECASE)}
             for r in tax.get("context_rules", [])]
    return tax, pats, rules


SKIP = re.compile(json.loads((DIR / "skills.json").read_text(encoding="utf-8")).get("_skip_lines", "$^"), re.IGNORECASE)


def skills_in(line: str, pats, rules) -> set[str]:
    found = {sid for sid, p in pats if p.search(line)}
    for r in rules:
        if r["_p"].search(line):
            found.add(r["then"] if r["_c"].search(line) else r["else"])
    return found


def career_tag(r: dict) -> str:
    text = r.get("career_text") or ""
    if r.get("newcomer") or re.search(r"(신입|경력 ?무관|주니어|junior|jr\.)", text + " " + (r.get("title") or ""), re.IGNORECASE):
        return "junior_stated"
    mc = r.get("min_career")
    if mc is not None and mc <= 2:
        return "junior_stated"
    m = re.search(r"(\d+)\s*(\+|년 이상)", text)
    if m and int(m.group(1)) <= 2:
        return "junior_stated"
    if m or (mc is not None and mc > 2):
        return "over_junior"
    return "unstated"


def norm(s: str) -> str:
    return re.sub(r"[\s\(\)\[\]·,\-]+|\(.*?\)", "", (s or "").lower())


def load_postings() -> list[dict]:
    rows, seen = [], set()
    for f in sorted(DIR.glob("postings_raw*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            key = (norm(re.sub(r"\(.*?\)", "", r.get("company") or "")), norm(r.get("title"))[:40])
            if key in seen:
                continue
            seen.add(key)
            rows.append(r)
    return rows


def line_credit(got: set[str], line: str, group: dict) -> dict[str, float]:
    """같은 그룹 기술 k개가 '또는/중 하나'로 나열되면 각 1/k건, 아니면 1건."""
    credit = {s: 1.0 for s in got}
    if ALT.search(line):
        by_group: dict[str, list[str]] = {}
        for s in got:
            by_group.setdefault(group[s], []).append(s)
        for members in by_group.values():
            if len(members) > 1:
                for s in members:
                    credit[s] = 1 / len(members)
    return credit


def extract(rows, pats, rules, group):
    out, unmatched = [], []
    for r in rows:
        req, pref, ev = {}, {}, {}
        for kind, lines in (("required", r.get("qualifications") or []), ("preferred", r.get("preferred") or [])):
            for ln in lines:
                if SKIP.search(ln):  # 학위·논문·학회 줄은 기술로 세지 않는다
                    continue
                got = skills_in(ln, pats, rules)
                bucket = req if kind == "required" else pref
                for sk, c in line_credit(got, ln, group).items():
                    bucket[sk] = max(bucket.get(sk, 0.0), c)  # 공고 하나에서 기술 하나는 최대 1건
                for s in got:
                    ev.setdefault(s, []).append(f"[{'자격' if kind == 'required' else '우대'}] {ln[:200]}")
                if not got and TECHY.search(ln) and not NON_TECH.search(ln):
                    unmatched.append(f"{r.get('company')} | {ln[:160]}")
        out.append({"id": r["id"], "company": r.get("company"), "title": r.get("title"), "url": r.get("url"),
                    "source": r.get("source"), "collected": r.get("collected"), "career_tag": career_tag(r),
                    "career_text": r.get("career_text") or ("신입" if r.get("newcomer") else ""),
                    "required": {k: round(v, 3) for k, v in sorted(req.items())},
                    "preferred": {k: round(v, 3) for k, v in sorted(pref.items()) if k not in req},
                    "evidence": ev})
    return out, unmatched


def weigh(postings: list[dict], tax: dict) -> dict:
    n = len(postings) or 1
    req, pref = Counter(), Counter()
    greq, gpref = Counter(), Counter()
    group = {sid: s["group"] for sid, s in tax["skills"].items()}
    for p in postings:
        for k, v in p["required"].items():
            req[k] += v
        for k, v in p["preferred"].items():
            pref[k] += v
        gr = {group[s] for s in p["required"]}
        greq.update(gr)
        gpref.update({group[s] for s in p["preferred"]} - gr)
    skills = {}
    for sid, s in tax["skills"].items():
        r, q = req[sid] / n, pref[sid] / n
        w = r + PREF_WEIGHT * q
        tier = "core" if r >= CORE_REQ_RATE else "general" if w >= MIN_WEIGHT else "rare"
        skills[sid] = {"name": s["name"], "group": s["group"], "required_n": round(req[sid], 2), "preferred_n": round(pref[sid], 2),
                       "required_rate": round(r, 3), "preferred_rate": round(q, 3), "weight": round(w, 3), "tier": tier}
    groups = {g: {"name": name, "required_rate": round(greq[g] / n, 3), "preferred_rate": round(gpref[g] / n, 3),
                  "weight": round(greq[g] / n + PREF_WEIGHT * gpref[g] / n, 3)}
              for g, name in tax["_groups"].items()}
    return {"n_postings": len(postings), "skills": dict(sorted(skills.items(), key=lambda kv: -kv[1]["weight"])),
            "groups": dict(sorted(groups.items(), key=lambda kv: -kv[1]["weight"]))}


def compare(a: dict, b: dict, k: int = 15) -> dict:
    top = lambda w: [s for s, v in w["skills"].items() if v["weight"] > 0][:k]
    ta, tb = top(a), top(b)
    return {"top_k": k, "overlap": len(set(ta) & set(tb)), "only_all": [s for s in ta if s not in tb],
            "only_junior_stated": [s for s in tb if s not in ta],
            "tier_changes": {s: [a["skills"][s]["tier"], b["skills"][s]["tier"]] for s in a["skills"]
                             if a["skills"][s]["tier"] != b["skills"][s]["tier"]}}


def main() -> None:
    tax, pats, rules = load_taxonomy()
    rows = load_postings()
    postings, unmatched = extract(rows, pats, rules, {sid: s["group"] for sid, s in tax["skills"].items()})
    with (DIR / "postings.jsonl").open("w", encoding="utf-8") as f:
        for p in postings:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    use = [p for p in postings if p["career_tag"] != "over_junior"]
    junior = [p for p in use if p["career_tag"] == "junior_stated"]
    w_all, w_jr = weigh(use, tax), weigh(junior, tax)
    result = {"_doc": "공고 하나에서 기술 하나는 최대 1건, 'A 또는 B'처럼 같은 그룹 대체 기술은 1/k건으로 센다. 가중치 w = 자격요건 등장률 + 0.5 × 우대사항 등장률. 등급: 핵심(자격요건 등장률 ≥ 0.30), 일반(w ≥ 0.10), 드문(나머지, 점수 제외). "
                      "all = 경력 미기재 포함(기본), junior_stated = 신입·주니어 명시 공고만(비교용).",
              "params": {"pref_weight": PREF_WEIGHT, "core_required_rate": CORE_REQ_RATE, "min_weight": MIN_WEIGHT},
              "career_tags": dict(Counter(p["career_tag"] for p in postings)),
              "all": w_all, "junior_stated": w_jr, "comparison": compare(w_all, w_jr)}
    (DIR / "weights.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (DIR / "unmatched.txt").write_text("\n".join(unmatched), encoding="utf-8")
    print(f"공고 {len(postings)}건 (중복 제거 후) · 경력 {result['career_tags']} · 사용 {len(use)}건 / 신입·주니어 명시 {len(junior)}건")
    print(f"이름표에 안 걸린 기술 후보 문장 {len(unmatched)}줄 → unmatched.txt")


if __name__ == "__main__":
    main()
