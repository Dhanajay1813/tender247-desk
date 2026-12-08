"""Read bidders from GeM result PDFs that come in a tender's documents ZIP.

Two kinds are read (both have real text, so no OCR is needed and it is quick):
  - "List of Sellers Qualified Financially": seller, total price, rank (L1, L2, ...)
  - "List of Sellers Participated": seller and status (Qualified / Disqualified)
read_pdf() returns rows in the same shape as parser.excel.extract_bids(), so they go into `bids` the same way.
"""
from __future__ import annotations

import re
from pathlib import Path

from common import norm
from parser.excel import to_number

FINANCIAL = "list of sellers qualified financially"
PARTICIPATED = "list of sellers participated"
NAME_END = ("make :", "item categories", "model :", "title :", "(", "-")
STATUS = re.compile(r"(?:^|\s)(qualified|disqualified|not qualified|rejected|not evaluated|evaluated|accepted)$", re.I)
DATE = re.compile(r"^\d{2}-\d{2}-\d{4}")
PRICE = re.compile(r"^[`₹]?\s*(\d[\d,]*\.\d+)$")
RANK = re.compile(r"^[LH](\d+)$")
TAGS = re.compile(r"\s*\((?:MSE|MII|MSE\s*,\s*MII|MII\s*,\s*MSE)\)\s*$", re.I)


def _lines(file: Path) -> list[str]:
    import fitz  # PyMuPDF
    with fitz.open(file) as doc:
        text = "\n".join(p.get_text() for p in doc)
    out = []
    for ln in text.splitlines():
        # GeM ends a seller name with a run of (non-breaking) spaces: mark that end with "|".
        head, *rest = re.split(r"[\xa0 ]{3,}|\xa0+", ln, maxsplit=1)
        out.append(head.rstrip() + ("|" if rest else ""))
        if rest and rest[0].strip():
            out.append(rest[0].strip())               # text after the name on the same line = next field
    return out


def _entries(lines: list[str], last_header: str) -> list[list[str]]:
    """Split the lines after the table header into one block per seller (blocks start with 1, 2, 3, ...)."""
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip().lower() == last_header) + 1
    except StopIteration:
        return []
    blocks: list[list[str]] = []
    for ln in lines[start:]:
        s = ln.strip().rstrip("|").strip()
        if s.isdigit() and int(s) == len(blocks) + 1:
            blocks.append([])
        elif blocks and s:
            blocks[-1].append(ln.strip())
    return blocks


def _name(block: list[str]) -> tuple[str, int]:
    """The seller name (it can run over several lines) and where it ends."""
    parts = []
    for i, ln in enumerate(block):
        low = ln.lower()
        if parts and (low.startswith(NAME_END) or PRICE.match(ln) or ln == "`" or DATE.match(ln)):
            return _clean(parts), i
        parts.append(ln.rstrip("|"))
        if ln.endswith("|"):                      # GeM ends the name with non-breaking spaces
            return _clean(parts), i + 1
    return _clean(parts), len(block)


def _clean(parts: list[str]) -> str:
    return TAGS.sub("", " ".join(" ".join(parts).split())).strip()


def read_pdf(file: Path) -> list[dict]:
    """Bid rows from a GeM financial-result or participants PDF; [] for any other PDF."""
    try:
        lines = _lines(file)
    except Exception:  # noqa: BLE001 - a broken PDF must not stop the run
        return []
    head = " ".join(ln.lower() for ln in lines[:12])
    rows = []
    if FINANCIAL in head:
        for block in _entries(lines, "rank"):
            name, i = _name(block)
            rest = [ln.rstrip("|").strip() for ln in block[i:]]
            joined = " ".join(rest)
            price = next((to_number(m.group(1)) for ln in rest for m in [PRICE.match(ln)] if m), None)
            if price is None:
                m = re.search(r"`\s*(\d[\d,]*\.\d+)", joined)
                price = to_number(m.group(1)) if m else None
            rank = next((int(m.group(1)) for ln in rest for m in [RANK.match(ln)] if m), None)
            rows.append(_row(name, price, rank, None, file))
    elif PARTICIPATED in head:
        for block in _entries(lines, "status"):
            name, i = _name(block)
            status = next((m.group(1).title() for ln in reversed(block[i:]) for m in [STATUS.search(ln.strip())] if m),
                          None)
            rows.append(_row(name, None, None, status, file))
    return [r for r in rows if r["bidder"]]


def _row(name: str, price, rank, status, file: Path) -> dict:
    return {"bidder": name, "price": price, "rank": rank, "status": status,
            "is_winner": int(rank == 1), "source_file": f"{file.name}:pdf"}


def merge(financial: list[dict], participated: list[dict]) -> list[dict]:
    """One row per seller: prices and ranks from the financial list, plus sellers only in the participants list."""
    have = {norm(r["bidder"]) for r in financial}
    status = {norm(r["bidder"]): r["status"] for r in participated}
    out = [{**r, "status": r["status"] or status.get(norm(r["bidder"]))} for r in financial]
    return out + [r for r in participated if norm(r["bidder"]) not in have]
