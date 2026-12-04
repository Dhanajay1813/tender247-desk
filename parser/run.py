"""Read bid sheets (Excel/CSV, incl. the *_Bidders.csv saved from result pages) for every tender not yet parsed.

    python -m parser.run          # only new tenders
    python -m parser.run --all    # re-read everything
"""
from __future__ import annotations

import sys
from pathlib import Path

from common import ROOT, db, now
from parser.excel import extract_bids

SHEET_EXT = {".xlsx", ".xlsm", ".xls", ".csv"}


def parse_tender(con, tender_id: str, folder: Path) -> int:
    con.execute("DELETE FROM bids WHERE tender_id=?", (tender_id,))
    count = 0
    for f in sorted(folder.iterdir()) if folder.exists() else []:
        if f.suffix.lower() not in SHEET_EXT:
            continue
        try:
            bids = extract_bids(f)
        except Exception as e:  # one bad file must not stop the run
            print(f"  ! could not read {f.name}: {e}")
            continue
        for b in bids:
            con.execute(
                "INSERT INTO bids(tender_id,bidder,price,rank,status,is_winner,source_file) VALUES (?,?,?,?,?,?,?)",
                (tender_id, b["bidder"], b["price"], b["rank"], b["status"], b["is_winner"], b["source_file"]),
            )
        count += len(bids)
    con.execute("UPDATE tenders SET parsed_at=? WHERE tender_id=?", (now(), tender_id))
    return count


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
