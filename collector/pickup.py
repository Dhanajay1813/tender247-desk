"""Pick up Tender247 pages and ZIPs that YOU saved in your own Chrome, and file them.

You browse Tender247 yourself (normal Chrome, your login). On a tender/result page you:
  1. press Ctrl+S, "Webpage, Complete" -> <title>.html (+ <title>_files/) lands in ~/Downloads  (enough)
  2. optional: click "Download All Documents" -> Tender_<id>.zip lands in ~/Downloads
Then the app (or `python -m collector.pickup <Category> [keyword]`) moves those files into
data/import/<Category>/<id>/ and runs the importer + parser. The tool never opens Tender247 itself.
"""
from __future__ import annotations

import re
import shutil
import sys
import time
from pathlib import Path

from common import path, settings
from collector.importer import KEYWORD_FILE, PAGE_EXT, page_url
from collector.run import item_id

ZIP_ID = re.compile(r"(\d{5,})")


def _cfg() -> dict:
    p = settings().get("pickup") or {}
    return {"downloads_dir": Path(p.get("downloads_dir", "~/Downloads")).expanduser(),
            "max_age_hours": float(p.get("max_age_hours", 12))}


def find_new(downloads: Path, max_age_hours: float) -> tuple[list[tuple[Path, str]], list[Path]]:
    """Tender247 pages (with their id) and archive files saved in the last `max_age_hours`."""
    cutoff = time.time() - max_age_hours * 3600
    pages, zips = [], []
    for f in downloads.iterdir():
        if not f.is_file() or f.stat().st_mtime < cutoff:
            continue
        ext = f.suffix.lower()
        if ext in PAGE_EXT:
            from collector.listpage import list_url   # a saved search LIST page is not a tender page
            if list_url(f):
                continue
            url = page_url(f)
            if url and item_id(url):
                pages.append((f, item_id(url)))
        elif ext == ".zip" and ZIP_ID.search(f.stem):
            zips.append(f)
    return pages, zips


def pickup(category: str, keyword: str | None = None) -> list[str]:
    """Move newly saved pages (+ their ZIP and _files folder) into data/import/<category>/<id>/."""
    c = _cfg()
    from collector.importer import AUTO
    if category != AUTO and category not in (settings().get("profiles") or {}):
        raise ValueError(f"Unknown category {category!r}")
    pages, zips = find_new(c["downloads_dir"], c["max_age_hours"])
    log: list[str] = []
    claimed: set[Path] = set()
    plan = []
    for page, iid in pages:
        mine = [z for z in zips if iid in ZIP_ID.findall(z.stem)]
        claimed.update(mine)
        plan.append([page, iid, mine])
    # One page whose ZIP name has a different number: pair it with the single leftover ZIP.
    left = [z for z in zips if z not in claimed]
    no_zip = [p for p in plan if not p[2]]
    if len(no_zip) == 1 and len(left) == 1:
        no_zip[0][2] = left
        left = []

    dest_root = path("import_dir") / category
    for page, iid, mine in plan:
        dest = dest_root / iid
        dest.mkdir(parents=True, exist_ok=True)
        moved = [page, *mine]
        assets = page.with_name(page.stem + "_files")
        if assets.is_dir():
            moved.append(assets)
        for f in moved:
            shutil.move(str(f), dest / f.name)
        if keyword:
            (dest / KEYWORD_FILE).write_text(keyword, encoding="utf-8")
        log.append(f"+ {iid}: page{' + ' + ', '.join(z.name for z in mine) if mine else ' (page only)'}")
    for z in left:
        log.append(f"? {z.name}: no saved page for it yet - press Ctrl+S on its Tender247 page, then pick up again")
    if not plan and not left:
        log.append(f"Nothing new in {c['downloads_dir']} (last {c['max_age_hours']:g} h).")
    return log


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m collector.pickup <Category> [keyword]")
    print("\n".join(pickup(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)))
