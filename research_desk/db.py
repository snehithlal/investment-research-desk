"""SQLite access and migrations."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from . import config

MIGRATIONS = Path(__file__).parent / "migrations"

DEFAULT_SETTINGS = {
    # Example values. Change them in the app: they are your rules, not advice.
    "target_mix": {"equity_fund": 50, "stock": 20, "debt_fund": 20, "metal_fund": 10},
    "limits": {"stock_pct": 15, "sector_pct": 15},
    "screen_rules": {"min_roce": 15, "max_debt_equity": 0.5, "min_profit_cagr_3y": 12, "max_pledge_pct": 5},
    "near_dma_pct": 5,
    "inflation_pct": 6,
    "noted_totals": {},
}


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path or config.db_path()), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def session(path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    conn = connect(path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def db_path_exists() -> bool:
    return config.db_path().exists()


def migrate(path: Optional[Path] = None) -> int:
    """Apply numbered SQL files that have not run yet. Never edit an applied file."""
    conn = connect(path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for file in sorted(MIGRATIONS.glob("*.sql")):
            number = int(file.name.split("_")[0])
            if number > version:
                conn.executescript("BEGIN;\n" + file.read_text() + "\nPRAGMA user_version = %d;\nCOMMIT;" % number)
                version = number
        return version
    finally:
        conn.close()


def get_setting(conn: sqlite3.Connection, key: str) -> Any:
    row = conn.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else DEFAULT_SETTINGS.get(key)


def set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO setting (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )


def rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]
