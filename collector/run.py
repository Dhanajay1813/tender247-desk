"""Log into Tender247 and save new tenders and results, per Profile Query (category).

    python -m collector.run                                  # both parts, every category
    python -m collector.run --stream results --category Drone_UAV --limit 2
    python -m collector.run --keyword "UAV" --limit 3        # also narrow the list by a word

Parts ("streams"):  tenders = Tender > Indian (new tenders)   results = Result > Indian (bidders/ranks)
Saves into data/tenders/<Category>/<Tenders|Results>/<Year>/<Source>_<ID>/ with files named
<Category>_<Source>_<ID>_<Type>.<ext> (BOQ, TechSpec, TenderDoc, Corrigendum, Bidders, Other).

Needs: config/.env (login) and config/settings.yaml.
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

from dotenv import load_dotenv

from common import CONFIG, ROOT, db, now, path, safe_name, settings, source_name
from collector.docs import file_documents
from parser.excel import to_number

STREAM_FOLDER = {"tenders": "Tenders", "results": "Results"}


class SetupError(RuntimeError):
    pass


# ---- small Selenium helpers ------------------------------------------------
def _by(sel: str):
    from selenium.webdriver.common.by import By
    return (By.XPATH, sel[6:]) if sel.startswith("xpath:") else (By.CSS_SELECTOR, sel)


def _find(d, sel, many=False):
    by, s = _by(sel)
    return d.find_elements(by, s) if many else d.find_element(by, s)


def _text(d, sel) -> str | None:
    if not sel or sel == "TODO":
        return None
    for el in _find(d, sel, many=True):
        t = " ".join((el.get_attribute("textContent") or "").split()).lstrip(": ").strip()
        if t:
            return t
    return None


def _click(d, el) -> None:
    """JavaScript click: the site's chat widget often covers buttons."""
    d.execute_script("arguments[0].click()", el)


def _pause(cfg):
    lo, hi = cfg["collector"]["wait_between_tenders_sec"]
    time.sleep(random.uniform(lo, hi))


# ---- setup -------------------------------------------------------------------
def _check_setup(cfg: dict) -> None:
    t = cfg["tender247"]
    missing = [k for k, v in t["selectors"].items() if v == "TODO"]
    missing += [k for k in ("login_url",) if t.get(k) in (None, "TODO")]
    if missing:
        raise SetupError("Fill these in config/settings.yaml first: " + ", ".join(missing))
    if not cfg.get("profiles"):
        raise SetupError("Add at least one category under 'profiles' in config/settings.yaml")
    load_dotenv(CONFIG / ".env")
    if not os.getenv("TENDER247_USER") or not os.getenv("TENDER247_PASSWORD"):
        raise SetupError("Put TENDER247_USER and TENDER247_PASSWORD in config/.env (see config/.env.example)")


def _driver(cfg: dict):
    from selenium import webdriver

    inbox = str(path("inbox_dir").resolve())
    opts = webdriver.ChromeOptions()
    if cfg["collector"]["headless"]:
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1400,1000")
    # Own Chrome profile: remembers the passed security check and the login between runs.
    opts.add_argument(f"--user-data-dir={(path('data_dir') / 'chrome_profile').resolve()}")
    opts.add_experimental_option("prefs", {
        "download.default_directory": inbox,
        "download.prompt_for_download": False,
        "plugins.always_open_pdf_externally": True,
    })
    d = webdriver.Chrome(options=opts)
    d.execute_cdp_cmd("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": inbox})
    return d


# ---- site steps ----------------------------------------------------------------
def _security_check(d) -> bool:
    return "just a moment" in d.title.lower() or "security verification" in d.page_source.lower()


def _logged_in(d, cfg) -> bool:
    return cfg["tender247"].get("after_login_url_contains", "/auth/") in d.current_url


def login(d, cfg, wait_minutes: int = 5) -> None:
    """Open Tender247 and log in. If the Cloudflare security check appears, a person must pass it
    in the Chrome window (the tool never tries to get round it); the tool then fills in the login."""
    t = cfg["tender247"]
    s = t["selectors"]
    d.get(t["login_url"])
    time.sleep(4)
    end = time.time() + wait_minutes * 60
    if _security_check(d):
        print(">>> Tender247 security check: please pass it in the Chrome window (tick the box if shown).")
        print(f"    Waiting up to {wait_minutes} min ...")
        while _security_check(d):
            if time.time() > end:
                raise RuntimeError("Security check was not passed in time")
            time.sleep(2)
        time.sleep(3)
    d.get(t["base_url"] + "/auth/tender")       # already logged in from an earlier run?
    time.sleep(5)
    if _logged_in(d, cfg) and not _security_check(d):
        print("Already logged in.")
        return
    d.get(t["login_url"])
    time.sleep(4)
    try:
        if s.get("login_open"):
            btn = [b for b in _find(d, s["login_open"], many=True) if b.size["width"]]
            if btn:
                _click(d, btn[0])
                time.sleep(2)
        _find(d, s["login_user"]).send_keys(os.environ["TENDER247_USER"].strip())
        _find(d, s["login_password"]).send_keys(os.environ["TENDER247_PASSWORD"].strip())
        _click(d, _find(d, s["login_submit"]))
    except Exception:
        print(">>> Could not fill the login automatically: please log in in the Chrome window.")
    while time.time() < end:
        time.sleep(2)
        if _logged_in(d, cfg) and not _security_check(d):
            print("Logged in.")
            return
    raise RuntimeError("Login did not finish - check the login in config/.env")


def select_profile(d, cfg, match: str) -> None:
    """Tick the Profile Query whose label contains `match` (Tender247 keeps one ticked at a time)."""
    from selenium.webdriver.common.keys import Keys
    s = cfg["tender247"]["selectors"]
    _click(d, _find(d, s["profile_query_button"]))
    time.sleep(3)
    labels = _find(d, s["profile_query_label"], many=True)
    boxes = _find(d, s["profile_query_checkbox"], many=True)
    for box, label in zip(boxes, labels):
        if match.lower() in (label.get_attribute("textContent") or "").lower():
            if box.get_attribute("aria-checked") != "true":
                _click(d, box)
                time.sleep(6)            # list reloads and the pop-up closes
            break
    else:
        d.find_element("tag name", "body").send_keys(Keys.ESCAPE)
        raise RuntimeError(f"No Profile Query contains '{match}'")
    if _find(d, "[role=dialog]", many=True):
        d.find_element("tag name", "body").send_keys(Keys.ESCAPE)
        time.sleep(1)


def open_list(d, cfg, stream: str, profile_match: str, keyword: str | None) -> None:
    from selenium.webdriver.common.keys import Keys
    sc = cfg["tender247"]["streams"][stream]
    d.get(sc["list_url"])
    time.sleep(7)
    select_profile(d, cfg, profile_match)
    if sc.get("view_tab"):
        _click(d, _find(d, sc["view_tab"]))
        time.sleep(6)
    if keyword:
        boxes = [b for b in _find(d, sc["search_box"], many=True) if b.is_displayed()]
        if not boxes and sc.get("filters_toggle"):
            _click(d, _find(d, sc["filters_toggle"]))
            time.sleep(2)
            boxes = [b for b in _find(d, sc["search_box"], many=True) if b.is_displayed()]
        box = boxes[0]
        box.send_keys(Keys.CONTROL, "a")
        box.send_keys(Keys.BACKSPACE)
        box.send_keys(keyword)
        _click(d, _find(d, sc["search_submit"]))
        time.sleep(7)


def item_id(url: str) -> str | None:
    m = re.search(r"/auth/(?:tender|result|ask-ai)/(\d+)/", url)
    return m.group(1) if m else None


def new_links(d, cfg, con, stream: str, limit: int) -> list[str]:
    """Links on the list that are not yet in the database, scrolling for more, up to `limit`."""
    sc = cfg["tender247"]["streams"][stream]
    base = cfg["tender247"]["base_url"]
    rewrite = sc.get("link_rewrite")
    seen: set[str] = set()
    fresh: list[str] = []
    for _ in range(cfg["collector"]["max_scrolls"]):
        before = len(seen)
        for a in _find(d, sc["result_link"], many=True):
            href = urljoin(base, a.get_attribute("href") or "")
            if rewrite:
                href = href.replace(*rewrite)
            iid = item_id(href)
            if not iid or iid in seen:
                continue
            seen.add(iid)
            if not con.execute("SELECT 1 FROM tenders WHERE tender_id=?", (sc["id_prefix"] + iid,)).fetchone():
                fresh.append(href)
        if len(fresh) >= limit or len(seen) == before:
            break
        d.execute_script("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(4)
    return fresh[:limit]


def _date_iso(text: str | None, url: str) -> str | None:
    for candidate, fmt in ((text, "%d %b %Y"), (parse_qs(urlparse(url).query).get("tesd", [""])[0], "%d-%m-%Y")):
        try:
            return datetime.strptime((candidate or "").strip().title(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _wait_download(inbox: Path, timeout: int) -> list[Path]:
    end = time.time() + timeout
    while time.time() < end:
        files = list(inbox.iterdir())
        if files and not any(p.suffix in (".crdownload", ".tmp", ".part") for p in files):
            time.sleep(1)
            return list(inbox.iterdir())
        time.sleep(1)
    print("    ! download did not finish in time")
    return [p for p in inbox.iterdir() if p.suffix not in (".crdownload", ".tmp", ".part")]


def _bid_rows(d, sel: str) -> list[list[str]]:
    tables = _find(d, sel, many=True)
    if not tables:
        return []
    rows = []
    for tr in tables[0].find_elements("tag name", "tr"):
        cells = [" ".join((c.get_attribute("textContent") or "").split())
                 for c in tr.find_elements("xpath", "./th|./td")]
        if any(cells):
            rows.append(cells)
    return rows


def _rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def store_item(con, cfg, stream: str, category: str, iid: str, url: str, fields: dict, title: str | None,
               buyer: str | None, site: str | None, bid_rows: list[list[str]], downloads: list[Path],
               keyword: str | None = None, extra_docs: list[dict] | None = None) -> str:
    """File one tender/result (from the live site or from a saved page) and add it to the database."""
    sc = cfg["tender247"]["streams"][stream]
    tid = sc["id_prefix"] + iid
    f = fields
    source = source_name(site, f.get("org_tender_id"))
    closing = _date_iso(f.get("closing_date"), url)
    year = (closing or now())[:4]
    folder = path("tenders_dir") / category / STREAM_FOLDER[stream] / year / f"{source}_{tid}"
    folder.mkdir(parents=True, exist_ok=True)
    prefix = f"{category}_{source}_{tid}"

    docs: list[dict] = []
    if len(bid_rows) > 1:
        bfile = folder / f"{prefix}_Bidders.csv"
        with open(bfile, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(bid_rows)
        docs.append({"path": bfile, "doc_type": "Bidders", "original_name": "page: Participants Bidders"})
    for x in extra_docs or []:
        dest = folder / f"{prefix}_{x['doc_type']}{x['path'].suffix.lower()}"
        x["path"].replace(dest)
        docs.append({**x, "path": dest})
    if downloads:
        docs += file_documents(downloads, folder, prefix)

    state = f.get("state")
    con.execute(
        "INSERT INTO tenders(tender_id,title,buyer,state,category,closing_date,value,url,folder,keyword,fetched_at,"
        " stream,source,stage,org_tender_id,emd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (tid, title or "", buyer, state.split(",")[-1].strip() if state else None, category, closing,
         to_number(f.get("value")), url, _rel(folder), keyword, now(),
         stream, source, f.get("stage"), f.get("org_tender_id"), to_number(f.get("emd"))),
    )
    for doc in docs:
        con.execute("INSERT INTO documents(tender_id,path,kind,doc_type,original_name) VALUES (?,?,?,?,?)",
                    (tid, _rel(doc["path"]), doc["path"].suffix.lower().lstrip("."),
                     doc["doc_type"], doc["original_name"]))
    con.commit()
    kinds = ", ".join(sorted({x["doc_type"] for x in docs})) or "no files"
    return f"{tid} [{source}] {kinds}"


def collect_item(d, cfg, con, stream: str, category: str, url: str, keyword: str | None) -> str:
    """Save one tender/result from the live site. Returns a one-line summary."""
    t = cfg["tender247"]
    s, sc = t["selectors"], t["streams"][stream]
    d.get(url)
    time.sleep(6)
    fields = {k: _text(d, sel) for k, sel in sc.get("fields", {}).items()}
    site = next((a.get_attribute("href") for a in _find(d, s["website_link"], many=True)), None)
    rows = _bid_rows(d, sc["bids_table"]) if sc.get("bids_table") else []

    got: list[Path] = []
    if cfg["collector"].get("download_documents", True):
        inbox = path("inbox_dir")
        for old in inbox.iterdir():
            old.unlink()
        links = _find(d, s["download_all"], many=True)
        if links:
            _click(d, links[0])
            got = _wait_download(inbox, cfg["collector"]["download_timeout_sec"])
        else:
            print("    (no Download All Documents link)")
    return store_item(con, cfg, stream, category, item_id(url), url, fields, _text(d, s["title"]),
                      _text(d, s["buyer"]), site, rows, got, keyword)


def main(streams: list[str], categories: list[str] | None, keyword: str | None, limit: int | None) -> None:
    cfg = settings()
    _check_setup(cfg)
    limit = limit or cfg["collector"]["max_new_per_category"]
    profiles = {k: v for k, v in cfg["profiles"].items() if not categories or k in categories}
    if not profiles:
        raise SetupError(f"No category named {categories}; choose from: {', '.join(cfg['profiles'])}")
    con = db()
    d = _driver(cfg)
    new = 0
    try:
        login(d, cfg)
        for stream in streams:
            for category, matches in profiles.items():
                match = (matches or {}).get(stream)
                if not match:
                    continue
                label = f"[{stream} / {category}{' / ' + keyword if keyword else ''}]"
                try:
                    open_list(d, cfg, stream, match, keyword)
                    links = new_links(d, cfg, con, stream, limit)
                except Exception as e:
                    print(f"{label} ! could not read the list: {e}")
                    continue
                print(f"{label} {len(links)} new")
                for url in links:
                    try:
                        print(f"  + {collect_item(d, cfg, con, stream, category, url, keyword)}")
                        new += 1
                    except Exception as e:
                        print(f"  ! {url}: {str(e).splitlines()[0]}")
                    _pause(cfg)
    finally:
        d.quit()
        con.close()
    print(f"Done. {new} new item(s).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stream", choices=["tenders", "results", "both"], default="both")
    ap.add_argument("--category", action="append", help="category name from settings.yaml profiles (repeatable)")
    ap.add_argument("--keyword", help="also narrow each list by this word")
    ap.add_argument("--limit", type=int, help="max new items per category per part (default: settings.yaml)")
    a = ap.parse_args()
    try:
        main(["tenders", "results"] if a.stream == "both" else [a.stream], a.category, a.keyword, a.limit)
    except SetupError as e:
        print(f"Setup needed: {e}")
        sys.exit(2)
