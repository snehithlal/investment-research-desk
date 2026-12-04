"""AMFI daily NAV file: https://portal.amfiindia.com/spages/NAVAll.txt (semicolon separated)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Dict, List

CATEGORY = re.compile(r"^(?P<kind>.*?)\s*Schemes?\s*\((?P<category>.+)\)$", re.IGNORECASE)

URL = "https://portal.amfiindia.com/spages/NAVAll.txt"


def parse_navall(text: str) -> List[Dict]:
    header: List[str] = []
    out = []
    category = fund_house = kind = ""
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(";")]
        if not header:
            if parts[0].lower() == "scheme code":
                header = [p.lower() for p in parts]
            continue
        if len(parts) != len(header) or not parts[0].isdigit():
            heading = line.strip()
            found = CATEGORY.match(heading)
            if found:
                kind, category = found.group("kind").strip(), found.group("category").strip()
            elif heading and ";" not in heading:
                fund_house = heading
            continue
        row = dict(zip(header, parts))
        try:
            nav = float(row["net asset value"])
            day = datetime.strptime(row["date"], "%d-%b-%Y").date().isoformat()
        except (ValueError, KeyError):
            continue
        isins = [v for k, v in row.items() if k.startswith("isin") and v and v != "-"]
        name = " ".join(x for x in (row.get("scheme name"), row.get("plan"), row.get("option")) if x)
        out.append({"scheme_code": parts[0], "isins": isins, "name": name, "nav": nav, "date": day,
                    "plan": row.get("plan", ""), "option": row.get("option", ""),
                    "base_name": row.get("scheme name", ""), "category": category,
                    "fund_house": fund_house, "open_ended": kind.lower().startswith("open")})
    if not header:
        raise ValueError("AMFI file has no 'Scheme Code' header; the format may have changed")
    return out


def plan_status(scheme: Dict) -> str:
    """'direct_growth', 'unstated' (AMFI does not say) or 'other'.

    Plan and Option are read from their own columns when filled, so a fund with
    "Growth" in its name does not make its payout option look like the growth one.
    Some houses call the growth option "Cumulative".
    """
    plan, option = scheme["plan"].lower(), scheme["option"].lower()
    name = scheme["base_name"].lower()
    if any("unclaimed" in text for text in (plan, option, name)):
        return "other"
    if plan or option:
        direct = "direct" in (plan or name)
        text = option or "%s %s" % (plan, name)
        if not direct or "idcw" in text:
            return "other"
        if "growth" in text or option.startswith("cumulative"):
            return "direct_growth"
        # A direct plan with no option and no reinvestment ISIN is probably growth, but AMFI does not say.
        return "unstated" if not option and len(scheme["isins"]) == 1 else "other"
    if "regular" in name or "idcw" in name:
        return "other"
    if "direct" in name and "growth" in name:
        return "direct_growth"
    return "unstated" if len(scheme["isins"]) == 1 else "other"
