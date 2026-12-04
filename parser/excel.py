"""Find bid rows inside a downloaded Excel/CSV, using config/field_map.yaml."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from common import load_yaml, norm

WIN_WORDS = ("win", "winner", "awarded", "successful", "l1", "selected")


def _read_sheets(file: Path) -> dict[str, pd.DataFrame]:
    ext = file.suffix.lower()
    if ext == ".csv":
        return {"csv": pd.read_csv(file, header=None, dtype=str)}
    if ext in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(file, sheet_name=None, header=None, dtype=str)
    return {}


def _find_header(df: pd.DataFrame, fields: dict, scan: int) -> tuple[int, dict] | None:
    """Return (header_row_index, {field: column_index}) or None."""
    for r in range(min(scan, len(df))):
        cells = [norm(c) for c in df.iloc[r].tolist()]
        found = {}
        for field, aliases in fields.items():
            al = [norm(a) for a in aliases]
            for ci, cell in enumerate(cells):
                if cell and cell in al and ci not in found.values():
                    found[field] = ci
                    break
        if found:
            return r, found
    return None


def to_number(v) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    m = re.search(r"-?\d[\d,]*(?:\.\d+)?", str(v))
    return float(m.group().replace(",", "")) if m else None


def to_rank(v) -> int | None:
    m = re.search(r"\d+", str(v or ""))
    return int(m.group()) if m else None


def extract_bids(file: Path) -> list[dict]:
    cfg = load_yaml("field_map.yaml")
    fields = cfg["bid_fields"]
    required = cfg.get("required", ["bidder"])
    scan = cfg.get("header_scan_rows", 30)
    rows: list[dict] = []
    for sheet, df in _read_sheets(file).items():
        hit = _find_header(df, fields, scan)
        if not hit:
            continue
        hdr, cols = hit
        if not all(f in cols for f in required):
            continue
        for _, r in df.iloc[hdr + 1:].iterrows():
            bidder = r.iloc[cols["bidder"]]
            if bidder is None or (isinstance(bidder, float) and pd.isna(bidder)) or not str(bidder).strip():
                continue
            rank = to_rank(r.iloc[cols["rank"]]) if "rank" in cols else None
            status = str(r.iloc[cols["status"]]).strip() if "status" in cols and pd.notna(r.iloc[cols["status"]]) else None
            is_winner = rank == 1 or (status is not None and any(w in norm(status).split() for w in WIN_WORDS))
            rows.append({
                "bidder": " ".join(str(bidder).split()),
                "price": to_number(r.iloc[cols["price"]]) if "price" in cols else None,
                "rank": rank,
                "status": status,
                "is_winner": int(bool(is_winner)),
                "source_file": f"{file.name}:{sheet}",
            })
    return rows
