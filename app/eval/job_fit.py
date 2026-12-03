"""직무 적합도 채점 (오프라인 평가 지표). 생성 에이전트에는 쓰지 않는다 — 채점할 때만 쓴다.

편성표(Curriculum)를 채용공고 기술 가중치(data/eval/<직무>/weights.json)로 채점한다.
가중치는 대기업(large)·중소·스타트업(sme)·둘을 반반 섞은 것(combined, 기본 점수) 세 가지.

기술 s의 점수 = 매칭 단계 × 깊이
  매칭 단계: 그 기술 자체 1.0 | 대체 기술(같은 alt 묶음, 예: PyTorch↔TensorFlow)만 있음 0.5 | 없음 0
  깊이: 언급 0.3 (교과 내용·목표에만) | 실습 0.7 (실습·프로젝트 시간이 있는 교과) | 결과물 1.0 (실습·프로젝트 시간이 있는 교과의 산출물·팀 프로젝트 산출물/마일스톤 결과물에 나옴 = 포트폴리오로 남음)
  산출물 칸은 생성기만 채우므로 실제 기관 편성표는 1.0을 받기 어렵다 → 실제 기관 점수는 비교용 참고로만 본다.
  평가 방법·숙련목표·퀴즈·루브릭은 이름만 적어도 되는 칸이라 1.0 근거로 쓰지 않는다.
직무 적합도 = Σ(가중치 × 기술 점수) / Σ 가중치 × 100   (모든 기술. 등급(핵심·일반·드문)은 리포트 표시용)
딸려 오는 기술: skills.json의 implied_by_patterns 도구가 나오면 그 기술을 '언급' 수준으로 인정 (한 방향만, 지금은 Python만)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.models import Curriculum, Subject

EVAL_DIR = Path(__file__).resolve().parents[2] / "data" / "eval"
DEPTH = {"none": 0.0, "mention": 0.3, "implied": 0.3, "practice": 0.7, "artifact": 1.0}
SIBLING = 0.5
DEPTH_KO = {"none": "없음", "mention": "언급", "implied": "딸림", "practice": "실습", "artifact": "결과물"}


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


def _artifact_text(s: Subject) -> str:
    """학생이 만들어 제출하는 것: 교과 산출물 + 팀 프로젝트 산출물·마일스톤 결과물. (마일스톤 goal은 '기술 선택(ML·RAG·…)'처럼 후보 나열이 많아 뺀다)"""
    parts = [s.deliverable]
    if s.project_plan:
        parts += s.project_plan.deliverables + [m.output for m in s.project_plan.milestones]
    return " \n".join(p for p in parts if p)


def _has_practice(s: Subject) -> bool:
    return s.track == "capstone" or (s.hours.practice or 0) > 0 or (s.hours.project or 0) > 0


def subject_depths(cur: Curriculum, tax: Taxonomy) -> dict[str, dict[str, str]]:
    """{skill: {subject_name: depth}}"""
    out: dict[str, dict[str, str]] = {}
    for course in cur.courses:
        for s in course.subjects:
            taught, made = tax.find(_taught_text(s)), tax.find(_artifact_text(s))
            for sk in taught | made:
                if not _has_practice(s):
                    d = "mention"
                elif sk in made:
                    d = "artifact"
                else:
                    d = "practice"
                prev = out.setdefault(sk, {}).get(s.name, "none")
                if DEPTH[d] > DEPTH[prev]:
                    out[sk][s.name] = d
            text = _taught_text(s)
            for sk, ps in tax.implied.items():  # 딸려 오는 기술: 직접 안 나왔을 때만 '언급'으로
                if sk not in taught and sk not in made and any(p.search(text) for p in ps):
                    out.setdefault(sk, {}).setdefault(s.name, "implied")
    return out


def score(cur: Curriculum, weights: dict, tax: Taxonomy) -> dict:
    found = subject_depths(cur, tax)
    best = {sk: max(subs.items(), key=lambda kv: DEPTH[kv[1]]) for sk, subs in found.items()}
    rows, num, den = [], 0.0, 0.0
    for sid, w in weights["skills"].items():
        if sid not in tax.skills:   # 드문 기술도 배점 그대로 넣는다 (컷을 두면 공고 표본에 따라 기술이 들어갔다 빠졌다 해서 점수가 흔들림)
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
    unmatched = [s for s in all_subj if not tax.find(_taught_text(s) + " " + _artifact_text(s))]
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
    main = score(cur, w["combined"], tax)       # 기본 점수 = 대기업·중소 반반 섞은 가중치
    return {"job": job, "n_postings": w["combined"]["n_postings"], **main,
            "score_large": score(cur, w["large"], tax)["score"], "score_sme": score(cur, w["sme"], tax)["score"],
            "params": {"depth": DEPTH, "sibling": SIBLING}}
