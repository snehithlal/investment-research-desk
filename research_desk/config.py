"""Paths and environment settings. Everything personal lives outside the repo."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
HOST = "127.0.0.1"  # never bind anything else; see docs/ARCHITECTURE.md


def load_env(path: Path = REPO_ROOT / ".env") -> None:
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def home() -> Path:
    """Folder holding the database and local backups."""
    path = Path(os.environ.get("RESEARCH_DESK_HOME") or Path.home() / ".research-desk").expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return home() / "research_desk.db"


def backup_dir() -> Path:
    path = home() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def port() -> int:
    return int(os.environ.get("RESEARCH_DESK_PORT", "8765"))


def now_ist() -> datetime:
    return datetime.now(IST)
