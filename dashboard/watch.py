"""Watch (in the sidebar, on every page): every 3 s look in Downloads for what you saved and file it.

- Search LIST pages (Ctrl+S)        -> shortlist; pop-up "Page N done, go to the next page"
- T247 Run pages (extension)        -> shortlist + matched results with their bidders
- Company Profile pages             -> companies
- Tender / result pages (+ ZIP)     -> filed by themselves once they are a minute old (time for the ZIP to
                                       finish), in the background, so the app never freezes.
"""
from __future__ import annotations

import subprocess
import sys
import time

import streamlit as st

from collector import company, runfile
from collector.importer import AUTO
from collector.listpage import notify, process_new, summary_line
from collector.pickup import _cfg, find_new, pickup
from common import ROOT, db, now, path, settings

LOG = "autofile.log"


def sidebar() -> None:
    """The Watch switch and its status line. Call on every page, before the page itself."""
    with st.sidebar:
        st.toggle("Watch Downloads", key="watch_on",
                  help="Files what you save in Chrome (list pages, T247 Run, tender pages, company pages) "
                       "by itself. Keep it on while you work on Tender247.")
        if st.session_state.get("watch_on"):
            _watch()


def _lock(fh) -> None:
    """Only one app window files at a time (Linux/Mac: flock, Windows: msvcrt)."""
    if sys.platform.startswith("win"):
        import msvcrt
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fh) -> None:
    if sys.platform.startswith("win"):
        import msvcrt
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_UN)


@st.fragment(run_every=3)
def _watch() -> None:
    lock = open(path("db").parent / ".watch.lock", "w")
    try:
        _lock(lock)                                     # another app window is filing right now: skip this turn
    except (BlockingIOError, PermissionError, OSError):
        lock.close()
        st.caption("🟢 Watching (another app window is filing)…")
        return
    try:
        _work()
    except FileNotFoundError:
        pass                                            # a file moved away meanwhile: it is picked up next turn
    finally:
        _unlock(lock)
        lock.close()
    msg = st.session_state.get("last_page") or st.session_state.get("last_run") or "Watching your Downloads…"
    st.caption("🟢 " + msg)
    if st.session_state.get("last_filed"):
        st.caption("📁 " + st.session_state["last_filed"])


def _work() -> None:
    """One round of Watch: list pages, T247 Run pages, company pages, then saved tender pages."""
    changed = False
    for r in process_new():
        changed = True
        st.session_state["pages_done"] = st.session_state.get("pages_done", 0) + 1
        n = st.session_state["pages_done"]
        line = summary_line(r)
        st.session_state["last_page"] = f"Page {n} done. {line}"
        if r["cards"]:
            notify(f"Page {n} done", f"{line}\nGo to the next page and press Ctrl+S.")
            st.toast(f"Page {n} done: {r['targets']} match. Go to the next page and press Ctrl+S.")
        else:
            notify("Tender247 Desk: page not read", line)
    for r in runfile.process_new():
        changed = True
        line = runfile.summary_line(r)
        st.session_state["last_run"] = line
        st.toast(line)
        notify("T247 Run", line)
    for r in company.process_new():
        line = company.summary_line(r)
        st.session_state["last_company"] = line
        notify("Company saved" if r["name"] else "Tender247 Desk: page not read", line)
        st.toast(line)
    _auto_file()
    _excels(changed)


EXCEL_EVERY = 120   # seconds: rebuild the folder Excels at most this often while new data keeps coming


def _excels(changed: bool) -> None:
    """Rebuild the Excel files in the sorted folders (collector/reports.py) in the background, now and then."""
    if changed:
        st.session_state["excel_dirty"] = True
    job = st.session_state.get("excel_job")
    if job and job.poll() is None:
        return
    if st.session_state.get("excel_dirty") and time.time() - st.session_state.get("excel_at", 0) > EXCEL_EVERY:
        log = open(path("data_dir") / "excels.log", "a", encoding="utf-8")
        st.session_state["excel_job"] = subprocess.Popen([sys.executable, "-m", "collector.reports"], cwd=ROOT,
                                                         stdout=log, stderr=subprocess.STDOUT)
        st.session_state["excel_at"] = time.time()
        st.session_state["excel_dirty"] = False


def _auto_file() -> None:
    """File saved tender/result pages that are old enough; the slow part (documents, OCR) runs in the background."""
    job = st.session_state.get("file_job")
    if job:
        if job["proc"].poll() is None:
            st.caption("⏳ Filing saved tender pages…")
            return
        st.session_state.pop("file_job")
        job["log"].close()
        con = db()
        n = con.execute("SELECT COUNT(*) FROM tenders WHERE fetched_at >= ?", (job["since"],)).fetchone()[0]
        b = con.execute("SELECT COUNT(*) FROM bids WHERE tender_id IN (SELECT tender_id FROM tenders "
                        "WHERE fetched_at >= ?)", (job["since"],)).fetchone()[0]
        con.close()
        line = (f"Filed {n} tender(s), {b} bidder row(s)." if job["proc"].returncode == 0
                else f"Filing stopped with an error: see data/{LOG}")
        st.session_state["last_filed"] = line
        st.toast(line)
        notify("Tender247 Desk", line)
        st.rerun()
    c = _cfg()
    wait = float((settings().get("pickup") or {}).get("auto_file_after_seconds", 60))
    pages, zips = find_new(c["downloads_dir"], c["max_age_hours"])
    if not pages or any(time.time() - f.stat().st_mtime < wait for f, _ in pages):
        return
    if any(f.suffix.lower() in (".crdownload", ".part") for f in c["downloads_dir"].iterdir()):
        return                                   # a download (e.g. the documents ZIP) is still running
    pickup(AUTO)
    log = open(path("db").parent / LOG, "a", encoding="utf-8")
    log.write(f"\n=== {now()}\n")
    log.flush()
    chain = ("import subprocess, sys\nfor m in ('collector.importer', 'parser.run', 'collector.reports'):\n"
             "    subprocess.run([sys.executable, '-m', m], check=True)")   # stops at the first failure (works on Windows too)
    proc = subprocess.Popen([sys.executable, "-c", chain],
                            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    st.session_state["file_job"] = {"proc": proc, "since": now(), "log": log}
