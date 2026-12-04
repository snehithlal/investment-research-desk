"""Load a portfolio file and public fund facts. Re-running updates, never duplicates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .. import config, db

REFERENCE = config.REPO_ROOT / "local" / "fund_facts.json"
PERSONAL = config.REPO_ROOT / "local" / "my_portfolio.json"
EXAMPLE = config.REPO_ROOT / "data" / "templates" / "portfolio.example.json"


def upsert_instrument(conn, item: dict) -> int:
    row = None
    if item.get("isin"):
        row = conn.execute("SELECT id FROM instrument WHERE isin = ?", (item["isin"],)).fetchone()
    if not row and item.get("symbol"):
        row = conn.execute("SELECT id FROM instrument WHERE symbol = ?", (item["symbol"],)).fetchone()
    if not row:
        row = conn.execute("SELECT id FROM instrument WHERE name = ? AND kind = ?", (item["name"], item["kind"])).fetchone()
    fields = ["kind", "name", "symbol", "isin", "category", "asset_class", "sector", "is_financial", "groww_url"]
    present = {f: item[f] for f in fields if item.get(f) is not None}
    if row:
        sets = ", ".join("%s = ?" % f for f in present)
        conn.execute("UPDATE instrument SET %s WHERE id = ?" % sets, (*present.values(), row["id"]))
        return row["id"]
    columns = ", ".join(present)
    marks = ", ".join("?" for _ in present)
    return conn.execute("INSERT INTO instrument (%s) VALUES (%s)" % (columns, marks), tuple(present.values())).lastrowid


def load(path: Optional[Path] = None) -> str:
    path = path or (PERSONAL if PERSONAL.exists() else EXAMPLE)
    portfolio = json.loads(Path(path).read_text())
    facts = json.loads(REFERENCE.read_text()) if REFERENCE.exists() else {"funds": []}
    facts_by_isin = {f["isin"]: f for f in facts["funds"]}
    count = 0
    with db.session() as conn:
        for item in portfolio.get("instruments", []):
            ident = upsert_instrument(conn, item)
            count += 1
            holding = item.get("holding")
            if holding:
                # Never overwrite holdings that were imported from a Groww report.
                conn.execute("""INSERT INTO holding (instrument_id, units, invested, noted_value, as_of, source)
                    VALUES (?, ?, ?, ?, ?, 'seed') ON CONFLICT(instrument_id) DO NOTHING""",
                             (ident, holding.get("units"), holding.get("invested"), holding.get("noted_value"), holding.get("as_of")))
            if item.get("sip") is not None:
                conn.execute("""INSERT INTO sip (instrument_id, monthly_amount) VALUES (?, ?)
                    ON CONFLICT(instrument_id) DO NOTHING""", (ident, item["sip"]))
            fact = facts_by_isin.get(item.get("isin"))
            if fact:
                conn.execute("INSERT OR REPLACE INTO fund_reference VALUES (?, ?)", (ident, json.dumps(fact)))
        for key, value in portfolio.get("settings", {}).items():
            conn.execute("INSERT OR IGNORE INTO setting VALUES (?, ?)", (key, json.dumps(value)))
    return "loaded %d instruments from %s" % (count, Path(path).name)
