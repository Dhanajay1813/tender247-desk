"""Collect page: you browse Tender247 in your own Chrome; this page files what you saved.

The tool never opens or downloads from Tender247 itself (Tender247's security check blocks robots and
automated access is a paid service). Links here open in your normal Chrome, with your own login.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

from collector.pickup import _cfg, find_new, pickup
from common import CONFIG, ROOT, buyer_type, db, keywords, settings

KW_FILE = CONFIG / "keywords.txt"
KW_HEADER = "# One search keyword per line. Lines starting with # are ignored. (Edited in the app.)\n"


def _run(step: list[str]) -> tuple[bool, str]:
    r = subprocess.run([sys.executable, *step], cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def show() -> None:
    cfg = settings()
    st.title("Tender247 Desk")
    st.caption("You browse Tender247 in your own Chrome. This app files, sorts and reads what you save.")

    # ---- 1. Keywords ---------------------------------------------------------
    with st.expander("1 · Keywords", expanded=False):
        text = st.text_area("One per line", "\n".join(keywords()), height=180, label_visibility="collapsed")
        if st.button("Save keywords"):
            words = [w.strip() for w in text.splitlines() if w.strip()]
            KW_FILE.write_text(KW_HEADER + "\n".join(words) + "\n", encoding="utf-8")
            st.success(f"Saved {len(words)} keywords.")

    # ---- 2. Search on Tender247 -----------------------------------------------
    st.subheader("2 · Search on Tender247 (opens in your Chrome)")
    streams = cfg["tender247"]["streams"]
    c1, c2 = st.columns(2)
    c1.link_button("Open Results (bidders, winners)", streams["results"]["list_url"], use_container_width=True)
    c2.link_button("Open Tenders (new / live)", streams["tenders"]["list_url"], use_container_width=True)
    st.caption("Type a keyword into Tender247's search box. Copy one from here:")
    cols = st.columns(4)
    for i, w in enumerate(keywords()):
        cols[i % 4].code(w, language=None)

    # ---- 3. Paste a link ------------------------------------------------------
    st.subheader("3 · Open a tender or result")
    link = st.text_input("Paste a Tender247 link", placeholder="https://www.tender247.com/auth/result/...")
    if link.strip().startswith("https://www.tender247.com/"):
        st.link_button("Open in Chrome", link.strip(), type="primary")
    st.markdown(
        "On that page, in Chrome, press **Ctrl+S**, choose **Webpage, Complete**, and save to Downloads. "
        "That is enough: the page has buyer, state, value and the bidder table.\n\n"
        "*Optional:* also click **Download All Documents** if you want the tender's PDFs/BOQ for that tender."
    )

    # ---- 4. Pick up and file ----------------------------------------------------
    st.subheader("4 · Pick up and file")
    p = _cfg()
    pages, zips = find_new(p["downloads_dir"], p["max_age_hours"])
    st.write(f"Waiting in **{p['downloads_dir']}**: {len(pages)} saved page(s), {len(zips)} ZIP(s) "
             f"(last {p['max_age_hours']:g} h)")
    c1, c2 = st.columns(2)
    category = c1.selectbox("Category", list(cfg["profiles"]))
    keyword = c2.selectbox("Found with keyword", ["(none)", *keywords()])
    if st.button("Pick up, file and read", type="primary", disabled=not (pages or zips)):
        started = datetime.now().isoformat(timespec="seconds")
        with st.status("Working…", expanded=True) as s:
            try:
                log = pickup(category, None if keyword == "(none)" else keyword)
            except Exception as e:  # noqa: BLE001
                s.update(state="error")
                st.error(str(e))
                return
            st.code("\n".join(log), language=None)
            ok = True
            for step in (["-m", "collector.importer"], ["-m", "parser.run"]):
                ok, out = _run(step)
                st.code(out[-3000:] or "(no output)", language=None)
                if not ok:
                    break
            s.update(label="Done" if ok else "Something failed (see above)", state="complete" if ok else "error")
        _just_filed(started)
    else:
        _just_filed(None)


def _just_filed(since: str | None) -> None:
    """Show the last few filed items, so you can check buyer/state/bidders came through."""
    con = db()
    q = ("SELECT tender_id, stream, category, keyword, buyer, state, value, title, "
         "(SELECT COUNT(*) FROM bids b WHERE b.tender_id=t.tender_id) AS bidders, "
         "(SELECT bidder FROM bids b WHERE b.tender_id=t.tender_id AND is_winner=1 LIMIT 1) AS winner "
         "FROM tenders t ")
    df = pd.read_sql(q + ("WHERE fetched_at >= ? " if since else "") + "ORDER BY fetched_at DESC LIMIT 10",
                     con, params=(since,) if since else None)
    con.close()
    st.subheader("Just filed" if since else "Last filed")
    if df.empty:
        st.info("Nothing filed yet.")
        return
    df.insert(4, "buyer_type", [buyer_type(b, t) for b, t in zip(df["buyer"], df["title"])])
    off = df[df["buyer_type"] == "Other"]
    if not off.empty:
        st.warning(f"{len(off)} not from a target buyer (university / skill development / ITI / army college): "
                   + ", ".join(off["tender_id"]) + ". They are kept but hidden on the Dashboard by default.")
    st.dataframe(df, use_container_width=True, hide_index=True)
    empty = [c for c in ("buyer", "state", "value") if df[c].isna().any()]
    if empty:
        st.warning("Some fields came out empty: " + ", ".join(empty) + ". Tell Claude which tender, to fix it.")
