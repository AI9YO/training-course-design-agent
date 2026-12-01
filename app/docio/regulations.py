"""c4b 운영 규정 조문 검색 — 생성 전에 관련 조문을 찾아 생성기 근거로 넘긴다(코드만, AI 호출 없음).

이식: 팀원 C `app/regulations.py` RegulationStore. 조문(제N조) 단위로 나누고 과정 조건에서 뽑은 키워드로
점수를 매긴다. 출처는 두 곳: 기본 규정집(`data/regulations/*.pdf`, 공개 고용노동부 고시)과 과정에 '규정·지침'으로
올린 서류. 생성기는 인용한 조문을 compliance_notes.article에 남기고, [B] 교차 검사가 검색 결과와 대조한다.
나중에 벡터 검색으로 바꿀 때는 search()의 입출력만 유지하면 된다.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from app.core.models import Conditions
from app.docio.extract import ExtractError, extract

BUILTIN_DIR = Path(__file__).resolve().parents[2] / "data" / "regulations"
MAX_ARTICLE_CHARS = 1800
SEARCH_CHAR_BUDGET = 8000          # 생성기 입력에 넣을 발췌 분량 상한(글자)
MIN_RELATIVE_SCORE = 0.2           # 최고 점수 대비 이 비율 미만인 조문은 뺀다
UPLOADED_FIRST = 3
ARTICLE_RE = re.compile(r"(?m)^\s*(제\d+조(?:의\d+)?)\s*\(([^()\n]{1,40})\)")
ARTICLE_NO = re.compile(r"제\d+조(?:의\d+)?")

# 사업 프리셋별로 우선할 고시(파일명 일부)와 조문 키워드
FUNDING_RULES = {
    "kdt": {"docs": ["현장 실무인재"], "terms": ["첨단산업 디지털 핵심 실무인재", "디지털", "K-디지털", "KDT", "준용"],
            "other_programs": ["기업 맞춤형"]},
    "card": {"docs": ["국민내일배움카드"], "terms": ["내일배움카드 훈련과정", "내일배움카드", "계좌제훈련"],
             "other_programs": ["외국어훈련", "기업 맞춤형", "첨단산업"]},
}
CURRICULUM_TERMS = ["요건", "실시", "훈련시간", "편성", "출결", "출석", "수료", "평가", "프로젝트",
                    "훈련생 관리", "인정", "심사", "정의", "훈련내용", "훈련 내용", "교과", "준용"]
ADMIN_TITLE_TERMS = ["계좌", "훈련비", "장려금", "수당", "급식", "기숙사", "회계", "재검토", "시행일",
                     "위탁계약", "이의신청", "지원단가", "끝수", "심의회", "협의회", "자료의 보관",
                     "지출내역", "운영기관에 대한 지원", "환급", "유효기간"]

_cache: dict[tuple, list[dict]] = {}


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _clean(text: str) -> str:
    lines = [ln.strip() for ln in _nfc(text).splitlines()]
    title = next((ln for ln in lines if ln and "법제처" not in ln and "국가법령정보센터" not in ln), "")
    keep, seen_title = [], False
    for ln in lines:
        if not ln or "국가법령정보센터" in ln or ln.startswith(("법제처", "[시행")):
            continue
        if ln == title:
            if seen_title:
                continue          # 쪽마다 반복되는 문서 제목
            seen_title = True
        keep.append(ln)
    return "\n".join(keep)


def split_articles(text: str, source: str) -> list[dict]:
    """조문 단위로 자른다. 조문 표시가 없는 서류는 글자 수로 나눈 발췌로 둔다."""
    full = _clean(text)
    matches = [m for m in ARTICLE_RE.finditer(full) if "다만" not in m.group(2) and "," not in m.group(2)]
    out: list[dict] = []
    if not matches:
        body = " ".join(full.split())
        for i in range(0, len(body), MAX_ARTICLE_CHARS):
            out.append({"source": source, "article": f"발췌 {i // MAX_ARTICLE_CHARS + 1}", "title": "",
                        "text": body[i:i + MAX_ARTICLE_CHARS]})
        return out
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(full)
        body = " ".join(full[m.start():end].split())
        head = f"{m.group(1)}({m.group(2)})"
        for j in range(0, len(body), MAX_ARTICLE_CHARS):
            piece = body[j:j + MAX_ARTICLE_CHARS]
            out.append({"source": source, "article": head, "title": m.group(2),
                        "text": piece if j == 0 else f"{head} (계속) {piece}"})
    return out


def builtin_articles(directory: Path = BUILTIN_DIR) -> list[dict]:
    paths = sorted(p for p in directory.glob("*.pdf") if not p.name.startswith("."))
    key = tuple((p.name, p.stat().st_mtime) for p in paths)
    if key not in _cache:
        arts: list[dict] = []
        for p in paths:
            try:
                arts += split_articles(extract(p.name, p.read_bytes()).text, _nfc(p.name))
            except ExtractError:
                continue
        _cache.clear()
        _cache[key] = arts
    return _cache[key]


def _funding(preset_id: str | None) -> dict:
    pid = (preset_id or "").lower()
    if pid.startswith("kdt") or pid == "ai_campus":
        return FUNDING_RULES["kdt"]
    if pid.startswith("card"):
        return FUNDING_RULES["card"]
    return {"docs": [], "terms": [], "other_programs": []}


def _score(a: dict, c: Conditions, rule: dict, uploaded: bool) -> float:
    title, body = a["title"], a["text"]
    score = 0.0
    for t in CURRICULUM_TERMS:
        score += 4.0 * (t in title) + min(body.count(t), 3) * 0.5
    for t in rule["terms"]:
        score += 2.0 * (t in title) + min(body.count(t), 3) * 1.0
    if "비전공" in (c.target or "") or c.non_major_ratio >= 50:
        score += min(body.count("비전공"), 3) * 1.5
    words = f"{c.course_name or ''} {c.target_job or ''} {c.track or ''}".replace("/", " ").split()
    for w in words:
        if len(w) >= 2:
            score += min(body.count(w), 3) * 1.0
    if any(d in a["source"] for d in rule["docs"]):
        score *= 1.6
    if uploaded:
        score *= 1.5              # 운영자가 이 과정에 직접 올린 규정을 우선
    if any(t in title for t in ADMIN_TITLE_TERMS):
        score *= 0.2
    if any(t in title for t in rule["other_programs"]):
        score *= 0.3
    return score


def search(c: Conditions, preset_id: str | None, uploaded: list[dict], budget: int = SEARCH_CHAR_BUDGET,
           builtin: list[dict] | None = None) -> list[dict]:
    """uploaded: [{filename, text}] — 과정에 '규정·지침'으로 올린 서류."""
    rule = _funding(preset_id)
    pool = [(a, False) for a in (builtin_articles() if builtin is None else builtin)]
    for d in uploaded:
        pool += [(a, True) for a in split_articles(d["text"], d["filename"])]
    scored = sorted(((s, a, up) for a, up in pool if (s := _score(a, c, rule, up)) > 0), key=lambda x: x[0], reverse=True)
    picked, used = [], 0
    # 운영자가 이 과정에 올린 규정은 점수가 낮아도 상위 UPLOADED_FIRST개를 먼저 넣는다
    first = [x for x in scored if x[2]][:UPLOADED_FIRST]
    cutoff = scored[0][0] * MIN_RELATIVE_SCORE if scored else 0
    for s, a, up in first + [x for x in scored if x not in first]:
        if s < cutoff and (s, a, up) not in first:
            break
        if used + len(a["text"]) > budget:
            continue
        picked.append({**a, "score": round(s, 1)})
        used += len(a["text"])
    return picked


def article_key(s: str) -> str:
    """'제14조(훈련시간)' → '제14조'. 비교용."""
    m = ARTICLE_NO.search(s or "")
    return m.group(0) if m else (s or "").strip()
