from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


class BenchmarkCache:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS entries (key TEXT PRIMARY KEY, kind TEXT NOT NULL, value TEXT NOT NULL)"
        )
        self.connection.commit()

    @staticmethod
    def key(kind: str, model: str, mode: str, claim: str, evidence: str) -> str:
        raw = json.dumps([kind, model, mode, claim, evidence], ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str) -> Any | None:
        row = self.connection.execute("SELECT value FROM entries WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, kind: str, value: Any) -> None:
        self.connection.execute(
            "INSERT OR REPLACE INTO entries(key, kind, value) VALUES (?, ?, ?)",
            (key, kind, json.dumps(value, separators=(",", ":"))),
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()
