"""SQLite 저장소 (설계서 §5.3).

과정(projects) · 서류(source_docs) · 버전(versions) · 작업(jobs) · 관문 기록(gate_records).
원장(llm_calls)은 app/llm/ledger.py가 같은 파일에 만든다.
본문이 큰 구조체는 JSON 열에 pydantic 모델 그대로 넣는다. 스레드마다 연결을 새로 연다(작업 스레드 대비).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.models import GateRecord, Version

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL,                 -- live | demo
    title TEXT NOT NULL,
    preset_id TEXT NOT NULL,
    domain_id TEXT NOT NULL DEFAULT 'game_dev',
    status TEXT NOT NULL,               -- draft | rules_confirmed | conditions_set | in_review | approved
    data TEXT NOT NULL DEFAULT '{}',    -- rules, notice summary, conditions, roster, threshold …
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_docs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- announcement | criteria | form | regulation | other
    source_format TEXT NOT NULL,
    text TEXT NOT NULL,
    warnings TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    no INTEGER NOT NULL,
    origin TEXT NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, no)
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,               -- queued | running | done | failed | stopped
    progress TEXT NOT NULL DEFAULT '',
    result TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learning_runs (       -- Q6: 학습 기록은 같은 SQLite에 learning_ 접두어
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    persona_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    data TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gate_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    gate TEXT NOT NULL,
    by TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._lock = threading.Lock()
        with self.tx() as c:
            c.executescript(SCHEMA)
            # 이전 DB 이어 쓰기: 작업 진행 기록(log)·취소 요청(cancel) 칸 추가
            cols = {r[1] for r in c.execute("PRAGMA table_info(jobs)").fetchall()}
            if "log" not in cols:
                c.execute("ALTER TABLE jobs ADD COLUMN log TEXT NOT NULL DEFAULT '[]'")
            if "cancel" not in cols:
                c.execute("ALTER TABLE jobs ADD COLUMN cancel INTEGER NOT NULL DEFAULT 0")
            if "code_version" not in cols:   # 작업을 돌린 코드의 git 커밋 (평가 지표를 수정 전/후로 나눔)
                c.execute("ALTER TABLE jobs ADD COLUMN code_version TEXT NOT NULL DEFAULT ''")

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            if self.path != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")
            self._local.conn = conn
        return conn

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        c = self._conn()
        with self._lock, c:
            yield c

    # ── 과정 ──
    def create_project(self, *, mode: str, title: str, preset_id: str, domain_id: str = "game_dev",
                       data: dict | None = None) -> dict:
        pid, now = new_id("p"), _now()
        with self.tx() as c:
            c.execute("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?)",
                      (pid, mode, title, preset_id, domain_id, "draft", json.dumps(data or {}, ensure_ascii=False),
                       now, now))
        return self.project(pid)

    def project(self, pid: str) -> dict | None:
        r = self._conn().execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"])
        return d

    def projects(self, mode: str) -> list[dict]:
        rows = self._conn().execute("SELECT id FROM projects WHERE mode=? ORDER BY updated_at DESC", (mode,)).fetchall()
        return [self.project(r["id"]) for r in rows]

    def update_project(self, pid: str, *, status: str | None = None, title: str | None = None,
                       data: dict[str, Any] | None = None) -> dict:
        """data는 기존 data에 키 단위로 덮어쓴다."""
        with self.tx() as c:
            cur = json.loads(c.execute("SELECT data FROM projects WHERE id=?", (pid,)).fetchone()["data"])
            if data:
                cur.update(data)
            sets, args = ["data=?", "updated_at=?"], [json.dumps(cur, ensure_ascii=False, default=str), _now()]
            if status:
                sets.append("status=?")
                args.append(status)
            if title:
                sets.append("title=?")
                args.append(title)
            c.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", (*args, pid))
        return self.project(pid)

    def delete_project(self, pid: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM projects WHERE id=?", (pid,))
            c.execute("DELETE FROM jobs WHERE project_id=?", (pid,))
            c.execute("DELETE FROM gate_records WHERE project_id=?", (pid,))

    # ── 서류 ──
    def add_doc(self, pid: str, *, filename: str, kind: str, source_format: str, text: str,
                warnings: list[str]) -> dict:
        did = new_id("d")
        with self.tx() as c:
            c.execute("INSERT INTO source_docs VALUES (?,?,?,?,?,?,?,?)",
                      (did, pid, filename, kind, source_format, text, json.dumps(warnings, ensure_ascii=False), _now()))
        return self.doc(did)

    def doc(self, did: str) -> dict | None:
        r = self._conn().execute("SELECT * FROM source_docs WHERE id=?", (did,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["warnings"] = json.loads(d["warnings"])
        return d

    def docs(self, pid: str) -> list[dict]:
        rows = self._conn().execute("SELECT id FROM source_docs WHERE project_id=? ORDER BY created_at", (pid,))
        return [self.doc(r["id"]) for r in rows.fetchall()]

    def update_doc(self, did: str, *, kind: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE source_docs SET kind=? WHERE id=?", (kind, did))

    def delete_doc(self, did: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM source_docs WHERE id=?", (did,))

    # ── 버전 ──
    def next_version_no(self, pid: str) -> int:
        r = self._conn().execute("SELECT COALESCE(MAX(no),0) FROM versions WHERE project_id=?", (pid,)).fetchone()
        return int(r[0]) + 1

    def save_version(self, v: Version) -> Version:
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO versions VALUES (?,?,?,?,?,?)",
                      (v.project_id, v.no, v.origin, v.status, v.model_dump_json(), v.created_at.isoformat()))
            c.execute("UPDATE projects SET updated_at=? WHERE id=?", (_now(), v.project_id))
        return v

    def version(self, pid: str, no: int) -> Version | None:
        r = self._conn().execute("SELECT data FROM versions WHERE project_id=? AND no=?", (pid, no)).fetchone()
        return Version.model_validate_json(r["data"]) if r else None

    def versions(self, pid: str) -> list[Version]:
        rows = self._conn().execute("SELECT data FROM versions WHERE project_id=? ORDER BY no", (pid,)).fetchall()
        return [Version.model_validate_json(r["data"]) for r in rows]

    def all_versions(self, mode: str) -> list[tuple[dict, Version]]:
        rows = self._conn().execute(
            "SELECT v.data, v.project_id FROM versions v JOIN projects p ON p.id=v.project_id WHERE p.mode=? "
            "ORDER BY v.created_at DESC", (mode,)).fetchall()
        projects: dict[str, dict] = {}
        out = []
        for r in rows:
            p = projects.setdefault(r["project_id"], self.project(r["project_id"]))
            out.append((p, Version.model_validate_json(r["data"])))
        return out

    # ── 작업 ──
    def create_job(self, pid: str, kind: str, code_version: str = "") -> dict:
        jid, now = new_id("j"), _now()
        with self.tx() as c:
            c.execute("INSERT INTO jobs (id, project_id, kind, status, progress, result, error, created_at, updated_at,"
                      " code_version) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (jid, pid, kind, "queued", "", None, None, now, now, code_version))
        return self.job(jid)

    def job(self, jid: str) -> dict | None:
        r = self._conn().execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["result"] = json.loads(d["result"]) if d["result"] else None
        d["log"] = json.loads(d.get("log") or "[]")
        d["cancel"] = bool(d.get("cancel"))
        return d

    def job_for_version(self, pid: str, no: int) -> dict | None:
        """그 버전을 만든 작업 (결과에 version 번호가 있는 가장 최근 작업). 평가에서 비용 기록(run_id)을 찾는 데 쓴다."""
        rows = self._conn().execute("SELECT id FROM jobs WHERE project_id=? AND status='done' ORDER BY created_at DESC",
                                    (pid,)).fetchall()
        for r in rows:
            j = self.job(r["id"])
            if isinstance(j and j["result"], dict) and j["result"].get("version") == no:
                return j
        return None

    def update_job(self, jid: str, *, status: str | None = None, progress: str | None = None,
                   result: Any = None, error: str | None = None) -> None:
        sets, args = ["updated_at=?"], [_now()]
        for col, val in (("status", status), ("progress", progress), ("error", error)):
            if val is not None:
                sets.append(f"{col}=?")
                args.append(val)
        if progress is not None:
            # 작업 타임라인: 진행 문구가 바뀔 때마다 시각과 함께 쌓는다(최근 40개)
            sets.append("log=json_insert(CASE WHEN json_array_length(log) >= 40 THEN json_remove(log, '$[0]') ELSE log END,"
                        " '$[#]', json_object('at', ?, 'msg', ?))")
            args += [_now(), progress]
        if result is not None:
            sets.append("result=?")
            args.append(json.dumps(result, ensure_ascii=False, default=str))
        with self.tx() as c:
            c.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", (*args, jid))

    def request_cancel(self, jid: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE jobs SET cancel=1, updated_at=? WHERE id=? AND status IN ('queued','running')", (_now(), jid))

    def cancel_requested(self, jid: str) -> bool:
        r = self._conn().execute("SELECT cancel FROM jobs WHERE id=?", (jid,)).fetchone()
        return bool(r and r["cancel"])

    def typical_seconds(self, kind: str, mode: str) -> int | None:
        """같은 종류·모드로 끝난 작업들의 소요 시간 중간값(초). 기록이 없으면 None."""
        rows = self._conn().execute(
            "SELECT (julianday(j.updated_at) - julianday(j.created_at)) * 86400 AS s FROM jobs j"
            " JOIN projects p ON p.id = j.project_id WHERE j.kind=? AND p.mode=? AND j.status='done'"
            " ORDER BY j.created_at DESC LIMIT 20", (kind, mode)).fetchall()
        xs = sorted(r["s"] for r in rows if r["s"] is not None)
        return round(xs[len(xs) // 2]) if xs else None

    def active_job(self, pid: str) -> dict | None:
        r = self._conn().execute(
            "SELECT id FROM jobs WHERE project_id=? AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 1",
            (pid,)).fetchone()
        return self.job(r["id"]) if r else None

    def recent_jobs(self, pid: str, limit: int = 10) -> list[dict]:
        rows = self._conn().execute("SELECT id FROM jobs WHERE project_id=? ORDER BY created_at DESC LIMIT ?",
                                    (pid, limit)).fetchall()
        return [self.job(r["id"]) for r in rows]

    def fail_stale_jobs(self) -> int:
        """서버가 다시 켜지면 돌던 작업은 이어 갈 수 없으므로 '중단됨'으로 표시한다."""
        with self.tx() as c:
            n = c.execute("UPDATE jobs SET status='stopped', error='서버가 다시 시작돼 작업이 멈췄어요. 그때까지 결과는 남아 있어요. 다시 실행해 주세요.',"
                          " updated_at=? WHERE status IN ('queued','running')", (_now(),)).rowcount
        return n

    # ── 학습 기록 (Phase 3) ──
    def add_learning_run(self, pid: str, version: int, persona_id: str, subject: str, data: dict) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO learning_runs (project_id, version, persona_id, subject, data, at) VALUES (?,?,?,?,?,?)",
                      (pid, version, persona_id, subject, json.dumps(data, ensure_ascii=False), _now()))

    def learning_runs(self, pid: str, version: int) -> list[dict]:
        rows = self._conn().execute("SELECT persona_id, subject, data, at FROM learning_runs WHERE project_id=? AND version=? "
                                    "ORDER BY id", (pid, version)).fetchall()
        return [{"persona_id": r["persona_id"], "subject": r["subject"], "at": r["at"], **json.loads(r["data"])} for r in rows]

    # ── 관문 ──
    def record_gate(self, pid: str, rec: GateRecord) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO gate_records (project_id, gate, by, note, at) VALUES (?,?,?,?,?)",
                      (pid, rec.gate, rec.by, rec.note, rec.at.isoformat(timespec="seconds")))

    def gates(self, pid: str) -> list[dict]:
        rows = self._conn().execute("SELECT gate, by, note, at FROM gate_records WHERE project_id=? ORDER BY id",
                                    (pid,)).fetchall()
        return [dict(r) for r in rows]
