"""Local copies, file export/restore and optional encrypted Supabase snapshots."""

from __future__ import annotations

import base64
import json
import os
import sqlite3
from typing import Callable, Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .. import config, db
from ..sources import http

# Order matters: parents before children.
USER_TABLES = ["instrument", "holding", "sip", "txn", "corporate_action", "fundamental", "thesis",
               "thesis_revision", "trigger_rule", "fund_reference", "ai_summary", "setting"]
KEEP_SNAPSHOTS = 10
ITERATIONS = 600_000


class BackupError(Exception):
    pass


def local_copy(label: str = "auto") -> str:
    target = config.backup_dir() / ("%s-%s.db" % (config.now_ist().strftime("%Y%m%d-%H%M%S"), label))
    source, copy = db.connect(), sqlite3.connect(str(target))
    try:
        source.backup(copy)
        _drop_market_data(copy)
    finally:
        copy.close()
        source.close()
    for old in sorted(config.backup_dir().glob("*.db"))[:-30]:
        old.unlink()
    return str(target)


def _drop_market_data(copy: sqlite3.Connection) -> None:
    """Large downloads are left out of local copies; the next update fetches them again."""
    tables = {r[0] for r in copy.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    with copy:
        for table in ("scheme_nav", "price_eod"):
            if table in tables:
                copy.execute("DELETE FROM %s" % table)
        if "scheme" in tables:
            copy.execute("UPDATE scheme SET history_fetched = NULL")
        if "job_run" in tables:
            copy.execute("DELETE FROM job_run")  # so a restored copy starts updating at once
    copy.execute("VACUUM")


def daily_copy() -> None:
    today = config.now_ist().strftime("%Y%m%d")
    if db.db_path_exists() and not list(config.backup_dir().glob(today + "-*.db")):
        local_copy("daily")


def snapshot() -> dict:
    with db.session() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {t: db.rows(conn, "SELECT * FROM %s" % t) for t in USER_TABLES}
    return {"app": "research-desk", "schema_version": version,
            "created_at": config.now_ist().isoformat(timespec="seconds"), "tables": tables}


def restore(data: dict) -> str:
    """Replace user records. All or nothing: any error leaves the database unchanged."""
    if data.get("app") != "research-desk" or "tables" not in data:
        raise BackupError("This is not an Investment Research Desk backup")
    current = db.migrate()
    if data.get("schema_version", 0) > current:
        raise BackupError("Backup is from a newer version of the app; update the app first")
    local_copy("before-restore")
    try:
        with db.session() as conn:
            for table in reversed(USER_TABLES):
                conn.execute("DELETE FROM %s" % table)
            for table in USER_TABLES:
                allowed = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}
                for row in data["tables"].get(table, []):
                    if not set(row) <= allowed:
                        raise BackupError("Unknown column in %s" % table)
                    conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ", ".join(row), ", ".join("?" * len(row))), tuple(row.values()))
    except sqlite3.Error as error:
        raise BackupError("Restore failed, nothing changed: %s" % error)
    return "restored backup from %s. Fund NAV history reloads with the next update" % data.get("created_at")


def _key(passphrase: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS)
    return base64.urlsafe_b64encode(kdf.derive(passphrase.encode()))


def encrypt(data: dict, passphrase: str) -> str:
    if len(passphrase) < 8:
        raise BackupError("Use a passphrase of at least 8 characters")
    salt = os.urandom(16)
    token = Fernet(_key(passphrase, salt)).encrypt(json.dumps(data).encode())
    return base64.b64encode(salt).decode() + "." + token.decode()


def decrypt(blob: str, passphrase: str) -> dict:
    try:
        salt, token = blob.split(".", 1)
        return json.loads(Fernet(_key(passphrase, base64.b64decode(salt))).decrypt(token.encode()))
    except (ValueError, InvalidToken):
        raise BackupError("Wrong passphrase or damaged backup")


def _supabase(path: str, method: str = "GET", body: Optional[dict] = None, send: Callable = http.request) -> list:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SECRET_KEY")
    if not url or not key:
        raise BackupError("Cloud backup is not set up. Add SUPABASE_URL and SUPABASE_SECRET_KEY to .env (docs/INSTALL.md)")
    headers = {"apikey": key, "Authorization": "Bearer " + key, "Content-Type": "application/json", "Prefer": "return=representation"}
    try:
        raw = send(url.rstrip("/") + "/rest/v1/" + path, headers=headers, method=method,
                   data=json.dumps(body).encode() if body is not None else None, retries=1)
    except (http.FetchError, http.NotFound) as error:
        raise BackupError("Supabase request failed (a paused free project must be resumed first): %s" % error)
    return json.loads(raw) if raw else []


def cloud_push(passphrase: str, send: Callable = http.request) -> str:
    data = snapshot()
    _supabase("backup_snapshot", "POST", {"schema_version": data["schema_version"], "payload": encrypt(data, passphrase)}, send)
    old = _supabase("backup_snapshot?select=id&order=id.desc&offset=%d" % KEEP_SNAPSHOTS, send=send)
    for row in old:
        _supabase("backup_snapshot?id=eq.%d" % int(row["id"]), "DELETE", send=send)
    with db.session() as conn:
        db.set_setting(conn, "last_cloud_backup", data["created_at"])
    return "backed up to Supabase at %s" % data["created_at"]


def cloud_restore(passphrase: str, send: Callable = http.request) -> str:
    found = _supabase("backup_snapshot?select=payload&order=id.desc&limit=1", send=send)
    if not found:
        raise BackupError("No cloud backup found")
    return restore(decrypt(found[0]["payload"], passphrase))
