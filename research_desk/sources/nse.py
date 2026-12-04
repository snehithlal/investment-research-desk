"""NSE end-of-day files. Both are plain CSV on nsearchives.nseindia.com."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Dict, List, Optional

BHAV_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv"
INDEX_URL = "https://nsearchives.nseindia.com/content/indices/ind_close_all_{d:%d%m%Y}.csv"
EQUITY_SERIES = {"EQ", "BE"}


class StaleFile(Exception):
    """The file served is for a different date (NSE can do this around holidays)."""


def _records(text: str) -> List[Dict[str, str]]:
    reader = csv.reader(io.StringIO(text))
    header = [h.strip() for h in next(reader, [])]
    return [dict(zip(header, (c.strip() for c in row))) for row in reader if row]


def _number(value: Optional[str]) -> Optional[float]:
    try:
        return float((value or "").replace(",", ""))
    except ValueError:
        return None


def parse_bhav(text: str, expected: date) -> List[Dict]:
    records = _records(text)
    if not records or "SYMBOL" not in records[0] or "CLOSE_PRICE" not in records[0]:
        raise ValueError("Unexpected bhavcopy format")
    served = datetime.strptime(records[0]["DATE1"], "%d-%b-%Y").date()
    if served != expected:
        raise StaleFile("asked for %s, file is for %s" % (expected, served))
    out = []
    for r in records:
        close = _number(r.get("CLOSE_PRICE"))
        if r.get("SERIES") not in EQUITY_SERIES or close is None:
            continue
        out.append({"symbol": r["SYMBOL"], "date": expected.isoformat(), "open": _number(r.get("OPEN_PRICE")),
                    "high": _number(r.get("HIGH_PRICE")), "low": _number(r.get("LOW_PRICE")), "close": close,
                    "volume": _number(r.get("TTL_TRD_QNTY")), "delivery_pct": _number(r.get("DELIV_PER"))})
    return out


def parse_index_close(text: str, expected: date) -> List[Dict]:
    records = _records(text)
    if not records or "Index Name" not in records[0]:
        raise ValueError("Unexpected index file format")
    served = datetime.strptime(records[0]["Index Date"], "%d-%m-%Y").date()
    if served != expected:
        raise StaleFile("asked for %s, file is for %s" % (expected, served))
    out = []
    for r in records:
        close = _number(r.get("Closing Index Value"))
        if close is None:
            continue
        out.append({"name": r["Index Name"], "date": expected.isoformat(), "close": close,
                    "change_pct": _number(r.get("Change(%)")), "pe": _number(r.get("P/E")),
                    "pb": _number(r.get("P/B")), "div_yield": _number(r.get("Div Yield"))})
    return out
