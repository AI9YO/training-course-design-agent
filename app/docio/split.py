"""c2b 합본 공고를 서류별로 나눈다(코드만, AI 호출 없음).

이식: 팀원 C `app/documents.py` heuristic_parts·split. 운영기관 공모 파일은 공고문 + 별첨(심사기준) +
서식(신청서·사업계획서)이 한 파일로 합쳐져 나온다. '[서식 1]', '<붙임 2>', '【별첨】' 같은 구분 표시 줄에서
새 서류가 시작된다고 보고 자른다. 나눌 위치와 분류는 운영자가 화면에서 확인·수정한다(p4).
"""

from __future__ import annotations

import re

HEADING_MAX_CHARS = 60
# [서식 1], [ 첨부 1-1], [별지 제2호서식], <붙임 3>, 【별첨】 같은 문서 구분 표시
MARK_RE = re.compile(r"^[\[<【〔(]\s*(별지|별첨|별표|서식|양식|첨부|붙임)\s*[^\]>】〕)]{0,15}[\]>】〕)]")
# 괄호 없이 제목 줄로 쓴 표시: '## 붙임① 심사채점표', '붙임 2. 운영 지침', '별지 제1호서식' (짧은 줄만)
PLAIN_MARK_RE = re.compile(r"^(?:#{1,6}\s*)?(별지|별첨|별표|서식|양식|첨부|붙임)\s*(?:제?\s*\d+(?:-\d+)?\s*(?:호)?(?:서식)?[.)]?|[①-⑳])")
KIND_WORDS = [  # 위에서부터 우선(띄어쓰기를 지운 이름으로 비교)
    ("criteria", ["심사기준", "평가기준", "배점", "평가표", "심사항목", "채점표"]),
    ("form", ["신청서", "계획서", "동의서", "확약서", "서약서", "명세서", "확인서", "현황", "요약서", "이력서", "양식", "일람표"]),
    ("regulation", ["운영규정", "규정", "지침", "요령", "고시"]),
    ("announcement", ["공고", "공모", "선정", "모집", "안내"]),
]
FORM_MARKS = {"서식", "양식", "별지", "첨부"}
# 별첨·붙임처럼 참고 자료일 수도 있는 표시에서는 이 단어가 있어야 작성할 서류로 본다
STRONG_FORM_WORDS = ["신청서", "계획서", "동의서", "확약서", "서약서", "양식", "일람표"]


def tidy(line: str) -> str:
    """PDF 균등 배분으로 '사 업 계 획 서'처럼 벌어진 글자를 붙인다."""
    s = " ".join(line.split())
    tokens = s.split(" ")
    if len(tokens) >= 3 and sum(len(t) for t in tokens) / len(tokens) <= 1.5:
        s = s.replace(" ", "")
    return s


def classify(name: str, default: str = "other") -> str:
    flat = name.replace(" ", "")
    for kind, words in KIND_WORDS:
        if any(w in flat for w in words):
            return kind
    return default


def _following(lines: list[str], i: int, n: int = 3) -> list[str]:
    return [tidy(x) for x in lines[i + 1:i + 8] if x.strip()][:n]


def find_parts(text: str) -> list[dict]:
    """나눌 위치 후보. 첫 서류는 0번 줄에서 시작한다. 구분 표시가 없으면 1개만 돌려준다."""
    lines = text.splitlines()
    head = _following(lines, -1)
    first = head[0].strip("#> *").strip() if head else ""
    # 첫 조각은 본 공고문으로 본다(심사기준만 따로 올린 파일이면 심사기준)
    parts = [{"name": first[:60] or "공고문", "kind": "criteria" if classify(first) == "criteria" else "announcement",
              "start_line": 0, "mark": ""}]
    for i, ln in enumerate(lines):
        s = tidy(ln)
        if not s or len(s) > HEADING_MAX_CHARS * 2:
            continue
        m = MARK_RE.match(s) or (PLAIN_MARK_RE.match(s) if len(s) <= 40 else None)
        if not m or i == 0:
            continue
        following = _following(lines, i)
        rest = s[m.end():].strip().strip("#").strip()
        name = rest if len(rest) >= 4 else next((f for f in following if classify(f) != "other"),
                                                following[0] if following else s)
        default = "form" if m.group(1) in FORM_MARKS else "other"
        kind = classify(name, default)
        if default == "form" and kind in ("announcement", "regulation"):
            kind = "form"
        if default == "other" and kind == "form" and not any(w in name.replace(" ", "") for w in STRONG_FORM_WORDS):
            kind = "other"
        parts.append({"name": name[:60], "kind": kind, "start_line": i, "mark": s[:60]})
    return parts


def split(text: str, parts: list[dict]) -> list[dict]:
    """start_line 기준으로 원문을 잘라 {name, kind, text} 목록을 만든다. 첫 조각은 항상 0번 줄부터."""
    lines = text.splitlines()
    clean: list[dict] = []
    for p in parts:
        try:
            start = int(p.get("start_line", -1))
        except (TypeError, ValueError):
            continue
        if 0 <= start < len(lines) and all(start != c["start_line"] for c in clean):
            clean.append({**p, "start_line": start})
    clean.sort(key=lambda p: p["start_line"])
    if not clean:
        return []
    clean[0]["start_line"] = 0
    out = []
    for idx, p in enumerate(clean):
        end = clean[idx + 1]["start_line"] if idx + 1 < len(clean) else len(lines)
        body = "\n".join(lines[p["start_line"]:end]).strip()
        if body:
            out.append({"name": tidy(str(p.get("name") or f"서류 {idx + 1}"))[:60], "kind": p.get("kind") or "other",
                        "start_line": p["start_line"], "text": body})
    return out
