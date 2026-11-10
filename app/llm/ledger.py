"""호출 로그 + 예산 상한 단일 원장 (c12b).

모든 호출이 llm_calls에 한 줄을 남긴다. 예산은 과정별·실행별 2단 상한.
상한에 걸리면 BudgetExceeded — 호출한 쪽은 그때까지의 결과를 '중단됨'으로 저장한다.
금액은 Claude Code 헤드리스가 알려 주는 환산 비용(USD)이며 실제 청구액이 아니다.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.llm.base import Usage

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    project TEXT NOT NULL,
    run_id TEXT,
    step TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0,
    duration_s REAL NOT NULL DEFAULT 0,
    error TEXT
);
"""


class BudgetExceeded(RuntimeError):
    def __init__(self, scope: str, spent: float, limit: float):
        super().__init__(f"{scope} 예산 상한 도달: 환산 ${spent:.2f} / ${limit:.2f}")
        self.scope, self.spent, self.limit = scope, spent, limit


class Ledger:
    def __init__(self, db_path: str | Path = ":memory:", project_limit: float | None = None,
                 run_limit: float | None = None):
        self.db_path = str(db_path)
        self.project_limit, self.run_limit = project_limit, run_limit
        self._mem = sqlite3.connect(":memory:", check_same_thread=False) if self.db_path == ":memory:" else None
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        if self._mem is not None:
            return self._mem
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.db_path)

    def _exec(self, sql: str, args: tuple = ()) -> list[tuple]:
        conn = self._conn()
        if self._mem is not None:
            with conn:
                return conn.execute(sql, args).fetchall()
        with closing(conn), conn:
            return conn.execute(sql, args).fetchall()

    def record(self, *, project: str, step: str, run_id: str | None, provider: str, usage: Usage,
               error: str | None) -> None:
        self._exec(
            "INSERT INTO llm_calls (at, project, run_id, step, provider, model, input_tokens, output_tokens,"
            " cost_usd, duration_s, error) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), project, run_id, step, provider, usage.model,
             usage.input_tokens, usage.output_tokens, usage.cost_usd, round(usage.duration_s, 2), error),
        )

    def month_spent(self, month: str, provider: str | None = None) -> dict:
        """month='YYYY-MM'. 환산 비용 합계와 호출 수(공급자별로 거를 수 있음: claude_cli=실제, mock=시연)."""
        sql = "SELECT COALESCE(SUM(cost_usd),0), COUNT(*) FROM llm_calls WHERE substr(at,1,7)=?"
        args: tuple = (month,)
        if provider:
            sql += " AND provider=?"
            args += (provider,)
        cost, n = self._exec(sql, args)[0]
        return {"month": month, "cost_usd": round(cost, 4), "calls": n}

    def spent(self, project: str, run_id: str | None = None) -> float:
        if run_id:
            rows = self._exec("SELECT COALESCE(SUM(cost_usd),0) FROM llm_calls WHERE project=? AND run_id=?",
                              (project, run_id))
        else:
            rows = self._exec("SELECT COALESCE(SUM(cost_usd),0) FROM llm_calls WHERE project=?", (project,))
        return float(rows[0][0])

    def ensure_budget(self, project: str, run_id: str | None = None) -> None:
        if self.project_limit is not None and (s := self.spent(project)) >= self.project_limit:
            raise BudgetExceeded("과정", s, self.project_limit)
        if run_id and self.run_limit is not None and (s := self.spent(project, run_id)) >= self.run_limit:
            raise BudgetExceeded("실행", s, self.run_limit)

    def calls(self, project: str | None = None) -> list[dict]:
        cols = ("id", "at", "project", "run_id", "step", "provider", "model", "input_tokens", "output_tokens",
                "cost_usd", "duration_s", "error")
        sql = f"SELECT {', '.join(cols)} FROM llm_calls"
        rows = self._exec(sql + " WHERE project=? ORDER BY id", (project,)) if project else self._exec(
            sql + " ORDER BY id")
        return [dict(zip(cols, r)) for r in rows]

    def estimate(self, project: str | None = None, step: str | None = None) -> float | None:
        """c1a 실행 전 예상 비용: 지난 성공 호출 비용의 중앙값 (joupark estimate)."""
        sql, args = "SELECT cost_usd FROM llm_calls WHERE error IS NULL", []
        if project:
            sql, args = sql + " AND project=?", [*args, project]
        if step:
            sql, args = sql + " AND step=?", [*args, step]
        vals = sorted(r[0] for r in self._exec(sql + " ORDER BY cost_usd", tuple(args)))
        if not vals:
            return None
        mid = len(vals) // 2
        return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2

    def estimate_prefix(self, prefix: str) -> float | None:
        vals = [r[0] for r in self._exec("SELECT cost_usd FROM llm_calls WHERE error IS NULL AND step LIKE ? "
                                         "ORDER BY cost_usd", (prefix + "%",))]
        if not vals:
            return None
        mid = len(vals) // 2
        return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
