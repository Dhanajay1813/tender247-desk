"""Pick the useful fields out of a Tender247 list card's text: closing date, bid value, EMD, place and state.

A card reads like: "1|Bid Value:₹ 9.50 Lakh|EMD:₹ 19.00 K|10-12-2026 3 Days Left|T247 ID-106520078 ...
<title>Irrigation Department - Midnapore, West Bengal, IndiaBid / No Bid Decision...". Missing fields = None.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from parser.excel import to_number

CLOSING = re.compile(r"\b(\d{2})-(\d{2})-(\d{4})\b")
VALUE = re.compile(r"Bid Value\s*:\s*([^|]*)", re.I)
EMD = re.compile(r"EMD\s*:\s*([^|]*)", re.I)
PLACE = re.compile(r" - ([^,|]{2,40}), ([A-Za-z &.]{3,45}), India")


QTY = re.compile(r"\b(?:Qty|Quantity)\s*[:\-]\s*([\d,]+)", re.I)


def parse_card(text: str | None) -> dict:
    """{'closing_date': 'YYYY-MM-DD', 'value': ₹, 'emd': ₹, 'city': ..., 'state': ...} from a card's text."""
    t = text or ""
    out: dict = {"closing_date": None, "value": None, "emd": None, "city": None, "state": None, "qty": None}
    q = QTY.search(t := str(text or ""))
    if q:
        out["qty"] = int(q.group(1).replace(",", ""))
    m = CLOSING.search(t)
    if m:
        try:
            out["closing_date"] = date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    for key, rx in (("value", VALUE), ("emd", EMD)):
        m = rx.search(t)
        out[key] = to_number(m.group(1)) if m else None
    places = PLACE.findall(t)
    if places:
        out["city"], out["state"] = (s.strip() for s in places[-1])
    return out


def days_left(closing_date: str | None, today: date | None = None) -> int | None:
    """Days until the closing date (0 = closes today, negative = already closed)."""
    if not closing_date:
        return None
    try:
        d = datetime.fromisoformat(str(closing_date)[:10]).date()
    except ValueError:
        return None
    return (d - (today or date.today())).days
