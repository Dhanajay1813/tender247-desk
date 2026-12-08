"""Read Tender247 search-result LIST pages that you saved with Ctrl+S, one page at a time.

You page through Tender247 yourself in your own Chrome; on each list page press Ctrl+S.
The app picks the saved page up from Downloads, reads every tender/result card on it into the
`shortlist` table, counts how many match your Filter board, and notifies you to go to the next page.
The tool never opens Tender247 itself.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path

from lxml import html as lhtml

from common import buyer_type, clip, db, now, path, settings
from collector.importer import SAVED_URL

LIST_URL = re.compile(r"https://www\.tender247\.com/auth/(tender|result)/?(?:[?#]\S*)?$")
CARD_LINK = re.compile(r"/auth/(tender|result|ask-ai)/(\d+)/")
PREFIX = {"tender": "T", "ask-ai": "T", "result": "R"}
PAGE_EXT = {".html", ".htm"}


def list_url(file: Path) -> str | None:
    """The Tender247 list address a saved page came from, or None if it is not a saved list page."""
    m = SAVED_URL.search(file.read_text(encoding="utf-8", errors="ignore")[:3000])
    return m.group(1) if m and LIST_URL.match(m.group(1)) else None


def read_list(file: Path) -> list[dict]:
    """Every card on a saved list page: id, link, its text and buyer type."""
    tree = lhtml.fromstring(file.read_bytes())
    base = settings()["tender247"]["base_url"]
    links: dict[str, tuple[str, object]] = {}
    for a in tree.iter("a"):
        m = CARD_LINK.search(a.get("href") or "")
        if m:
            tid = PREFIX[m.group(1)] + m.group(2)
            links.setdefault(tid, (m.group(1), a))
    cards = []
    for tid, (kind, a) in links.items():
        # The card = the biggest block around this link that holds no other tender's link.
        box, up = a, a.getparent()
        while up is not None:
            ids = {PREFIX[m.group(1)] + m.group(2) for x in up.iter("a")
                   for m in [CARD_LINK.search(x.get("href") or "")] if m}
            if len(ids) > 1:
                break
            box, up = up, up.getparent()
        text = " ".join(box.text_content().split())
        stream = "results" if kind == "result" else "tenders"
        url = f"{base}/auth/{'result' if stream == 'results' else 'tender'}/{tid[1:]}/"
        cards.append({"tender_id": tid, "stream": stream, "url": url, "card_text": clip(text),
                      "buyer_type": buyer_type(text)})
    return cards


def notify(title: str, body: str) -> None:
    try:
        subprocess.run(["notify-send", "-a", "Tender247 Desk", "-u", "normal", title, body], timeout=5)
    except Exception:  # noqa: BLE001 - a missing notifier must never stop the work
        pass


def process_new(downloads: Path | None = None) -> list[dict]:
    """Read every newly saved list page in Downloads, add target cards to the shortlist, move the page away.
    Returns one summary per page read."""
    p = settings().get("pickup") or {}
    downloads = downloads or Path(p.get("downloads_dir", "~/Downloads")).expanduser()
    cutoff = time.time() - float(p.get("max_age_hours", 12)) * 3600
    done_dir = path("import_dir") / "_lists"
    done_dir.mkdir(parents=True, exist_ok=True)
    pages = sorted((f for f in downloads.iterdir() if f.is_file() and f.suffix.lower() in PAGE_EXT
                    and f.stat().st_mtime >= cutoff and list_url(f)), key=lambda f: f.stat().st_mtime)
    out = []
    con = db()
    for f in pages:
        cards = read_list(f)
        import pandas as pd
        from dashboard.filters import apply_cards
        targets = apply_cards(pd.DataFrame(cards)) if cards else []
        added = 0
        stamp = now()
        for c in cards:
            if con.execute("SELECT 1 FROM shortlist WHERE tender_id=?", (c["tender_id"],)).fetchone():
                continue
            con.execute("INSERT INTO shortlist(tender_id,stream,url,card_text,buyer_type,list_file,seen_at) "
                        "VALUES (?,?,?,?,?,?,?)", (c["tender_id"], c["stream"], c["url"], c["card_text"],
                                                   c["buyer_type"], f.name, stamp))
            added += 1
        con.commit()
        dest = done_dir / f"{time.strftime('%Y%m%d-%H%M%S')}_{f.name}"
        shutil.move(str(f), dest)
        assets = f.with_name(f.stem + "_files")
        if assets.is_dir():
            shutil.rmtree(assets)
        out.append({"file": f.name, "cards": len(cards), "targets": len(targets), "new": added})
    con.close()
    return out


def summary_line(r: dict) -> str:
    if r["cards"] == 0:
        return f"{r['file']}: no tenders found on this page - was it a Tender247 results/tenders list?"
    return f"{r['cards']} tenders on the page, {r['targets']} match your filters ({r['new']} new to the list)."
