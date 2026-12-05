"""File tenders/results saved by hand from Tender247 (used because Tender247's security check blocks the robot browser).

How to save, in your normal Chrome, for each tender or result:
  1. Open its page on Tender247 and press Ctrl+S -> "Webpage, Complete" -> save into
     data/import/<Category>/            (Category = a name under 'profiles' in config/settings.yaml)
  2. Click "Download All Documents" and move the ZIP into the same folder.
     Several tenders in one folder: the ZIP name must contain the tender number;
     otherwise give each tender its own sub-folder (data/import/<Category>/<anything>/).

Then:  python -m collector.importer      (then python -m parser.run, or press Refresh in the dashboard)

Filed items move to data/tenders/...; the saved page is kept as <..>_Page.html. Leftovers go to data/import/_done/.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from lxml import html as lhtml

from common import db, path, settings
from collector.run import STREAM_FOLDER, item_id, store_item

SAVED_URL = re.compile(r"saved from url=\(\d+\)(\S+?)\s*-->")
PAGE_EXT = {".html", ".htm"}
AUTO = "_auto"                  # import folder whose tenders are sorted by the Filter board (the app uses it)
NOT_MATCHING = "Not_matching"   # where tenders that fail the Filter board are kept
KEYWORD_FILE = "_keyword.txt"   # optional: the search word this tender was found with (written by the app)


def page_url(file: Path) -> str | None:
    """The Tender247 address a saved page came from (Chrome writes it at the top), or None if not a Tender247 page."""
    head = file.read_text(encoding="utf-8", errors="ignore")[:3000]
    m = SAVED_URL.search(head)
    if m and item_id(m.group(1)):
        return m.group(1)
    m = re.search(r"https://www\.tender247\.com/auth/(?:tender|result)/\d+/[^\s\"'<>]*", head)
    return m.group(0) if m else None


def stream_of(url: str) -> str | None:
    return "results" if "/auth/result/" in url else "tenders" if "/auth/tender/" in url else None


def _xp(sel: str | None) -> str | None:
    return sel[6:] if sel and sel.startswith("xpath:") else None


def _text(tree, sel: str | None) -> str | None:
    xp = _xp(sel)
    if not xp:
        return None
    for el in tree.xpath(xp):
        t = " ".join((el.text_content() if hasattr(el, "text_content") else str(el)).split()).lstrip(": ").strip()
        if t:
            return t
    return None


def _bid_rows(tree, sel: str | None) -> list[list[str]]:
    xp = _xp(sel)
    tables = tree.xpath(xp) if xp else []
    if not tables:
        return []
    rows = []
    for tr in tables[0].iter("tr"):
        cells = [" ".join(c.text_content().split()) for c in tr if c.tag in ("td", "th")]
        if any(cells):
            rows.append(cells)
    return rows


def read_page(file: Path, cfg: dict) -> dict:
    url = page_url(file)
    if not url:
        raise ValueError("not a saved Tender247 tender/result page")
    stream = stream_of(url)
    t = cfg["tender247"]
    s, sc = t["selectors"], t["streams"][stream]
    tree = lhtml.fromstring(file.read_bytes())
    site = next((a.get("href") for a in tree.xpath(_xp(s["website_link"])) if a.get("href")), None)
    return {
        "url": url, "stream": stream, "iid": item_id(url),
        "fields": {k: _text(tree, sel) for k, sel in sc.get("fields", {}).items()},
        "title": _text(tree, s["title"]), "buyer": _text(tree, s["buyer"]), "site": site,
        "bid_rows": _bid_rows(tree, sc.get("bids_table")),
    }


def _plan(folder: Path) -> list[tuple[Path, list[Path]]]:
    """Pair each saved page in `folder` with the other files (ZIPs etc.) that belong to it."""
    files = [f for f in folder.iterdir() if f.is_file() and not f.name.startswith(".") and f.name != KEYWORD_FILE]
    pages = [f for f in files if f.suffix.lower() in PAGE_EXT and page_url(f)]
    others = [f for f in files if f not in pages and f.suffix.lower() not in (".crdownload", ".part", ".tmp")]
    if len(pages) == 1:
        return [(pages[0], others)]
    plan = []
    for p in pages:
        iid = item_id(page_url(p))
        plan.append((p, [f for f in others if iid and iid in f.name]))
    claimed = {f for _, fs in plan for f in fs}
    for f in others:
        if f not in claimed:
            print(f"  ? {f.relative_to(path('import_dir'))}: can't tell which tender it belongs to "
                  "(put the tender number in its name, or one tender per folder) - left in place")
    return plan


def main() -> None:
    cfg = settings()
    root = path("import_dir")
    done = root / "_done"
    con = db()
    new = skipped = 0
    for cat_dir in sorted(p for p in root.iterdir() if p.is_dir() and p.name != "_done"):
        category = cat_dir.name
        if category != AUTO and category not in (cfg.get("profiles") or {}):
            print(f"! {category}: not a category in settings.yaml profiles ({', '.join(cfg['profiles'])}) - skipped")
            continue
        folders = [cat_dir] + sorted(p for p in cat_dir.rglob("*") if p.is_dir() and not p.name.endswith("_files"))
        for folder in folders:
            if any(part.endswith("_files") for part in folder.relative_to(cat_dir).parts):
                continue
            kw_file = folder / KEYWORD_FILE
            keyword = kw_file.read_text(encoding="utf-8").strip() or None if kw_file.exists() else None
            for page, files in _plan(folder):
                rel = page.relative_to(root)
                try:
                    info = read_page(page, cfg)
                    tid = cfg["tender247"]["streams"][info["stream"]]["id_prefix"] + info["iid"]
                    if con.execute("SELECT 1 FROM tenders WHERE tender_id=?", (tid,)).fetchone():
                        print(f"  = {rel}: {tid} already in the database - moved to _done")
                        skipped += 1
                        _park(done, folder, [page, *files])
                        continue
                    assets = page.with_name(page.stem + "_files")
                    sort_to = auto_category(info, cfg) if category == AUTO else category
                    summary = store_item(con, cfg, info["stream"], sort_to, info["iid"], info["url"],
                                         info["fields"], info["title"], info["buyer"], info["site"],
                                         info["bid_rows"], files, keyword=keyword,
                                         extra_docs=[{"path": page, "doc_type": "Page", "original_name": page.name}],
                                         by_state=category == AUTO)
                    if assets.is_dir():
                        _park(done, folder, [assets])
                    if kw_file.exists():
                        _park(done, folder, [kw_file])
                    if not info["bid_rows"] and info["stream"] == "results":
                        summary += "  (no bidder table found on the page)"
                    print(f"  + {sort_to}/{STREAM_FOLDER[info['stream']]}: {summary}")
                    new += 1
                except Exception as e:
                    print(f"  ! {rel}: {e}")
    con.close()
    print(f"Done. {new} filed, {skipped} already there.")


def auto_category(info: dict, cfg: dict) -> str:
    """Folder for one tender by the Filter board: its buyer group, "Unsorted" if it fits no group,
    or NOT_MATCHING if it fails the filters."""
    import pandas as pd
    from common import buyer_type, source_name
    from collector.run import _date_iso
    from dashboard.filters import apply_tenders
    from parser.excel import to_number
    f = info["fields"]
    group = buyer_type(info["buyer"], info["title"])
    row = pd.DataFrame([{"title": info["title"] or "", "buyer": info["buyer"] or "", "state": f.get("state"),
                         "source": source_name(info["site"], f.get("org_tender_id")), "value": to_number(f.get("value")),
                         "closing_date": _date_iso(f.get("closing_date"), info["url"]), "stream": info["stream"],
                         "buyer_type": group}])
    if apply_tenders(row).empty:
        return NOT_MATCHING
    return group if group != "Other" else "Unsorted"


def _park(done: Path, folder: Path, items: list[Path]) -> None:
    dest = done / folder.relative_to(path("import_dir"))
    dest.mkdir(parents=True, exist_ok=True)
    for it in items:
        if it.exists():
            shutil.move(str(it), dest / it.name)


if __name__ == "__main__":
    main()
