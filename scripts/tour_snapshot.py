"""실제로 돌린 과정을 둘러보기 사본(data/tour/<key>.json.gz)으로 뜬다.

    python scripts/tour_snapshot.py <원본 app.db> <과정 id> <key> [--versions 1,2,3]

과정·서류 id는 둘러보기 전용 id로 바꿔 원본 DB와 섞이지 않게 한다(p_tour_<key>, d_t<원래 id>).
AI 호출 원장(llm_calls)은 옮기지 않는다 — 실제 비용 집계에 섞이면 안 된다.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sqlite3
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "tour"


def rows(c: sqlite3.Connection, sql: str, *args) -> list[dict]:
    c.row_factory = sqlite3.Row
    return [dict(r) for r in c.execute(sql, args)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("pid")
    ap.add_argument("key")
    ap.add_argument("--versions", default="")
    a = ap.parse_args()
    c = sqlite3.connect(a.db)
    [project] = rows(c, "SELECT * FROM projects WHERE id = ?", a.pid)
    keep = {int(x) for x in a.versions.split(",") if x}
    snap = {
        "project": project,
        "source_docs": rows(c, "SELECT * FROM source_docs WHERE project_id = ?", a.pid),
        "versions": [v for v in rows(c, "SELECT * FROM versions WHERE project_id = ? ORDER BY no", a.pid)
                     if not keep or v["no"] in keep],
        "gate_records": rows(c, "SELECT * FROM gate_records WHERE project_id = ?", a.pid),
        "jobs": [j for j in rows(c, "SELECT * FROM jobs WHERE project_id = ?", a.pid) if j["status"] == "done"],
    }
    text = json.dumps(snap, ensure_ascii=False)
    new_pid = f"p_tour_{a.key}"
    text = text.replace(a.pid, new_pid)
    for d in snap["source_docs"]:
        text = text.replace(d["id"], "d_t" + d["id"][2:])
    for j in snap["jobs"]:
        text = text.replace(j["id"], "j_t" + j["id"][2:])
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{a.key}.json.gz"
    out.write_bytes(gzip.compress(text.encode("utf-8"), 9))
    print(f"{out} · 버전 {[v['no'] for v in snap['versions']]} · {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
