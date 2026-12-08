"""Files what the "T247 Run" Chrome extension saves, and shows bidders by state.

You press Start on the Tender247 Results list; the extension (extension/ folder) saves one
T247_run_<time>_p<N>.json per page into Downloads: every result card on that page, plus the
LIST OF BIDDERS table of each result that matched your keywords. The Desk app's Watch calls
process_new(): every card goes to the shortlist, every matched result with bidders is filed as a
result (sorted by your Filter board, bidders read into the database). The extension's settings file
(runner_config.json: your keywords + pacing from settings.yaml) is written by write_config().
"""
from __future__ import annotations

import json
from urllib.parse import unquote
import shutil
import time
from pathlib import Path

from common import (ABROAD_RE, PARTS_RE, ROOT, buyer_type, clip, db, filters, found_words, has_word, lab_words,
                    matched_words, now, path, settings)

RUN_GLOB = "T247_run_*.json"
EXTENSION_DIR = ROOT / "extension"


def write_config(folder: Path | None = None) -> Path:
    """Write the extension's settings: your Filter board keywords and the pacing in settings.yaml -> runner."""
    s = settings()
    f = filters()
    cfg = {**(s.get("runner") or {}), "keywords": [str(w) for w in f["keywords"] if str(w).strip()],
           "weak_keywords": [str(w) for w in f["weak_keywords"] or [] if str(w).strip()],
           "lab_words": [str(w) for w in lab_words(f)],
           "skip_parts": bool(f.get("skip_parts", True)), "parts_re": PARTS_RE.pattern,
           "only_india": bool(f.get("only_india", True)), "abroad_re": ABROAD_RE.pattern,
           "exclude": [str(w) for w in f["exclude"] if str(w).strip()],
           "stop_signals": (s.get("collector") or {}).get("stop_signals") or [],
           # "Show only tenders from my buyer groups" on: open bidders only when a buyer-group word is in the card
           "buyer_words": [str(w) for ws in (f["buyer_groups"] or {}).values() for w in ws or []]
           if f["only_buyer_groups"] else [],
           "done_ids": _filed_ids(),
           "seen_ids": _seen_ids(),                      # results already read: those pages are skipped quickly
           "caught_up": _caught_up_file().exists()}      # whole list covered once: daily runs stop at old results                     # results already filed: their bidders are not opened again
    out = (folder or EXTENSION_DIR) / "runner_config.json"
    out.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return out


INCOMPLETE_SQL = """SELECT t.tender_id FROM tenders t WHERE t.stream='results' AND t.category!='Not_matching'
    AND COALESCE(t.stage,'') NOT LIKE 'AOC%' AND (SELECT COUNT(*) FROM bids b WHERE b.tender_id=t.tender_id) <= 1"""


def incomplete_ids(con=None) -> set[str]:
    """Filed results still without a real bidder list (only the winner or nothing, not yet at AOC stage).
    T247 Run opens them again when it meets them, so the bidders are added once Tender247 has them."""
    own = con is None
    con = con or db()
    ids = {r[0] for r in con.execute(INCOMPLETE_SQL)}
    if own:
        con.close()
    return ids


def _filed_ids() -> list[str]:
    """Result numbers already in the database (without the R), so T247 Run skips them (not incomplete ones)."""
    con = db()
    rows = con.execute("SELECT tender_id FROM tenders WHERE stream='results'").fetchall()
    skip = incomplete_ids(con)
    con.close()
    return [r["tender_id"][1:] for r in rows if r["tender_id"] not in skip]


def _seen_ids() -> list[str]:
    """Result numbers already read from list pages (without the R); incomplete results are not counted as read."""
    con = db()
    rows = con.execute("SELECT tender_id FROM shortlist WHERE stream='results'").fetchall()
    skip = incomplete_ids(con)
    con.close()
    return [r["tender_id"][1:] for r in rows if r["tender_id"] not in skip]


def _update_result(con, tid: str, old, card: dict, table: dict) -> str | None:
    """A result filed before is met again: if Tender247 now lists more bidders, add them (new Bidders file)."""
    import csv

    from parser.run import parse_tender
    have = con.execute("SELECT COUNT(*) FROM bids WHERE tender_id=?", (tid,)).fetchone()[0]
    rows = _bid_rows(table) if table.get("rows") else []
    con.execute("UPDATE tenders SET stage=COALESCE(?, stage) WHERE tender_id=?", (card.get("stage") or None, tid))
    if len(rows) - 1 <= have:
        con.commit()
        return None
    folder = ROOT / old["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("*_Winner.csv"):     # the winner-only file is replaced by the full list
        f.rename(f.with_suffix(".csv.old"))
    bfile = folder / f"{old['category']}_{old['source'] or 'Unknown'}_{tid}_Bidders.csv"
    with open(bfile, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    n = parse_tender(con, tid, folder)
    con.commit()
    return f"{tid}: updated, now {n} bidders"


def _caught_up_file() -> Path:
    return path("db").parent / ".results_caught_up"


def _downloads() -> tuple[Path, float]:
    p = settings().get("pickup") or {}
    return (Path(p.get("downloads_dir", "~/Downloads")).expanduser(),
            time.time() - float(p.get("max_age_hours", 12)) * 3600)


def _bid_rows(table: dict) -> list[list[str]]:
    """The bidder table as rows (header first), the same shape a result page's table is saved in."""
    head = [h for h in table.get("head") or [] if h]
    return [head] + [[unquote(str(r.get(h, ""))) for h in head] for r in table.get("rows") or []] if head else []


def _place(card: dict) -> str | None:
    """'City, State' from the card; if the card shows no state there, the state named in the title/text."""
    place = (card.get("place") or "").strip()
    if "," in place and not place.endswith("..."):
        return place
    from dashboard.filters import STATES
    text = f"{card.get('title') or ''} {card.get('text') or ''}"
    return next((s for s in STATES if has_word(text, [s])), None)


def _winner_rows(card: dict) -> list[list[str]]:
    """When Tender247's bidder list is empty: at least the winner and contract value shown on the card."""
    if not (card.get("winner") or "").strip():
        return []
    return [["COMPANY NAME", "RATES", "RANK"], [card["winner"].strip(), card.get("contract_value") or "", "L1"]]


def _file_result(con, cfg: dict, card: dict, table: dict) -> str | None:
    """File one matched result with its bidders. None if it is already in the database."""
    from collector.importer import auto_category
    from collector.run import store_item
    from parser.run import parse_tender
    iid = str(card["result_id"])
    tid = cfg["tender247"]["streams"]["results"]["id_prefix"] + iid
    old = con.execute("SELECT folder, category, source FROM tenders WHERE tender_id=?", (tid,)).fetchone()
    if old:
        return _update_result(con, tid, old, card, table)
    fields = {"state": _place(card), "stage": card.get("stage") or None,
              "value": card.get("contract_value") or card.get("estimated_value") or None}
    info = {"stream": "results", "iid": iid, "url": card["url"], "fields": fields, "title": card.get("title"),
            "buyer": card.get("buyer"), "site": None}
    words = found_words(card.get("title") or card.get("text"))
    store_item(con, cfg, "results", auto_category(info, cfg), iid, card["url"], fields, card.get("title"),
               card.get("buyer"), None, _bid_rows(table) if table.get("rows") else _winner_rows(card), [],
               keyword=", ".join(words) or None, by_state=True)
    folder = con.execute("SELECT folder FROM tenders WHERE tender_id=?", (tid,)).fetchone()["folder"]
    n = parse_tender(con, tid, ROOT / folder)
    con.commit()
    return f"{tid}: {n} bidders"


def _passes(card: dict) -> bool:
    """True if a result card passes your Filter board (the extension checks too; this is the safety net)."""
    import pandas as pd
    from dashboard.filters import apply_cards
    text = card.get("text") or f"{card.get('title') or ''} {card.get('buyer') or ''}"
    df = pd.DataFrame([{"card_text": text, "stream": "results", "buyer_type": buyer_type(card.get("buyer"), text)}])
    return not apply_cards(df).empty


def process_new(downloads: Path | None = None) -> list[dict]:
    """File every page the extension saved in Downloads; move each file to data/import/_runs/."""
    dl, cutoff = _downloads()
    dl = downloads or dl
    done = path("import_dir") / "_runs"
    done.mkdir(parents=True, exist_ok=True)
    cfg = settings()
    out = []
    files = sorted((f for f in dl.glob(RUN_GLOB) if f.stat().st_mtime >= cutoff), key=lambda f: f.stat().st_mtime)
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue                                   # still being written: next round
        con = db()
        new = 0
        filed: list[str] = []
        for card in data.get("cards") or []:
            tid = "R" + str(card.get("result_id"))
            if not con.execute("SELECT 1 FROM shortlist WHERE tender_id=?", (tid,)).fetchone():
                con.execute("INSERT INTO shortlist(tender_id,stream,url,card_text,buyer_type,list_file,seen_at) "
                            "VALUES (?,?,?,?,?,?,?)", (tid, "results", card.get("url"), clip(card.get("text", "")),
                                                       buyer_type(card.get("buyer"), card.get("title")), f.name,
                                                       now()))
                new += 1
            table = (data.get("bidders") or {}).get(str(card.get("result_id")))
            if table and _passes(card):
                line = _file_result(con, cfg, card, table)
                if line:
                    filed.append(line)
        con.commit()
        con.close()
        if data.get("end"):
            _caught_up_file().write_text(now(), encoding="utf-8")  # a run reached the end of the Results list
        shutil.move(str(f), done / f.name)
        write_config()                                 # next run skips what was just filed
        out.append({"file": f.name, "page": data.get("page"), "cards": len(data.get("cards") or []),
                    "lists": len(data.get("bidders") or {}), "new": new, "filed": filed})
    return out


def summary_line(r: dict) -> str:
    return (f"T247 Run page {r['page']}: {r['cards']} results read, {r['lists']} bidder lists, "
            f"{len(r['filed'])} newly filed.")


def bidders_by_state(con=None):
    """One row per bidder per result: state, bidder, tender name, result, buyer, value, their rate, rank, won."""
    import pandas as pd
    own = con is None
    con = con or db()
    df = pd.read_sql(
        "SELECT t.state AS State, b.bidder AS Bidder, t.title AS Tender, t.tender_id AS Result, t.buyer AS Buyer, "
        "t.value AS Value, b.price AS Rate, b.rank AS Rank, CASE WHEN b.is_winner=1 THEN 'Won' ELSE '' END AS Won, "
        "t.keyword AS Keyword, t.stage AS Stage, t.url AS Link "
        "FROM bids b JOIN tenders t ON t.tender_id=b.tender_id WHERE t.stream='results' "
        "ORDER BY t.state, b.bidder, t.tender_id", con)
    if own:
        con.close()
    return df
