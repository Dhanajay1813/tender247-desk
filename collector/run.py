"""Log into Tender247, search each keyword, download new tenders' files into category folders.

    python -m collector.run
    python -m collector.run --keyword "fiber optic trainer"   # one keyword only

Needs: config/.env (login), config/keywords.txt, and the selectors in config/settings.yaml.
"""
from __future__ import annotations

import os
import random
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from common import CONFIG, ROOT, categorise, db, keywords, now, path, safe_name, settings


class SetupError(RuntimeError):
    pass


def _check_setup(cfg: dict) -> None:
    t = cfg["tender247"]
    missing = [k for k, v in t["selectors"].items() if v == "TODO" and k not in ("search_box", "search_submit", "next_page")]
    missing += [k for k in ("login_url", "search_url") if t[k] == "TODO"]
    if missing:
        raise SetupError("Fill these in config/settings.yaml first: " + ", ".join(missing))
    load_dotenv(CONFIG / ".env")
    if not os.getenv("TENDER247_USER") or not os.getenv("TENDER247_PASSWORD"):
        raise SetupError("Put TENDER247_USER and TENDER247_PASSWORD in config/.env (see config/.env.example)")
    if not keywords():
        raise SetupError("Add at least one keyword to config/keywords.txt")


def _driver(cfg: dict):
    from selenium import webdriver

    opts = webdriver.ChromeOptions()
    if cfg["collector"]["headless"]:
        opts.add_argument("--headless=new")
    opts.add_experimental_option("prefs", {
        "download.default_directory": str(path("inbox_dir").resolve()),
        "download.prompt_for_download": False,
        "plugins.always_open_pdf_externally": True,
    })
    return webdriver.Chrome(options=opts)


def _css(d, sel, many=False):
    from selenium.webdriver.common.by import By
    return d.find_elements(By.CSS_SELECTOR, sel) if many else d.find_element(By.CSS_SELECTOR, sel)


def _text(d, sel) -> str | None:
    if not sel or sel == "TODO":
        return None
    els = _css(d, sel, many=True)
    return " ".join(els[0].text.split()) if els else None


def _pause(cfg):
    lo, hi = cfg["collector"]["wait_between_tenders_sec"]
    time.sleep(random.uniform(lo, hi))


def login(d, cfg) -> None:
    t = cfg["tender247"]
    s = t["selectors"]
    d.get(t["login_url"])
    time.sleep(2)
    _css(d, s["login_user"]).send_keys(os.environ["TENDER247_USER"])
    _css(d, s["login_password"]).send_keys(os.environ["TENDER247_PASSWORD"])
    _css(d, s["login_submit"]).click()
    time.sleep(5)


def search_links(d, cfg, keyword: str) -> list[str]:
    t = cfg["tender247"]
    s = t["selectors"]
    if "{keyword}" in t["search_url"]:
        from urllib.parse import quote
        d.get(t["search_url"].format(keyword=quote(keyword)))
    else:
        d.get(t["search_url"])
        time.sleep(2)
        box = _css(d, s["search_box"])
        box.clear()
        box.send_keys(keyword)
        _css(d, s["search_submit"]).click()
    links: list[str] = []
    for _ in range(cfg["collector"]["max_pages_per_keyword"]):
        time.sleep(3)
        for a in _css(d, s["result_link"], many=True):
            href = a.get_attribute("href")
            if href and href not in links:
                links.append(href)
        nxt = _css(d, s["next_page"], many=True) if s.get("next_page") not in (None, "TODO") else []
        if not nxt or not nxt[0].is_enabled():
            break
        nxt[0].click()
    return links


def _wait_downloads(inbox: Path, timeout: int) -> None:
    end = time.time() + timeout
    while time.time() < end:
        if not any(p.suffix in (".crdownload", ".tmp", ".part") for p in inbox.iterdir()):
            return
        time.sleep(1)


def _year(date_text: str | None) -> str:
    m = re.search(r"(20\d{2})", date_text or "")
    return m.group(1) if m else str(datetime.now().year)


def collect_tender(d, cfg, con, url: str, keyword: str) -> bool:
    """Returns True if a new tender was saved."""
    s = cfg["tender247"]["selectors"]
    d.get(url)
    time.sleep(3)
    tid = _text(d, s["tender_id"]) or url.rstrip("/").split("/")[-1]
    tid = safe_name(tid)
    if con.execute("SELECT 1 FROM tenders WHERE tender_id=?", (tid,)).fetchone():
        return False
    title = _text(d, s["tender_title"]) or ""
    closing = _text(d, s["tender_closing_date"])
    category = categorise(title)
    folder = path("tenders_dir") / category / _year(closing) / tid
    folder.mkdir(parents=True, exist_ok=True)

    inbox = path("inbox_dir")
    for f in inbox.iterdir():
        f.unlink()
    for link in _css(d, s["download_link"], many=True):
        try:
            link.click()
            time.sleep(1)
        except Exception as e:
            print(f"    ! download click failed: {e}")
    _wait_downloads(inbox, cfg["collector"]["download_timeout_sec"])

    value_text = _text(d, s["tender_value"])
    from parser.excel import to_number
    value = to_number(value_text)
    con.execute(
        "INSERT INTO tenders(tender_id,title,buyer,state,category,closing_date,value,url,folder,keyword,fetched_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (tid, title, _text(d, s["tender_buyer"]), _text(d, s["tender_state"]), category, closing,
         value, url, str(folder.relative_to(ROOT)), keyword, now()),
    )
    for f in inbox.iterdir():
        dest = folder / f.name
        shutil.move(str(f), dest)
        con.execute("INSERT INTO documents(tender_id,path,kind) VALUES (?,?,?)",
                    (tid, str(dest.relative_to(ROOT)), f.suffix.lower().lstrip(".")))
    con.commit()
    return True


def main(only_keyword: str | None = None) -> None:
    cfg = settings()
    _check_setup(cfg)
    con = db()
    d = _driver(cfg)
    new = 0
    try:
        login(d, cfg)
        for kw in [only_keyword] if only_keyword else keywords():
            links = search_links(d, cfg, kw)
            print(f"[{kw}] {len(links)} result(s)")
            for url in links:
                try:
                    if collect_tender(d, cfg, con, url, kw):
                        new += 1
                        print(f"  + saved {url}")
                        _pause(cfg)
                except Exception as e:
                    print(f"  ! {url}: {e}")
    finally:
        d.quit()
        con.close()
    print(f"Done. {new} new tender(s).")


if __name__ == "__main__":
    kw = sys.argv[sys.argv.index("--keyword") + 1] if "--keyword" in sys.argv else None
    try:
        main(kw)
    except SetupError as e:
        print(f"Setup needed: {e}")
        sys.exit(2)
