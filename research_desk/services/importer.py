"""Import Groww reports (CSV or XLSX) and a fundamentals CSV.

Groww's exact column names were not verified against a real export, so columns are
matched by alias and every import is previewed before anything is written.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime
from typing import Dict, List, Optional

from .. import db
from .seed import upsert_instrument

ALIASES = {
    "name": ["stock name", "scheme name", "company name", "name", "instrument"],
    "symbol": ["symbol", "trading symbol", "nse symbol"],
    "isin": ["isin", "isin code"],
    "units": ["quantity", "units", "qty", "shares"],
    "invested": ["invested value", "buy value", "invested amount", "invested", "total investment"],
    "avg_price": ["average buy price", "avg buy price", "average price", "avg price", "avg nav"],
    "date": ["execution date and time", "date", "order date", "trade date", "transaction date"],
    "type": ["type", "transaction type", "order type", "buy/sell", "trade type"],
    "amount": ["amount", "value", "order value", "trade value"],
    "price": ["price", "nav", "execution price"],
}


def read_table(filename: str, content: bytes) -> List[List[str]]:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        rows = []
        for row in book.active.iter_rows(values_only=True):
            rows.append(["" if c is None else c.strftime("%Y-%m-%d") if isinstance(c, (date, datetime)) else str(c) for c in row])
        return rows
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig", errors="replace"))))


def _map_header(row: List[str]) -> Dict[str, int]:
    cells = [str(c).strip().lower() for c in row]
    found = {}
    for field, names in ALIASES.items():
        for name in names:
            if name in cells:
                found[field] = cells.index(name)
                break
    return found


def find_header(table: List[List[str]], kind: str):
    need = {"units"} | ({"date", "type"} if kind == "orders" else set())
    for index, row in enumerate(table[:40]):
        mapping = _map_header(row)
        if need <= set(mapping) and ({"name", "isin", "symbol"} & set(mapping)):
            return index, mapping
    raise ValueError("Could not find a header row with %s and a name, symbol or ISIN column" % ", ".join(sorted(need)))


def number(text: str) -> Optional[float]:
    cleaned = re.sub(r"[₹,\s]", "", str(text or ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_date(text: str) -> Optional[str]:
    text = str(text).strip()
    for pattern in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d-%b-%Y"):
        for candidate in (text, text[:10], text[:11]):
            try:
                return datetime.strptime(candidate.strip(), pattern).date().isoformat()
            except ValueError:
                continue
    return None


def parse(filename: str, content: bytes, kind: str) -> dict:
    if kind not in ("holdings", "orders"):
        raise ValueError("kind must be holdings or orders")
    table = read_table(filename, content)
    start, columns = find_header(table, kind)
    good, skipped = [], []
    for offset, row in enumerate(table[start + 1:], start=start + 2):
        def cell(field: str) -> str:
            index = columns.get(field)
            return str(row[index]).strip() if index is not None and index < len(row) else ""

        if not any(str(c).strip() for c in row):
            continue
        item = {"line": offset, "name": cell("name") or cell("symbol") or cell("isin"),
                "symbol": cell("symbol") or None, "isin": cell("isin") or None, "units": number(cell("units"))}
        if not item["name"] or item["units"] is None or item["units"] <= 0:
            skipped.append({"line": offset, "reason": "no name or quantity"})
            continue
        invested = number(cell("invested"))
        if invested is None and number(cell("avg_price")) is not None:
            invested = number(cell("avg_price")) * item["units"]
        if kind == "holdings":
            item["invested"] = invested
        else:
            side = cell("type").lower()
            item["kind"] = "buy" if side.startswith(("b", "pur", "sip")) else "sell" if side.startswith(("s", "red")) else None
            if side.startswith("sip"):
                item["kind"] = "buy"
            item["date"] = parse_date(cell("date"))
            amount = number(cell("amount"))
            if amount is None and number(cell("price")) is not None:
                amount = number(cell("price")) * item["units"]
            item["amount"] = amount
            if not (item["kind"] and item["date"] and item["amount"]):
                skipped.append({"line": offset, "reason": "missing date, buy/sell type or amount"})
                continue
        good.append(item)
    return {"columns": sorted(columns), "rows": good, "skipped": skipped}


def _normal(name: str) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", name.lower())
    drop = {"fund", "direct", "plan", "growth", "option", "ltd", "limited"}
    return " ".join(w for w in text.split() if w not in drop)


def match(conn, item: dict, instrument_kind: str) -> Optional[int]:
    for column in ("isin", "symbol"):
        if item.get(column):
            row = conn.execute("SELECT id FROM instrument WHERE %s = ?" % column, (item[column],)).fetchone()
            if row:
                return row["id"]
    wanted = _normal(item["name"])
    hits = [r["id"] for r in db.rows(conn, "SELECT id, name FROM instrument WHERE kind = ?", (instrument_kind,)) if _normal(r["name"]) == wanted]
    return hits[0] if len(hits) == 1 else None


def commit(conn, parsed: dict, kind: str, instrument_kind: str) -> dict:
    added = duplicates = 0
    unmatched, needs_symbol = [], []
    seen: Dict[str, int] = {}
    for item in parsed["rows"]:
        ident = match(conn, item, instrument_kind)
        if ident is None:
            if not (item.get("isin") or item.get("symbol")):
                unmatched.append(item["name"])
                continue
            ident = upsert_instrument(conn, {"kind": instrument_kind, "name": item["name"], "isin": item.get("isin"),
                                             "symbol": item.get("symbol"), "asset_class": "stock" if instrument_kind == "stock" else "equity_fund"})
        if item.get("isin") and not conn.execute("SELECT 1 FROM instrument WHERE isin = ?", (item["isin"],)).fetchone():
            conn.execute("UPDATE instrument SET isin = ? WHERE id = ? AND isin IS NULL", (item["isin"], ident))
        if instrument_kind == "stock" and not conn.execute("SELECT symbol FROM instrument WHERE id = ?", (ident,)).fetchone()["symbol"]:
            needs_symbol.append(item["name"])
        if kind == "holdings":
            conn.execute("""INSERT INTO holding (instrument_id, units, invested, noted_value, as_of, source)
                VALUES (?, ?, ?, NULL, date('now'), 'groww') ON CONFLICT(instrument_id) DO UPDATE SET
                units = excluded.units, invested = excluded.invested, noted_value = NULL, as_of = excluded.as_of, source = 'groww'""",
                         (ident, item["units"], item["invested"]))
            added += 1
        else:
            key = "%s|%s|%s|%.4f|%.2f" % (ident, item["date"], item["kind"], item["units"], item["amount"])
            seen[key] = seen.get(key, 0) + 1  # two identical orders on one day are both real
            print_ = hashlib.sha256(("%s|%d" % (key, seen[key])).encode()).hexdigest()
            cursor = conn.execute("INSERT OR IGNORE INTO txn (instrument_id, date, kind, units, amount, fingerprint) VALUES (?, ?, ?, ?, ?, ?)",
                                  (ident, item["date"], item["kind"], item["units"], item["amount"], print_))
            added += cursor.rowcount
            duplicates += 1 - cursor.rowcount
    if kind == "holdings" and added and not unmatched and not parsed["skipped"]:
        # A clean holdings report is the full list, so the seeded count no longer applies.
        noted = db.get_setting(conn, "noted_totals") or {}
        if noted.pop(instrument_kind + "_count", None) is not None:
            db.set_setting(conn, "noted_totals", noted)
    return {"added": added, "duplicates": duplicates, "unmatched": unmatched,
            "needs_symbol": sorted(set(needs_symbol)), "skipped": parsed["skipped"]}


FUNDAMENTAL_FIELDS = ["sales", "profit", "ebit", "total_assets", "current_liabilities", "equity",
                      "borrowings", "cfo", "capex", "eps", "promoter_pct", "pledge_pct"]


def import_fundamentals(conn, content: bytes) -> dict:
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    if not reader.fieldnames or not {"symbol", "fiscal_year"} <= set(reader.fieldnames):
        raise ValueError("Use data/templates/fundamentals.csv: symbol and fiscal_year columns are required")
    added, errors = 0, []
    for line, row in enumerate(reader, start=2):
        stock = conn.execute("SELECT id FROM instrument WHERE kind = 'stock' AND symbol = ?", (row["symbol"].strip().upper(),)).fetchone()
        year = number(row["fiscal_year"])
        if not stock or not year:
            errors.append("line %d: unknown symbol (add it on the Stocks page first) or bad year" % line)
            continue
        values = [number(row.get(f, "")) for f in FUNDAMENTAL_FIELDS]
        conn.execute("INSERT OR REPLACE INTO fundamental (instrument_id, fiscal_year, filed_on, source_url, %s) VALUES (?, ?, ?, ?, %s)"
                     % (", ".join(FUNDAMENTAL_FIELDS), ", ".join("?" * len(FUNDAMENTAL_FIELDS))),
                     (stock["id"], int(year), parse_date(row.get("filed_on", "")), row.get("source_url") or None, *values))
        added += 1
    return {"added": added, "errors": errors}
