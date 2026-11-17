"""직무 적합도 채점 (오프라인 평가 지표). 생성 에이전트에는 쓰지 않는다 — 채점할 때만 쓴다.

편성표(Curriculum)를 채용공고 기술 가중치(data/eval/<직무>/weights.json)로 채점한다.

기술 s의 점수 = 매칭 단계 × 깊이
  매칭 단계: 그 기술 자체 1.0 | 대체 기술(같은 alt 묶음, 예: PyTorch↔TensorFlow)만 있음 0.5 | 없음 0
  깊이: 언급 0.3 (교과 내용·목표에만) | 실습 0.7 (실습·프로젝트 시간이 있는 교과) | 평가 연결 1.0 (실습 + 평가·퀴즈·숙련목표에도 나옴)
직무 적합도 = Σ(가중치 × 기술 점수) / Σ 가중치 × 100   (핵심·일반 등급 기술만, 드문 기술 제외)
딸려 오는 기술: skills.json의 implied_by_patterns 도구가 나오면 그 기술을 '언급' 수준으로 인정 (한 방향만, 지금은 Python만)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.models import Curriculum, Subject

EVAL_DIR = Path(__file__).resolve().parents[2] / "data" / "eval"
DEPTH = {"none": 0.0, "mention": 0.3, "implied": 0.3, "practice": 0.7, "assessed": 1.0}
SIBLING = 0.5
DEPTH_KO = {"none": "없음", "mention": "언급", "implied": "딸림", "practice": "실습", "assessed": "평가 연결"}


@dataclass
class Taxonomy:
    skills: dict
    groups: dict
    patterns: dict[str, list[re.Pattern]]
    implied: dict[str, list[re.Pattern]]

    @classmethod
    def load(cls, path: Path) -> Taxonomy:
        t = json.loads(path.read_text(encoding="utf-8"))
        pats: dict[str, list[re.Pattern]] = {}
        for sid, s in t["skills"].items():
            ps = [re.compile(p, re.IGNORECASE) for p in s.get("patterns", []) + s.get("curriculum_patterns", [])]
            ps += [re.compile(p) for p in s.get("patterns_cs", [])]
            pats[sid] = ps
        implied = {sid: [re.compile(p, re.IGNORECASE) for p in s["implied_by_patterns"]]
                   for sid, s in t["skills"].items() if s.get("implied_by_patterns")}
        return cls(t["skills"], t["_groups"], pats, implied)

    def find(self, text: str) -> set[str]:
        return {sid for sid, ps in self.patterns.items() if any(p.search(text) for p in ps)}


def _taught_text(s: Subject) -> str:
    return " \n".join([s.name, *s.topics, *s.objectives, *s.concepts_taught])


def _assessed_text(s: Subject, cur: Curriculum) -> str:
    parts = [s.assessment]
    for q in s.quiz:
        parts += [q.question, *q.choices, q.explanation]
    parts += [t.text for t in cur.skill_targets if s.id in t.subject_ids or t.id in s.skill_target_ids]
    return " \n".join(p for p in parts if p)


def _has_practice(s: Subject) -> bool:
    return s.track == "capstone" or (s.hours.practice or 0) > 0 or (s.hours.project or 0) > 0


def subject_depths(cur: Curriculum, tax: Taxonomy) -> dict[str, dict[str, str]]:
    """{skill: {subject_name: depth}}"""
    out: dict[str, dict[str, str]] = {}
    for course in cur.courses:
        for s in course.subjects:
            taught, assessed = tax.find(_taught_text(s)), tax.find(_assessed_text(s, cur))
            for sk in taught | assessed:
                if not _has_practice(s):
                    d = "mention"
                elif sk in assessed and sk in taught:
                    d = "assessed"
                else:
                    d = "practice"
                prev = out.setdefault(sk, {}).get(s.name, "none")
                if DEPTH[d] > DEPTH[prev]:
                    out[sk][s.name] = d
            text = _taught_text(s)
            for sk, ps in tax.implied.items():  # 딸려 오는 기술: 직접 안 나왔을 때만 '언급'으로
                if sk not in taught and sk not in assessed and any(p.search(text) for p in ps):
                    out.setdefault(sk, {}).setdefault(s.name, "implied")
    return out


def score(cur: Curriculum, weights: dict, tax: Taxonomy) -> dict:
    found = subject_depths(cur, tax)
    best = {sk: max(subs.items(), key=lambda kv: DEPTH[kv[1]]) for sk, subs in found.items()}
    rows, num, den = [], 0.0, 0.0
    for sid, w in weights["skills"].items():
        if w["tier"] == "rare" or sid not in tax.skills:
            continue
        if sid in best:
            subj, depth = best[sid]
            match, credit, via = "exact", DEPTH[depth], sid
        else:
            alt = tax.skills[sid].get("alt")
            sibs = [(sk, *best[sk]) for sk in best if alt and tax.skills[sk].get("alt") == alt]
            if sibs:
                via, subj, depth = max(sibs, key=lambda x: DEPTH[x[2]])
                match, credit = "sibling", SIBLING * DEPTH[depth]
            else:
                via, subj, depth, match, credit = "", "", "none", "none", 0.0
        num += w["weight"] * credit
        den += w["weight"]
        rows.append({"skill": sid, "name": w["name"], "tier": w["tier"], "weight": w["weight"], "match": match,
                     "via": via if match == "sibling" else "", "depth": depth, "subject": subj,
                     "credit": round(credit, 3)})
    core = [r for r in rows if r["tier"] == "core"]
    all_subj = [s for c in cur.courses for s in c.subjects]
    total_h = sum(s.hours.total for s in all_subj) or 1
    unmatched = [s for s in all_subj if not tax.find(_taught_text(s) + " " + _assessed_text(s, cur))]
    return {
        "score": round(100 * num / den, 1) if den else 0.0,
        "core_covered": sum(r["credit"] >= DEPTH["practice"] for r in core),
        "core_total": len(core),
        "missing_core": [r["name"] for r in core if r["credit"] == 0],
        "weak_core": [f"{r['name']}({DEPTH_KO[r['depth']]}{'·대체' if r['match'] == 'sibling' else ''})"
                      for r in core if 0 < r["credit"] < DEPTH["practice"]],
        "missing_general": [r["name"] for r in rows if r["tier"] == "general" and r["credit"] == 0],
        "unrelated_hours_ratio": round(sum(s.hours.total for s in unmatched) / total_h, 3),
        "unrelated_subjects": [s.name for s in unmatched],
        "skills": sorted(rows, key=lambda r: -r["weight"]),
    }


def evaluate(cur: Curriculum, job: str = "ai_engineer") -> dict:
    d = EVAL_DIR / job
    tax = Taxonomy.load(d / "skills.json")
    w = json.loads((d / "weights.json").read_text(encoding="utf-8"))
    main, jr = score(cur, w["all"], tax), score(cur, w["junior_stated"], tax)
    return {"job": job, "n_postings": w["all"]["n_postings"], **main,
            "score_junior_stated": jr["score"], "params": {"depth": DEPTH, "sibling": SIBLING}}
