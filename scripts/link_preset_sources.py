"""기본 프리셋(presets/*.json)의 근거를 '근거 문서' 목록으로 묶는다(한 번 실행, 다시 실행해도 같음).

예전 형식은 규칙마다 evidence.quote 에 문서 이름을, evidence.url 에 링크를 적었다.
같은 (문서 이름, 링크)를 하나의 근거 문서(sources[])로 모으고 evidence.source_id 로 잇는다.
알려진 문서는 종류·등급·번호·원문 파일을 채운다. 모르는 값은 비워 둔다(지어내지 않음).

    .venv/bin/python scripts/link_preset_sources.py
"""

from __future__ import annotations

import json
from pathlib import Path

PRESETS = Path(__file__).resolve().parents[1] / "app" / "core" / "rules" / "presets"
REG_FILE = "국민내일배움카드 운영규정(고용노동부고시)(제2026-39호)(20260511).pdf"

# 문서 이름 앞부분 → 알려진 사실(저장소에 이미 적혀 있던 값만)
KNOWN = [
    ("국민내일배움카드 운영규정(고용노동부 고시 제2026-39호", {
        "id": "card_reg_2026_39", "title": "국민내일배움카드 운영규정", "kind": "고시", "grade": "1차", "issuer": "고용노동부",
        "number": "고용노동부 고시 제2026-39호", "issued": "2026-05-11", "file": REG_FILE}),
    ("국민내일배움카드 운영규정 제38", {
        "id": "card_reg_38_40_mix", "kind": "고시", "grade": "1차", "issuer": "고용노동부",
        "note": "1차(운영규정 제38·40조)와 2차(고용24 공시 산식·정책브리핑)가 섞인 근거"}),
    ("고용노동부 보도자료 2026-01-07", {"id": "moel_press_20260107", "kind": "보도", "grade": "2차", "issuer": "고용노동부",
                                      "issued": "2026-01-07"}),
    ("NCS 기반 훈련과정 편성 매뉴얼(2023)", {"id": "ncs_manual_2023", "kind": "지침", "grade": "2차",
                                         "issuer": "한국산업인력공단(NCS)"}),
    ("NCS 매뉴얼(2023, 구자료)", {"id": "ncs_manual_2023_conflict", "kind": "지침", "grade": "2차",
                                 "note": "2024 완화 보도와 상충 — 확인 필요"}),
    ("운영규정 별표 2", {"id": "card_reg_annex2_ksqa", "kind": "고시", "grade": "2차", "note": "미열람 — 확인 필요"}),
    ("구자료(2022)", {"id": "legacy_2022_unit_cost", "kind": "기타", "grade": "2차", "note": "운영사가 단가를 입력"}),
    ("고용24 KDC 제도안내", {"id": "work24_kdc_guide", "kind": "안내", "grade": "2차", "issuer": "고용노동부(고용24)",
                              "issued": "2026-05-07"}),
    ("고용24 KDT 과정 안내", {"id": "work24_kdt_course", "kind": "안내", "grade": "2차", "issuer": "고용노동부(고용24)"}),
    ("고용24 KDT 제도 안내", {"id": "work24_kdt_guide", "kind": "안내", "grade": "2차", "issuer": "고용노동부(고용24)"}),
    ("대구인자위 KDT 안내", {"id": "dghrd_kdt_2025", "kind": "안내", "grade": "2차", "issuer": "대구지역인적자원개발위원회"}),
    ("일반 KDT 2022 공모(고용부 보도 전재)", {"id": "kdt_2022_call_repost", "kind": "보도", "grade": "2차"}),
    ("운영사 제시 '가산점' 요건", {"id": "operator_bonus_req", "kind": "기타", "grade": "2차",
                                 "note": "운영사 제시 요건. 공식 근거는 디지털 선도기업 아카데미 선정 요건 — 확인 필요"}),
    ("일반 KDT 2022 공모(기관", {"id": "kdt_2022_call_agreement", "kind": "보도", "grade": "2차"}),
    ("KSQA 2026 심사평가 설명회 보도", {"id": "ksqa_2026_news", "kind": "보도", "grade": "2차"}),
    ("울산상의 2026 제3차 산대특 공고", {"id": "ulsan_sandaetuk_2026_3", "kind": "공고", "grade": "2차",
                                      "issuer": "울산상공회의소", "note": "검색 결과 스니펫만 확인 — 원문 확인 필요"}),
]


def _known(title: str) -> dict:
    for prefix, d in KNOWN:
        if title.startswith(prefix):
            return d
    return {}


def link(path: Path) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    sources: dict[str, dict] = {s["id"]: s for s in data.get("sources", [])}
    key_to_id: dict[tuple, str] = {}
    n = 0
    for r in data["rules"]:
        for e in r["evidence"]:
            if e.get("source_id"):
                continue
            key = (e.get("quote", ""), e.get("url") or "")
            if key not in key_to_id:
                k = _known(key[0])
                sid = k.get("id") or f"src{len(sources) + 1}"
                while sid in sources and (sources[sid]["title"], sources[sid].get("url", "")) != (k.get("title", key[0]), key[1]):
                    sid += "_b"
                sources.setdefault(sid, {"id": sid, "title": k.get("title", key[0]), "kind": k.get("kind", "기타"),
                                         "grade": k.get("grade", "2차"), "issuer": k.get("issuer", ""),
                                         "number": k.get("number", ""), "issued": k.get("issued", ""),
                                         "url": key[1], "file": k.get("file", ""), "checked_at": "",
                                         "note": k.get("note", "")})
                key_to_id[key] = sid
            e["source_id"] = key_to_id[key]
            n += 1
    if not n:
        return False
    data["sources"] = list(sources.values())
    # 키 순서: 기본 정보 → sources → rules
    order = ["id", "name", "as_of", "verified", "source_note", "description", "sources", "rules"]
    data = {k: data[k] for k in order if k in data} | {k: v for k, v in data.items() if k not in order}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    for p in sorted(PRESETS.glob("*.json")):
        print(p.stem, "연결함" if link(p) else "그대로")
