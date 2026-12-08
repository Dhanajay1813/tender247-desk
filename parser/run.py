"""Read bid sheets (Excel/CSV, incl. the *_Bidders.csv saved from result pages) for every tender not yet parsed.
If a tender has no bid sheet, its GeM result PDFs (financial result / participants) are read instead.

    python -m parser.run          # only new tenders
    python -m parser.run --all    # re-read everything
"""
from __future__ import annotations

import sys
from pathlib import Path

from common import ROOT, db, now
from parser.excel import extract_bids
from parser.gem_pdf import merge, read_pdf

SHEET_EXT = {".xlsx", ".xlsm", ".xls", ".csv"}


def parse_tender(con, tender_id: str, folder: Path) -> int:
    con.execute("DELETE FROM bids WHERE tender_id=?", (tender_id,))
    files = sorted(folder.iterdir()) if folder.exists() else []
    rows: list[dict] = []
    for f in files:
        if f.suffix.lower() not in SHEET_EXT:
            continue
        try:
            rows += extract_bids(f)
        except Exception as e:  # one bad file must not stop the run
            print(f"  ! could not read {f.name}: {e}")
    # GeM result PDFs: used when the sheets have no bidders, or only the winner (from the list card)
    if len(rows) <= 1:
        pdf_rows = _from_pdfs([f for f in files if f.suffix.lower() == ".pdf"])
        if len(pdf_rows) > len(rows):
            rows = pdf_rows
            con.execute("UPDATE tenders SET source='GeM' WHERE tender_id=? AND (source IS NULL OR source='Unknown')",
                        (tender_id,))
    for b in rows:
        con.execute(
            "INSERT INTO bids(tender_id,bidder,price,rank,status,is_winner,source_file) VALUES (?,?,?,?,?,?,?)",
            (tender_id, b["bidder"], b["price"], b["rank"], b["status"], b["is_winner"], b["source_file"]),
        )
    con.execute("UPDATE tenders SET parsed_at=? WHERE tender_id=?", (now(), tender_id))
    return len(rows)


def _from_pdfs(pdfs: list[Path]) -> list[dict]:
    """Bidders from GeM result PDFs: prices + ranks from the financial list, statuses from the participants list."""
    fin: list[dict] = []
    part: list[dict] = []
    for f in pdfs:
        got = read_pdf(f)
        (fin if any(r["rank"] for r in got) else part).extend(got)
    return merge(fin, part)


def main(all_: bool = False) -> None:
    con = db()
    q = "SELECT tender_id, folder FROM tenders" + ("" if all_ else " WHERE parsed_at IS NULL")
    rows = con.execute(q).fetchall()
    print(f"Parsing {len(rows)} tender(s)")
    for r in rows:
        n = parse_tender(con, r["tender_id"], ROOT / r["folder"])
        print(f"  {r['tender_id']}: {n} bid row(s)")
        con.commit()
    con.close()


if __name__ == "__main__":
    main("--all" in sys.argv)
