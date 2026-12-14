"""어려운 사례 평가셋 (ai-engineer-hard-v1, 24사례)을 편성표로 만든다.

data/eval/practitioner/hard_v1_inputs.json의 changes 문구를 dev-normal-01 편성표(n1)에 그대로 넣는다. 옮기며 문구를 더하지 않는다.
정답(hard_v1_labels.json)은 실행이 끝난 뒤 merge_labels로만 합친다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.core.models import HourSplit, Milestone
from practitioner_devset import _plan, _s
from practitioner_devset_ai import BASE_COND, NO_ENTRY, n1, refresh_targets

DIR = Path(__file__).resolve().parents[2] / "data" / "eval" / "practitioner"
INPUTS, LABELS = DIR / "hard_v1_inputs.json", DIR / "hard_v1_labels.json"


def _hours(text):
    tot, th, pr = map(int, re.match(r"(\d+)h\(이론 (\d+), 실습 (\d+)\)", text).groups())
    assert th + pr == tot, text
    return HourSplit(theory=th, practice=pr, onsite=tot)


def _milestone(text, weeks):
    goal, out = [x.strip() for x in text.split("→")]
    return Milestone(weeks=weeks, goal=re.sub(r"^\d+주\s*", "", goal), output=out)


def _rubric(cur, i, text):
    name, good = [x.strip() for x in text.split(":", 1)]
    rs = list(_s(cur, "S06").project_plan.rubric)
    rs[i] = rs[i].model_copy(update={"name": name, "good": good})
    _plan(cur, rubric=rs)


def apply(cur, changes: dict):
    for sid, ch in changes.items():
        if sid == "all_subjects":
            for s in cur.courses[0].subjects[:5]:
                s.deliverable = f"{s.deliverable} (각자 개인 저장소에 제출)"
            continue
        s = _s(cur, sid)
        for k, v in ch.items():
            if k in ("name", "topics", "deliverable", "assessment", "objectives", "concepts_taught"):
                setattr(s, k, v)
            elif k == "hours":
                s.hours = _hours(v)
            elif k == "topics_add":
                s.topics = [*s.topics, v]
            elif k == "deliverables":
                _plan(cur, deliverables=v)
            elif k == "milestones":
                old = s.project_plan.milestones
                _plan(cur, milestones=[_milestone(t, old[i].weeks) for i, t in enumerate(v)])
            elif k.startswith("milestone_"):
                i = int(k.split("_")[1]) - 1
                ms = list(s.project_plan.milestones)
                ms[i] = _milestone(v, ms[i].weeks)
                _plan(cur, milestones=ms)
            elif k.startswith("rubric_"):
                _rubric(cur, int(k.split("_")[1]) - 1, v)
            else:
                raise KeyError(f"{sid}.{k}")
    return cur


def _cond(brief: str | None) -> dict:
    if not brief:
        return dict(BASE_COND)
    ratio = int(re.search(r"비전공 (\d+)%", brief).group(1))
    sel = re.search(r"선발: (.+)$", brief)
    c = {**BASE_COND, **NO_ENTRY, "target": brief, "non_major_ratio": ratio}
    if sel:
        c["selection"] = sel.group(1)
        if "코딩 테스트" in brief:
            c["entry_knowledge"] = ["Python", "머신러닝 학습·검증 분리", "평가지표"]
    return c


def build_hard_cases() -> list[dict]:
    d = json.loads(INPUTS.read_text(encoding="utf-8"))
    out = []
    for c in d["cases"]:
        cur = apply(n1(), c["changes"])
        out.append({"id": c["id"], "domain": "AI 엔지니어", "kind": "블라인드", "criterion": None, "expected": None,
                    "cur": refresh_targets(cur), "cond": _cond(c.get("brief"))})
    return out


def merge_labels(result_path: str, out_path: str) -> None:
    d = json.loads(Path(result_path).read_text(encoding="utf-8"))
    labels = {x["id"]: x for x in json.loads(LABELS.read_text(encoding="utf-8"))["labels"]}
    groups = {c["id"]: c["group"] for c in json.loads(INPUTS.read_text(encoding="utf-8"))["cases"]}
    for c in d["cases"]:
        lab = labels[c["id"]]
        c.update(kind="필수 위반" if lab["expected_reject"] else "정상", criterion=lab["criterion"],
                 expected=lab["expected_reject"], group=groups[c["id"]])
    Path(out_path).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
