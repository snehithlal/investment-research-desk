"""AMFI daily NAV file: https://portal.amfiindia.com/spages/NAVAll.txt (semicolon separated)."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List

URL = "https://portal.amfiindia.com/spages/NAVAll.txt"


def parse_navall(text: str) -> List[Dict]:
    header: List[str] = []
    out = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(";")]
        if not header:
            if parts[0].lower() == "scheme code":
                header = [p.lower() for p in parts]
            continue
        if len(parts) != len(header) or not parts[0].isdigit():
            continue  # category and fund-house headings
        row = dict(zip(header, parts))
        try:
            nav = float(row["net asset value"])
            day = datetime.strptime(row["date"], "%d-%b-%Y").date().isoformat()
        except (ValueError, KeyError):
            continue
        isins = [v for k, v in row.items() if k.startswith("isin") and v and v != "-"]
        name = " ".join(x for x in (row.get("scheme name"), row.get("plan"), row.get("option")) if x)
        out.append({"scheme_code": parts[0], "isins": isins, "name": name, "nav": nav, "date": day,
                    "plan": row.get("plan", ""), "option": row.get("option", "")})
    if not header:
        raise ValueError("AMFI file has no 'Scheme Code' header; the format may have changed")
    return out
