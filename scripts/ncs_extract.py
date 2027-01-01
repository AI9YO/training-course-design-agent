"""NCS 학습모듈 PDF → 능력단위 레퍼런스 JSON (생성 에이전트가 계획 전에 읽는 최소 기준).

뽑는 것: 분류·코드(표지), 목표·요소·핵심 용어(학습모듈의 개요), 수행준거(학습마다 '평가 준거' 표).
선수학습은 뽑지 않는다: IoT 비즈니스 모델 개발처럼 AI 엔지니어 과정과 상관없는 능력단위가 섞여 있어 생성 에이전트를 헷갈리게 한다.
원문 글자는 고치지 않는다. 줄바꿈만 정리하고, 오타로 보이는 곳은 MANUAL_NOTES에 사람이 적는다.

    .venv/bin/python scripts/ncs_extract.py "LM2001070204_인공지능 서비스 모델 설계.pdf" [--out data/ncs]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import fitz  # PyMuPDF — pypdf는 일부 학습모듈에서 '가 중치'처럼 단어 중간에 띄어쓰기를 넣는다

# 사람이 원문을 보고 적는 메모 (코드로 못 잡는 오타 등). 원문 글자는 그대로 둔다.
MANUAL_NOTES: dict[str, list[str]] = {
    "2001070102_18v1": [
        "원문 PDF에 고치기 전·후 글자가 함께 인쇄되어 있음 (예: '국내·외국내외', '유사사례유사 사례', '상충관계상충 를관계를') — 화면에도 그대로 보임 (원문 그대로 둠)",
    ],
    "2001070109_18v1": [
        "요소 .1 수행준거 일부가 원문 평가 준거 표에서 '~한다.' 또는 '~있다,'로 끝남 (다른 수행준거는 '~할 수 있다') (원문 그대로 둠)",
    ],
    "2001070101_18v1": [
        "요소 .1 첫 수행준거가 원문 평가 준거 표에서 '비스 기획의'로 시작함 — '서비스 기획의'에서 '서'가 빠진 것으로 보임 (원문 그대로 둠)",
        "요소 .3 첫 수행준거가 원문 평가 준거 표에서 '식별한다.'로 끝남 (다른 수행준거는 '~할 수 있다') (원문 그대로 둠)",
    ],
}

PRINTED_PAGE = re.compile(r"^\s*(\d{1,3})\s*$")


# 지금 읽는 문서의 줄들 (줄바꿈 자리의 띄어쓰기를 판단할 때 참고) 과 그 판단 기록
_REF_LINES: list[str] = []
_SPACE_GUESSES: list[str] = []


def join_lines(lines: list[str]) -> str:
    """PDF가 칸 폭에 맞춰 자른 줄을 다시 잇는다.
    PyMuPDF는 보통 줄 끝 띄어쓰기를 남기므로 그냥 이어 붙이면 '인공지능 ⏎서비스'는 띄어지고 '약⏎점'은 붙는다.
    단, 줄이 단어 경계에서 끊기면 띄어쓰기가 안 남는 경우가 있다('주요 특징을⏎선택할').
    그때는 같은 문서 안에서 한 줄 안에 띄어 쓴 형태('특징을 선택할')가 붙여 쓴 형태보다 많이 나오면 띄운다."""
    out = ""
    for line in lines:
        if out and line and not out[-1].isspace() and not line[0].isspace():
            tail, head = out.split()[-1], line.split()[0]
            spaced = sum(r.count(f"{tail} {head}") for r in _REF_LINES)
            glued = sum(r.count(tail + head) for r in _REF_LINES)
            if spaced > glued:
                out += " "
                _SPACE_GUESSES.append(f"{tail} {head} (띄움 {spaced} : 붙임 {glued})")
        out += line
    return re.sub(r"\s+", " ", out).strip()


def bullets(lines: list[str], mark: str) -> list[str]:
    """mark('- ' 또는 '• ')로 시작하는 문장을 '있다'로 끝날 때까지 모은다. 사이에 낀 다른 칸 글자는 버린다."""
    out: list[list[str]] = []
    for line in lines:
        # 학습 내용 칸이 짧으면 '특징 탐색 - 생성되어 …'처럼 문장이 줄 가운데서 시작한다
        parts = re.split(r"(?:^|\s)" + re.escape(mark), line)
        head, starts = parts[0], parts[1:]
        if out and head.strip() and not done(out[-1]):
            out[-1].append(head)
        for st in starts:
            out.append([st])
    return [join_lines(b) for b in out]


def goal_box(lines: list[str]) -> list[str]:
    """본문 '학습 목표' 상자: 이어지는 '• ' 문장만. 문장이 끝난 뒤 다른 줄이 나오면 상자가 끝난 것
    ('필요 지식' 제목이 없는 학습도 있어서 그 단어로 끝을 찾지 않는다)."""
    out: list[list[str]] = []
    for line in lines:
        s = line.strip()
        if s.startswith("•"):  # '•인터페이스'처럼 붙여 쓴 학습모듈도 있다
            out.append([s[1:].lstrip()])
        elif out and not done(out[-1]):
            out[-1].append(line)
        elif out or s:
            break
    return [join_lines(b) for b in out]


def done(chunk: list[str]) -> bool:
    """문장이 끝났는가. 마침표 없이 '…할 수 있다'로 끝나는 학습모듈도 있다."""
    # 마침표 없이 '…할 수 있다'로, 쉼표로 '…있다,'로, '…작성한다.'로 끝나는 학습모듈도 있다
    return bool(re.search(r"(있다|다\.)[.,]*$", join_lines(chunk)))


def between(text: str, start: str, end: str) -> str:
    i = text.index(start) + len(start)
    return text[i:text.index(end, i)]


def extract(pdf: Path) -> tuple[dict, list[str]]:
    # '학습 모듈의 개요'처럼 띄어 쓴 학습모듈도 있어서 위치를 찾는 표시 단어만 맞춰 둔다
    pages = [re.sub(r"학습 모듈", "학습모듈", re.sub(r"내용 체계", "내용체계", p.get_text())) for p in fitz.open(pdf)]
    if not any(t.strip() for t in pages):
        sys.exit(f"{pdf.name}: 글자가 없는 PDF(스캔본) — 이 스크립트로는 못 읽음")
    full = "\n".join(pages)
    _REF_LINES[:] = full.splitlines()
    _SPACE_GUESSES.clear()

    # 표지: 분류와 코드
    cover = pages[0]
    m = re.search(r"대분류/(\d+)\s*(\S+)\s*중분류/(\d+)\s*(\S+)\s*소분류/(\d+)\s*(\S+)\s*세분류/(\d+)\s*(\S+)\s*능력단위/(\d+)", cover)
    code = re.search(r"LM(\d{10}_\d{2}v\d+)", cover).group(1)
    classification = {"대분류": m[2], "중분류": m[4], "소분류": m[6], "세분류": m[8]}
    printed = {}  # PDF 쪽(0부터) → 인쇄된 쪽 번호 (사람이 원문을 찾을 때 쓰는 번호)
    for i, t in enumerate(pages):
        first = t.split("\n", 1)[0]
        if PRINTED_PAGE.match(first):
            printed[i] = int(first)

    # 학습모듈의 개요
    # 22v1 학습모듈은 앞쪽 '활용 안내'에 다른 직무(촬영 제작)의 개요·평가 준거 예시가 있다 → 이 능력단위 코드가 있는 쪽만
    ov_i = next(i for i, t in enumerate(pages) if "학습모듈의 개요" in t and "학습모듈의 목표" in t and code in t)
    ov = pages[ov_i]
    if "핵심 용어" not in ov:  # 개요가 다음 쪽까지 넘어가는 학습모듈도 있다
        ov += "\n" + pages[ov_i + 1]
    name = re.search(r"^\s*\d+\s*\n(.+?)\s*학습모듈의 개요", ov, re.MULTILINE).group(1).strip()
    goal = join_lines(between(ov, "학습모듈의 목표", "선수학습").splitlines())
    key_terms = [k.strip() for k in join_lines(ov.split("핵심 용어", 1)[1].splitlines()).split(",") if k.strip()]

    # 요소: 개요 표의 코드 뒤 글자를 다음 학습 번호(예: '1-2.') 앞에서 자른다
    table = join_lines(between(ov, "학습모듈의 내용체계", "핵심 용어").splitlines())
    el_iter = list(re.finditer(re.escape(code) + r"(?:\.(\d+))?", table))
    elements, auto_notes = [], []
    for j, em in enumerate(el_iter):
        rest = table[em.end(): el_iter[j + 1].start() if j + 1 < len(el_iter) else len(table)]
        # 다음 학습 내용(1-2.) 또는 다음 학습 제목(4. ) 앞에서 자른다
        el_name = re.split(r"\d+-\d+\.|\d+\.\s", rest, maxsplit=1)[0].strip()
        elements.append({"code": f"{code}.{em[1] or j + 1}", "name": el_name, "criteria": []})
    if any(em[1] is None for em in el_iter):
        auto_notes.append("원문 개요 표의 요소 코드에 끝 번호(.1, .2 …)가 빠져 있어 순서대로 붙임")

    # 수행준거: 평가 준거 표 ('평가자는 다음 사항을 평가해야 한다' ~ '평가 방법')의 '- ' 문장
    # 표 제목이 '평가 준거'가 아니라 '평가'로만 된 학습도 있어서 표 안내 문장으로 찾는다
    # 끝은 '평가 방법'만 있는 줄 — 수행준거 문장 안에 '성과 평가 방법을 이해하고'처럼 같은 말이 나오기도 한다
    TABLE = re.compile(r"평가자는 다음 사항을 평가(?:해|하여)야\s*한다\.*(.*?)^평가 방법\s*$", re.DOTALL | re.MULTILINE)
    crit_pages = []
    tables = []
    for i, t in enumerate(pages):
        tm = TABLE.search(t) if i > ov_i else None
        if not tm and i > ov_i and i + 1 < len(pages) and re.search(r"평가자는 다음 사항", t):
            tm = TABLE.search(t + "\n" + pages[i + 1])  # 표가 다음 쪽까지 이어지는 학습모듈도 있다
        if tm:
            tables.append(bullets(tm[1].splitlines(), "- "))
            crit_pages.append(printed.get(i, i + 1))

    # 대조용: 학습 본문 첫머리의 '학습 목표' 상자 (같은 문장이 두 번 나온다)
    body = []
    after = "\n".join(pages[ov_i + 1:])  # 앞쪽 활용 안내의 예시 상자는 뺀다
    for mm in re.finditer(r"^학습 목표\s*(?=•)|^학습 목표\s*\n(?=•)", after, re.MULTILINE):
        body += goal_box(after[mm.end():].splitlines())

    # ── 자동 검사 ──
    problems, diffs = [], []
    if len(tables) != len(elements):
        problems.append(f"요소 {len(elements)}개인데 평가 준거 표는 {len(tables)}개")
    for el, crit in zip(elements, tables):
        el["criteria"] = crit
        if not crit:
            problems.append(f"{el['code']}: 수행준거 0개")
    all_crit = [c for t in tables for c in t]
    for c in all_crit:
        if not c.rstrip(".").endswith("수 있다"):  # 마침표 없는 학습모듈도 있다 (원문 그대로 둠)
            problems.append(f"'수 있다'로 안 끝남: {c}")
    for el in elements:
        if not el["code"].startswith(code + "."):
            problems.append(f"요소 코드 앞부분이 능력단위 코드와 다름: {el['code']}")
    if len(body) != len(all_crit):
        problems.append(f"본문 학습 목표 {len(body)}개 ≠ 평가 준거 {len(all_crit)}개 (짝지어 비교 못 함)")
    else:
        for b, c in zip(body, all_crit):
            if b.rstrip(".") != c.rstrip("."):  # 끝 마침표 유무는 차이로 안 본다
                diffs.append((b, c))

    unit = {
        "code": code,
        "name": name,
        "classification": classification,
        "goal": goal,
        "key_terms": key_terms,
        "elements": elements,
        "notes": MANUAL_NOTES.get(code, []) + auto_notes + (
            [f"본문 '학습 목표'와 평가 준거 표의 문장이 {len(diffs)}곳 다름 → 평가 준거 표를 따름"] if diffs else []),
        "source": {"file": pdf.name,
                   "pages": {"분류·코드": "표지", "개요": printed.get(ov_i, ov_i + 1), "수행준거": crit_pages}},
    }

    report = [f"[{code}] {name}",
              f"  요소 {len(elements)}개 / 평가 준거 표 {len(tables)}개 / 수행준거 {len(all_crit)}개 / 본문 학습 목표 {len(body)}개"]
    report += [f"  ✗ {p}" for p in problems] or ["  ✓ 구조 검사 통과"]
    guesses = sorted(set(_SPACE_GUESSES))
    if guesses:
        report.append(f"  줄바꿈 자리에 띄어쓰기를 넣은 곳 {len(guesses)}곳: " + ", ".join(guesses))
    if diffs:
        report.append(f"  본문 ≠ 평가 준거 표: {len(diffs)}곳")
        for b, c in diffs:
            report += [f"    본문: {b}", f"    표  : {c}"]
    return unit, report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdfs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/ncs"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    failed = []
    for pdf in args.pdfs:
        try:
            unit, report = extract(pdf)
        except Exception as e:  # noqa: BLE001 — 한 파일이 실패해도 나머지는 계속 — 실패 이유는 끝에 모아서 보여 준다
            failed.append(f"{pdf.name}: {type(e).__name__} {e}")
            continue
        path = args.out / f"{unit['code']}.json"
        path.write_text(json.dumps(unit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("\n".join(report))
        print(f"  → {path}")
    if failed:
        print(f"\n실패 {len(failed)}개:\n  " + "\n  ".join(failed))


if __name__ == "__main__":
    main()
