"""템플릿(사업 프리셋) 변경 기록 저장소.

기본 제공판(presets/*.json)은 rev 0이고 여기 저장하지 않는다. 화면에서 저장할 때마다 전체 본문을
새 판(rev 1, 2 …)으로 한 줄씩 쌓는다. 지우거나 덮어쓰지 않으므로 누가·언제·왜 바꿨는지 끝까지 남는다.
보관(archived)도 새 판으로 기록한다.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS template_revisions (
    template_id TEXT NOT NULL,
    rev INTEGER NOT NULL,
    body TEXT NOT NULL,                 -- RulePreset JSON 전체
    author TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',      -- 바꾼 이유(필수)
    summary TEXT NOT NULL DEFAULT '',   -- 직전 판 대비 요약(코드 계산)
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    file_sha TEXT NOT NULL DEFAULT '',  -- 저장 당시 저장소 기본판 파일(presets/<id>.json) 해시. 파일이 나중에 바뀌면 알린다
    PRIMARY KEY (template_id, rev)
);
"""


class RevisionConflict(RuntimeError):
    def __init__(self, latest: int):
        super().__init__(f"다른 사람이 먼저 저장했어요(지금 판 rev {latest}). 새로 불러온 뒤 다시 고쳐 주세요.")
        self.latest = latest


class TemplateStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._c()) as c, c:
            c.executescript(SCHEMA)
            cols = {r[1] for r in c.execute("PRAGMA table_info(template_revisions)").fetchall()}
            if "file_sha" not in cols:
                c.execute("ALTER TABLE template_revisions ADD COLUMN file_sha TEXT NOT NULL DEFAULT ''")

    def _c(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        return c

    def latest_rev(self, tid: str) -> int:
        with closing(self._c()) as c:
            row = c.execute("SELECT MAX(rev) FROM template_revisions WHERE template_id=?", (tid,)).fetchone()
        return row[0] or 0

    def latest(self, tid: str) -> dict | None:
        with closing(self._c()) as c:
            row = c.execute("SELECT * FROM template_revisions WHERE template_id=? ORDER BY rev DESC LIMIT 1",
                            (tid,)).fetchone()
        return dict(row) if row else None

    def get(self, tid: str, rev: int) -> dict | None:
        with closing(self._c()) as c:
            row = c.execute("SELECT * FROM template_revisions WHERE template_id=? AND rev=?", (tid, rev)).fetchone()
        return dict(row) if row else None

    def history(self, tid: str) -> list[dict]:
        with closing(self._c()) as c:
            rows = c.execute("SELECT template_id, rev, author, note, summary, archived, created_at "
                             "FROM template_revisions WHERE template_id=? ORDER BY rev DESC", (tid,)).fetchall()
        return [dict(r) for r in rows]

    def ids(self) -> list[str]:
        with closing(self._c()) as c:
            return [r[0] for r in c.execute("SELECT DISTINCT template_id FROM template_revisions").fetchall()]

    def save(self, tid: str, body: str, *, base_rev: int, author: str, note: str, summary: str,
             archived: bool = False, file_sha: str = "") -> int:
        """base_rev가 지금 최신 판이 아니면 RevisionConflict(동시 편집으로 덮어쓰지 않게)."""
        with closing(self._c()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            cur = c.execute("SELECT MAX(rev) FROM template_revisions WHERE template_id=?", (tid,)).fetchone()[0] or 0
            if cur != base_rev:
                raise RevisionConflict(cur)
            rev = cur + 1
            c.execute("INSERT INTO template_revisions (template_id, rev, body, author, note, summary, archived, created_at, "
                      "file_sha) VALUES (?,?,?,?,?,?,?,?,?)",
                      (tid, rev, body, author, note, summary, int(archived),
                       datetime.now().isoformat(timespec="seconds"), file_sha))
        return rev

    # catalog 덮어쓰기용
    def overlay_get(self, tid: str) -> str | None:
        row = self.latest(tid)
        return row["body"] if row else None
