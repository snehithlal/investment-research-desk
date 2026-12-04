"""One name per fund category, and the six simple types My plan fills.

AMFI's file currently uses two sets of headings for the same categories (for example
"Equity Scheme - Flexi Cap Fund" and "Equity Schemes - Flexi Cap Fund"), so funds that
belong together would otherwise be compared separately.
"""

from __future__ import annotations

import re

_DEBT_ALIASES = {"banking and psu debt": "Banking and PSU", "short term": "Short Duration",
                 "ultra short term": "Ultra Short Duration", "medium term": "Medium Duration",
                 "medium to long term": "Medium to Long Duration", "long term": "Long Duration",
                 "dynamic term": "Dynamic Bond"}
_DEBT_INDEX = re.compile(r"gilt|sdl|bond|g-sec|gsec|g sec|ibx|debt|liquid")
_NOT_PURE_METAL = ("equity", "debt", "multi", "asset allocation")


def _trim(text: str) -> str:
    return re.sub(r"\s+funds?$", "", " ".join(text.split()), flags=re.IGNORECASE)


def canonical(raw: str, name: str) -> str:
    """Map an AMFI heading to one category name. Applying it twice changes nothing."""
    group, _, sub = raw.partition(" - ")
    g, label, n = group.lower(), " ".join(sub.split()), name.lower()
    low = label.lower()
    if g.startswith("equity scheme"):
        if "elss" in low:
            return "Equity - ELSS"
        if "sectoral" in low or "thematic" in low:
            return "Equity - Sectoral and thematic"
        return "Equity - " + _trim(label)
    if g.startswith("hybrid scheme"):
        if "balanced advantage" in low:
            return "Hybrid - Balanced Advantage"
        return "Hybrid - " + _trim(label)
    if g.startswith("debt scheme") or g.startswith("income/debt"):
        short = _trim(label).replace(" Debt", " debt")
        return "Debt - " + _DEBT_ALIASES.get(short.lower(), _trim(label))
    if g.startswith("index funds") or (g.startswith("other scheme") and low == "index funds"):
        if g.startswith("index funds"):
            kind = "Debt" if "debt" in low else "Hybrid" if "hybrid" in low else "Equity"
        else:
            kind = "Debt" if _DEBT_INDEX.search(n) else "Equity"
        return "Index - %s index funds" % kind
    if g.startswith("exchange traded") or (g.startswith("other scheme") and "etf" in low and "fof" not in low):
        if "overseas" in low:
            return "ETF - Overseas"
        kind = next((k for k in ("Gold", "Silver", "Debt", "Equity", "Hybrid") if k.lower() in low), "Other")
        return "ETF - " + kind
    if "overseas" in g or "overseas" in low:
        return "Fund of funds - Overseas"
    if g.startswith("fund of funds") or (g.startswith("other scheme") and "fof" in low):
        if not any(word in n for word in _NOT_PURE_METAL):
            if "gold" in n and "silver" not in n:
                return "Gold - Gold funds of funds"
            if "silver" in n and "gold" not in n:
                return "Silver - Silver funds of funds"
        return "Fund of funds - Domestic"
    if g.startswith("solution oriented") or g.startswith("children"):
        return "Solution - " + ("Retirement" if "retirement" in low else "Children")
    if g.startswith("life cycle fund"):
        return "Life cycle - " + label.replace("Life Cycle Fund with ", "")
    if not sub and raw in ("Income", "Growth", "Gilt"):
        return "Older schemes - " + raw
    return raw


# The parts new money can go into on the My plan screen. Their short labels are also the
# optional, multi-select types a person can tick.
SLOTS = (
    {"key": "nifty", "label": "Large cap", "about": "Nifty 50 index funds: the 50 biggest companies",
     "family": ('Equity - Large Cap',), "class": "equity_fund", "category": "Index - Equity index funds",
     "include": r"nifty ?50 (index|plan)|sbi nifty index fund", "exclude": r"equal|arbitrage|elss|tax saver"},
    {"key": "flexi", "label": "Flexi cap", "about": "The fund manager picks companies of any size",
     "family": ('Equity - Flexi Cap',), "class": "equity_fund", "category": "Equity - Flexi Cap"},
    {"key": "mid", "label": "Mid cap", "about": "Mid-size companies: bigger swings",
     "family": ('Equity - Mid Cap',), "class": "equity_fund", "category": "Equity - Mid Cap"},
    {"key": "small", "label": "Small cap", "about": "Small companies: the biggest swings",
     "family": ('Equity - Small Cap',), "class": "equity_fund", "category": "Equity - Small Cap"},
    {"key": "debt", "label": "Debt", "about": "Short duration debt funds: steadier, usually lower returns",
     "family": ('Debt - ',), "class": "debt_fund", "category": "Debt - Short Duration",
     "max_day_move": 1.0},  # a bigger one-day move in such a fund usually means a bond default or a recovery
    {"key": "gold", "label": "Gold", "about": "Gold funds of funds",
     "family": ('Gold - ',), "class": "metal_fund", "category": "Gold - Gold funds of funds"},
)


def in_slot(slot: dict, category: str, name: str) -> bool:
    if category != slot["category"]:
        return False
    low = name.lower()
    if "include" in slot and not re.search(slot["include"], low):
        return False
    return not ("exclude" in slot and re.search(slot["exclude"], low))


def in_family(slot: dict, category: str, name: str) -> bool:
    """Wider than the plan's own rule, for browsing: "Large cap" also finds active large cap funds."""
    return in_slot(slot, category, name) or category.startswith(slot["family"])


def known_parts(keys) -> list:
    """The given part keys that exist, in the plan's order."""
    wanted = set(keys or ())
    return [s["key"] for s in SLOTS if s["key"] in wanted]


def slot_of(category: str, name: str):
    return next((s for s in SLOTS if in_slot(s, category, name)), None)
