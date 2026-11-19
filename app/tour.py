"""둘러보기 안내 과정 — 실제로 돌린 과정을 그대로 떠 둔 사본을 둘러보기(demo) 모드에 심는다.

data/tour/stages.json  : 단계별 해설(무엇이 문제였고 어떻게 바꿨는지, 어느 브랜치 기능인지, 어느 화면을 볼지)
data/tour/<key>.json.gz: 과정 사본(과정·서류·버전·관문 기록·작업). scripts/tour_snapshot.py 로 만든다.

사본은 둘러보기 모드에만 들어가고, 이미 있으면 건드리지 않는다(운영자가 둘러보기에서 바꾼 것을 덮지 않음).
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from app.store.db import Store

TOUR = Path(__file__).resolve().parents[1] / "data" / "tour"
TABLES = ("source_docs", "versions", "gate_records", "jobs")


def stages() -> dict:
    p = TOUR / "stages.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"stages": [], "projects": {}}


def _snapshot(key: str) -> dict | None:
    p = TOUR / f"{key}.json.gz"
    return json.loads(gzip.decompress(p.read_bytes()).decode("utf-8")) if p.exists() else None


def seed(store: Store) -> list[str]:
    """둘러보기 과정 사본을 심는다. 새로 심은 과정 id를 돌려준다."""
    added = []
    for key in stages().get("projects", {}):
        snap = _snapshot(key)
        if snap is None or store.project(snap["project"]["id"]) is not None:
            continue
        with store.tx() as c:
            title = stages()["projects"][key].get("title") or snap["project"]["title"]
            row = {**snap["project"], "mode": "demo", "title": title}
            c.execute(f"INSERT INTO projects ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
            for t in TABLES:
                for r in snap.get(t, []):
                    r = {k: v for k, v in r.items() if not (t == "gate_records" and k == "id")}
                    c.execute(f"INSERT OR IGNORE INTO {t} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
        added.append(row["id"])
    return added


def view() -> dict:
    """화면용: 단계마다 열 주소를 완성해 준다 (과정 단계는 #/p/<사본 id>/<단계>)."""
    data = stages()
    out = []
    for i, st in enumerate(data.get("stages", []), 1):
        key = st.get("project")
        href = f"#/p/p_tour_{key}/{st['path']}" if key else st["path"]
        out.append({**st, "no": i, "href": href, "project_id": f"p_tour_{key}" if key else None})
    return {"stages": out, "projects": {f"p_tour_{k}": v for k, v in data.get("projects", {}).items()}}
