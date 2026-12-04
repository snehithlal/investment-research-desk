"""Historical NAVs from https://api.mfapi.in (free, unofficial, built on AMFI data)."""

from __future__ import annotations

from datetime import datetime
from typing import List, Tuple

URL = "https://api.mfapi.in/mf/{code}"


def parse_history(payload: dict) -> List[Tuple[str, float]]:
    out = []
    for row in payload.get("data") or []:
        try:
            day = datetime.strptime(row["date"], "%d-%m-%Y").date().isoformat()
            nav = float(row["nav"])
        except (KeyError, ValueError, TypeError):
            continue
        if nav > 0:
            out.append((day, nav))
    return sorted(out)
