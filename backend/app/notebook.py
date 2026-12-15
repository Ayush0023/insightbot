"""Saved questions ("cells") per dataset, in a small SQLite file (data/insightbot.db)."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS cells (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL,
    mode TEXT,
    payload TEXT NOT NULL,
    pinned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cells_dataset ON cells(dataset_id, created_at);
"""


class Notebook:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or Path(get_settings().data_dir) / "insightbot.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        data = json.loads(r["payload"])
        data.update({"id": r["id"], "dataset_id": r["dataset_id"], "pinned": bool(r["pinned"]),
                     "created_at": r["created_at"]})
        return data

    def add(self, dataset_id: str, cell: dict) -> dict:
        cell_id = uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        payload = {k: v for k, v in cell.items() if k not in ("id", "dataset_id", "pinned", "created_at")}
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO cells (id, dataset_id, question, status, mode, payload, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (cell_id, dataset_id, cell.get("question", ""), cell.get("status", "ok"), cell.get("mode"),
                       json.dumps(payload, ensure_ascii=False), now))
        return self.get(cell_id)

    def replace(self, cell_id: str, cell: dict) -> dict:
        payload = {k: v for k, v in cell.items() if k not in ("id", "dataset_id", "pinned", "created_at")}
        with self._lock, self._conn() as c:
            c.execute("UPDATE cells SET question=?, status=?, mode=?, payload=? WHERE id=?",
                      (cell.get("question", ""), cell.get("status", "ok"), cell.get("mode"),
                       json.dumps(payload, ensure_ascii=False), cell_id))
        return self.get(cell_id)

    def get(self, cell_id: str) -> dict:
        with self._conn() as c:
            r = c.execute("SELECT * FROM cells WHERE id=?", (cell_id,)).fetchone()
        if r is None:
            raise KeyError(cell_id)
        return self._row(r)

    def list(self, dataset_id: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM cells WHERE dataset_id=? ORDER BY created_at, rowid", (dataset_id,)).fetchall()
        return [self._row(r) for r in rows]

    def history(self, dataset_id: str, limit: int = 3) -> list[dict]:
        ok = [c for c in self.list(dataset_id) if c["status"] == "ok"]
        return [{"question": c["question"], "sql": c.get("sql", "")} for c in ok[-limit:]]

    def set_pinned(self, cell_id: str, pinned: bool) -> dict:
        with self._lock, self._conn() as c:
            c.execute("UPDATE cells SET pinned=? WHERE id=?", (1 if pinned else 0, cell_id))
        return self.get(cell_id)

    def delete(self, cell_id: str) -> None:
        self.get(cell_id)
        with self._lock, self._conn() as c:
            c.execute("DELETE FROM cells WHERE id=?", (cell_id,))

    def delete_dataset(self, dataset_id: str) -> None:
        with self._lock, self._conn() as c:
            c.execute("DELETE FROM cells WHERE dataset_id=?", (dataset_id,))

    def counts(self) -> dict[str, int]:
        with self._conn() as c:
            return {r[0]: r[1] for r in c.execute("SELECT dataset_id, COUNT(*) FROM cells GROUP BY 1")}


_nb: Notebook | None = None


def get_notebook() -> Notebook:
    global _nb
    if _nb is None:
        _nb = Notebook()
    return _nb


def set_notebook(nb: Notebook | None) -> None:
    global _nb
    _nb = nb
