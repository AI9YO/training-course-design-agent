"""출처 추적: 편성표의 문장이 어느 입력 자료에서 왔는지 단어 겹침으로 대략 센다 (LLM 호출 없음).

AI 내부에서 자료를 얼마나 참고했는지는 볼 수 없다. 대신 결과에 남은 흔적을 센다:
교과 이름·학습 목표·핵심 내용·팀 프로젝트 문장마다, 각 자료에만 있는 단어가 얼마나 들어 있는지 보고
가장 많이 겹치는 자료를 '주 출처'로 센다. 어느 자료와도 충분히 겹치지 않으면 '출처 없음'(모델이 원래 아는 것).

자료 (생성 에이전트가 실제로 받은 것):
- trend: 채용 시장 항목 중 반영·일부 반영으로 정한 것 (항목 이름 + 교과에 쓴 말)
- ncs: get_ncs_unit으로 본 능력단위의 이름·능력단위요소·수행준거
- intent: 사용자가 쓴 설계 의도
대략적인 값이다: 같은 뜻을 다른 말로 쓰면 못 잡고, 흔한 말은 일부러 뺀다.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

SOURCES = ("trend", "ncs", "intent")
# API 응답 맨 위에 같이 보내는 읽는 법 — 결과 JSON만 보고도 해석할 수 있게
GUIDE = {
    "한 줄 요약": "편성표 문장마다 어느 자료의 단어가 들어 있는지 세서, 문장이 어디서 왔는지 대략 나눈다 (AI 내부를 본 것이 아니라 결과에 남은 흔적)",
    "자료": {"trend": "채용 시장 항목 중 반영·일부 반영으로 정한 것",
             "ncs": "그 버전이 get_ncs_unit으로 본 NCS 능력단위 (공통어 20개 제외)",
             "intent": "사용자가 쓴 설계 의도",
             "none": "어느 자료와도 충분히 안 겹침 = 모델이 원래 아는 것으로 채운 부분"},
    "부분 (by_part)": {"subject_names": "교과 이름", "objectives": "학습 목표", "topics": "핵심 내용",
                      "project": "팀 프로젝트 (마일스톤 목표·산출물, 공통 산출물)"},
    "n": "그 부분의 문장 수",
    "primary": "주 출처 비율. 문장마다 가장 많이 겹친 자료 하나만 센다. trend+ncs+intent+none = 1",
    "touched": "겹침 비율. 문장이 자료와 threshold 이상 겹치면 그 자료에 센다. 한 문장을 여러 자료에 셀 수 있어 합이 1을 넘을 수 있다",
    "threshold": "문장 내용어 중 이 비율 이상이 한 자료의 단어면 그 자료에서 왔다고 본다",
    "ncs_codes": "이 버전이 실제로 본 NCS 능력단위. 비어 있으면 NCS 없이 만든 버전",
    "vocab_size": "자료마다 그 자료에만 있는 단어 수. NCS가 훨씬 커서 primary의 ncs는 부풀려지기 쉽다",
    "ncs_control": "같은 NCS 잣대(요청한 버전들이 본 능력단위를 모두 합친 것)로 잰 겹침 비율. NCS를 안 본 버전도 잰다. "
                   "NCS 켬과 끔의 차이는 primary가 아니라 이 값끼리 비교한다",
    "all": "네 부분을 합친 전체",
}
NONE = "none"
THRESHOLD = 0.25            # 문장의 내용어 중 이 비율 이상이 한 자료의 고유 단어면 그 자료에서 온 것으로 본다
# NCS 능력단위 41개 중 이 비율 이상에 나오는 말(모델·데이터·분석·계획·성능 …)은 NCS 공통어라 출처를 가리지 못해 뺀다.
# 2027-01-02 시험: 빼기 전에는 NCS를 안 본 편성표도 학습 목표의 62%가 NCS와 겹쳤다 → 빼니 34% (본 편성표는 59%)
NCS_COMMON_SHARE = 0.3
NCS_DIR = Path(__file__).resolve().parents[2] / "data" / "ncs"

# 채용 시장 항목은 영어, 편성표는 한국어로 쓰는 경우가 많아 흔한 것만 맞춰 준다
ALIASES = {
    "machine learning": ["머신러닝", "기계학습"], "deep learning": ["딥러닝", "신경망"],
    "computer vision": ["컴퓨터", "비전", "이미지"], "agent system": ["에이전트"], "agentic ai": ["에이전트"],
    "model serving": ["서빙"], "distributed training": ["분산"], "inference optimization": ["추론", "최적화"],
    "reinforcement learning": ["강화학습"], "nlp": ["자연어"], "prompt engineering": ["프롬프트"],
    "supervised fine-tuning": ["파인튜닝", "미세조정"], "autonomous driving": ["자율주행"],
}
# 어느 문장에나 나오는 말: 출처를 가리는 데 도움이 안 된다
STOP = {"수", "있다", "한다", "하고", "하여", "해", "및", "등", "통해", "위한", "위해", "기반", "활용", "이해", "기초", "실습", "구현", "개발", "작성",
        "수행", "적용", "사용", "과정", "교과", "교과목", "학습", "익힌다", "다룬다", "만든다", "기른다", "직접", "기본", "핵심", "실무", "결과", "방법",
        "내용", "전체", "각", "그", "이", "새", "개념", "원리", "심화", "응용", "입문", "소개", "ai", "인공지능", "the", "and", "of", "to",
        "for", "with"}
_ENDING = re.compile(r"(할|한|된|하는|되는|하며|해|함|적인|적으로|적|하게|되어|시킨|시킬|됨|했)$")   # 작성할·분석된 → 작성·분석
_PARTICLE = re.compile(r"(으로|에서|에게|까지|부터|하고|이며|이고|하여|하는|했다|한다|하기|으로써|을|를|이|가|은|는|의|에|와|과|로|도|만|및)$")


def tokens(text: str) -> list[str]:
    """내용어만 남긴다: 소문자, 조사 떼기, 흔한 말·한 글자 빼기."""
    out = []
    for w in re.findall(r"[0-9A-Za-z가-힣+#.]+", (text or "").lower()):
        w = w.strip(".")
        if re.search(r"[가-힣]", w):
            w = _PARTICLE.sub("", w)
            for _ in range(2):
                cut = _ENDING.sub("", w) if len(w) > 2 else w
                w = cut if len(cut) >= 2 else w
        if len(w) >= 2 and w not in STOP:
            out.append(w)
    return out


@lru_cache(maxsize=1)
def _ncs_by_code() -> dict[str, dict]:
    return {u["code"]: u for p in sorted(NCS_DIR.glob("*.json")) for u in [json.loads(p.read_text(encoding="utf-8"))]}


def _unit_texts(u: dict) -> list[str]:
    return [u["name"], u.get("goal", ""), *(e["name"] for e in u["elements"]), *(c for e in u["elements"] for c in e["criteria"])]


@lru_cache(maxsize=1)
def ncs_common_words() -> frozenset[str]:
    """NCS 능력단위 여러 곳(NCS_COMMON_SHARE 이상)에 나오는 말: 어느 능력단위에서 왔는지도, NCS에서 왔는지도 가리지 못한다."""
    units = list(_ncs_by_code().values())
    df: dict[str, int] = {}
    for u in units:
        for w in {t for x in _unit_texts(u) for t in tokens(x)}:
            df[w] = df.get(w, 0) + 1
    return frozenset(w for w, n in df.items() if n >= NCS_COMMON_SHARE * len(units))


def viewed_ncs_codes(trace: list[dict]) -> list[str]:
    """생성 기록에서 get_ncs_unit으로 본 능력단위 code (성공한 호출만)."""
    codes: list[str] = []
    for st in trace or []:
        if st.get("tool") == "get_ncs_unit" and st.get("ok", True):
            for c in (st.get("args") or {}).get("codes") or []:
                if isinstance(c, str) and c in _ncs_by_code() and c not in codes:
                    codes.append(c)
    return codes


def source_texts(plan: dict | None, ncs_codes: list[str], intent: str) -> dict[str, list[str]]:
    """자료별 원문 조각."""
    trend: list[str] = []
    for d in (plan or {}).get("trend_decisions") or []:
        if d.get("decision") == "반영 안 함":
            continue
        item = str(d.get("item") or "")
        trend += [item, str(d.get("written_as") or ""), *ALIASES.get(item.lower(), [])]
    ncs: list[str] = []
    for c in ncs_codes:
        ncs += _unit_texts(_ncs_by_code()[c])
    return {"trend": trend, "ncs": ncs, "intent": [intent or ""]}


def vocab(texts: dict[str, list[str]]) -> dict[str, set[str]]:
    """자료마다 그 자료에만 있는 단어. 두 자료 이상에 나오는 단어는 어디서 왔는지 가릴 수 없어 뺀다."""
    raw = {s: {t for x in xs for t in tokens(x)} for s, xs in texts.items()}
    out = {s: {t for t in ws if sum(t in raw[o] for o in raw) == 1} for s, ws in raw.items()}
    if "ncs" in out:
        out["ncs"] -= ncs_common_words()       # 고유성은 빼기 전 기준으로 본다 (트렌드의 '데이터'가 NCS에도 있으면 둘 다 못 씀)
    return out


def _hit(tok: str, words: set[str]) -> bool:
    """같은 말이거나 한쪽이 다른 쪽의 앞부분(2글자 이상)이면 겹친 것으로 본다. 예: 정제 ↔ 정제하고, 서빙 ↔ 서빙과."""
    return tok in words or any(len(w) >= 2 and (tok.startswith(w) or w.startswith(tok)) for w in words)


def attribute(text: str, voc: dict[str, set[str]]) -> dict:
    """문장 하나 → 자료별 겹침 비율과 주 출처."""
    toks = tokens(text)
    if not toks:
        return {"text": text, "primary": NONE, "scores": {s: 0.0 for s in voc}}
    scores = {s: round(sum(_hit(t, ws) for t in toks) / len(toks), 3) for s, ws in voc.items()}
    best = max(scores, key=lambda s: scores[s])
    return {"text": text, "primary": best if scores[best] >= THRESHOLD else NONE, "scores": scores}


def units(cur: dict) -> dict[str, list[str]]:
    """편성표를 부분별 문장으로 나눈다."""
    out: dict[str, list[str]] = {"subject_names": [], "objectives": [], "topics": [], "project": []}
    for c in cur.get("courses") or []:
        for s in c.get("subjects") or []:
            out["subject_names"].append(s.get("name", ""))
            out["objectives"] += s.get("objectives") or []
            out["topics"] += s.get("topics") or []
            pp = s.get("project_plan") or {}
            for m in pp.get("milestones") or []:
                out["project"] += [m.get("goal", ""), m.get("output", "")]
            out["project"] += pp.get("deliverables") or []
    return {k: [x for x in v if str(x).strip()] for k, v in out.items()}


def _share(rows: list[dict]) -> dict:
    n = len(rows)
    keys = [*SOURCES, NONE]
    primary = {k: round(sum(r["primary"] == k for r in rows) / n, 3) if n else 0.0 for k in keys}
    touched = {s: round(sum(r["scores"].get(s, 0) >= THRESHOLD for r in rows) / n, 3) if n else 0.0 for s in SOURCES}
    return {"n": n, "primary": primary, "touched": touched}


def version_attribution(cur: dict, trace: list[dict], intent: str, control_codes: list[str] = ()) -> dict:
    """버전 하나 → 부분별 출처 비율.
    primary: 문장마다 가장 많이 겹친 자료 하나를 센 비율 (합계 1). touched: 그 자료와 충분히 겹친 문장 비율 (여러 자료에 동시에 셀 수 있음).
    ncs_control: 같은 능력단위 묶음(control_codes)에 대해 NCS와 겹친 문장 비율 — NCS를 안 본 버전에도 계산한다.
    NCS 어휘가 크면 흔한 말도 우연히 겹치므로, NCS 켬과 끔의 차이는 이 값끼리 비교한다."""
    codes = viewed_ncs_codes(trace)
    voc = vocab(source_texts(cur.get("plan"), codes, intent))
    unit_texts = units(cur)
    parts = {k: [attribute(x, voc) for x in xs] for k, xs in unit_texts.items()}
    out = {"ncs_codes": codes, "vocab_size": {s: len(w) for s, w in voc.items()},
           "by_part": {k: _share(rows) for k, rows in parts.items()},
           "all": _share([r for rows in parts.values() for r in rows]),
           "rows": parts}
    if control_codes:
        cv = vocab(source_texts(cur.get("plan"), list(control_codes), intent))
        ctrl = {k: [attribute(x, cv) for x in xs] for k, xs in unit_texts.items()}
        out["ncs_control"] = {"codes": list(control_codes),
                              "by_part": {k: _share(rows)["touched"]["ncs"] for k, rows in ctrl.items()},
                              "all": _share([r for rows in ctrl.values() for r in rows])["touched"]["ncs"]}
    return out
