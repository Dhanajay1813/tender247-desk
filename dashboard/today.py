"""Today: the first page you see. What to look at now: live tenders that match you (soonest closing first),
what is new since yesterday, and what your competitors did lately."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from common import all_keywords, buyer_type, db, filters, keywords, online
from dashboard.filters import apply_cards
from dashboard.feedback import NO, YES, accuracy, short, suggest_leave_outs
from dashboard.feedback import load as load_feedback
from dashboard.feedback import save
from dashboard.insights import competitor_watch, live_matches

SOON_DAYS = 7


def _cards() -> pd.DataFrame:
    con = db()
    df = pd.read_sql("SELECT s.tender_id, s.stream, s.card_text, s.url, s.seen_at, "
                     "CASE WHEN t.tender_id IS NULL THEN 'to open' ELSE 'filed' END AS status "
                     "FROM shortlist s LEFT JOIN tenders t ON t.tender_id = s.tender_id", con)
    con.close()
    if not df.empty:
        groups = filters()["buyer_groups"] or {}
        df["buyer_type"] = [buyer_type(t, groups=groups) for t in df["card_text"]]
    return df


def show() -> None:
    st.title("Today")
    st.caption(datetime.now().strftime("%A %d %B %Y") + " · Live tenders below come from the Tender247 list pages "
               "you went through (Collect). Go through **Active Tenders** once a day to keep this fresh.")
    cards = _cards()
    live = live_matches(apply_cards(cards) if not cards.empty else cards)
    day_ago = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    con = db()
    new_results = con.execute("SELECT COUNT(*) FROM tenders WHERE stream='results' AND fetched_at >= ?",
                              (day_ago,)).fetchone()[0]
    con.close()

    fb = load_feedback()
    soon = live[live["Days left"].fillna(999) <= SOON_DAYS] if not live.empty else live
    new = live[live["Seen"].fillna("") >= day_ago] if not live.empty else live
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Live tenders that match you", len(live))
    c2.metric(f"Closing within {SOON_DAYS} days", len(soon))
    c3.metric("New in the last 24 h", len(new))
    c4.metric("Results filed in the last 24 h", new_results)

    if live.empty:
        st.info("No live matching tenders yet. Go to **Collect** → open **Tenders** in Chrome → **Active Tenders** "
                "→ turn on **Watch Downloads** → save each list page (Ctrl+S).")
    else:
        st.subheader("Live tenders that match you, soonest closing first")
        if not online():
            st.caption("Tell the app if a tender is useful: pick **👍 Useful** or **👎 Not for us** in the first "
                       "column. It learns from this (see *How accurate is the matching?* below).")
        only_new = st.toggle("Only the ones new in the last 24 h")
        view = (new if only_new else live).copy()
        marks = dict(zip(fb["tender_id"], fb["verdict"]))
        view.insert(0, "Useful?", view["tender_id"].map(lambda t: {"yes": YES, "no": NO}.get(marks.get(t), "—")))
        view["⚠"] = view["Days left"].map(lambda d: "⚠️" if pd.notna(d) and d <= SOON_DAYS else "")
        view["What"] = view["Tender"].map(lambda t: short(t, 200))
        cols = ["Useful?", "⚠", "Closes", "Days left", "Score", "Your words", "What", "Qty", "Value", "EMD", "State", "City",
                "Status", "Copies", "Link", "tender_id"]
        edited = st.data_editor(
            view[cols], hide_index=True, use_container_width=True, key="today_marks",
            disabled=cols if online() else [c for c in cols if c != "Useful?"],
            column_config={"Useful?": st.column_config.SelectboxColumn("Useful?", options=["—", YES, NO], width="medium",
                                                                 required=True),
                           "Link": st.column_config.LinkColumn("Link", display_text="Open in Chrome"),
                           "Value": st.column_config.NumberColumn("Value ₹", format="%d"),
                           "EMD": st.column_config.NumberColumn("EMD ₹", format="%d"),
                           "Score": st.column_config.NumberColumn(help="How many of your words it has"),
                           "Copies": st.column_config.NumberColumn(help="Listed this many times on Tender247 "
                                                                        "(e.g. a corrigendum): shown once here"),
                           "What": st.column_config.TextColumn("Tender", width="large"),
                           "tender_id": None})
        changed = 0
        text_of = dict(zip(view["tender_id"], view["Tender"]))
        for tid, v in zip(edited["tender_id"], edited["Useful?"]):
            new_v = {YES: "yes", NO: "no"}.get(v)
            if new_v != marks.get(tid):
                save(tid, new_v, text_of[tid])
                changed += 1
        if changed:
            st.toast("Thanks, noted.")
            st.rerun()
        st.caption("Value 'empty' = Tender247 shows 'Refer Docs'. Open a tender in Chrome to read it in full.")
        if not online():
            _accuracy(fb)

    _missing_bidders()
    if not online():
        _folders()

    comps = filters()["competitors"]
    st.subheader("Your competitors lately")
    if not comps:
        st.caption("Add the companies you want to watch on the **Filter board** → *My competitors*.")
        return
    con = db()
    tenders = pd.read_sql("SELECT * FROM tenders", con)
    bids = pd.read_sql("SELECT * FROM bids", con)
    con.close()
    _, latest = competitor_watch(bids, tenders, comps)
    if latest.empty:
        st.caption("None of your competitors appear in the results filed so far.")
        return
    st.dataframe(latest.head(15), hide_index=True, use_container_width=True,
                 column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open"),
                                "Won": st.column_config.CheckboxColumn("Won")})


def _folders() -> None:
    """The sorted folders and their Excel files (collector/reports.py)."""
    import subprocess

    from collector import reports
    from common import path
    root = path("tenders_dir")
    master = root / reports.MASTER
    with st.container(border=True):
        st.markdown("**📁 Sorted folders and Excel**: every result is filed under *Buyer group → State*, each with "
                    "a *_Summary.xlsx* (results, bidders, companies, live tenders). They update by themselves "
                    "while Watch is on. **Tender247_All.xlsx** at the top has everything.")
        c1, c2, c3, c4 = st.columns(4)
        c4.download_button("⬇ File for the online app", _online_file(), "Tender247_online.zip", "application/zip",
                           use_container_width=True, help="Upload this one file on the online Tender247 Dashboard "
                           "to see the same data there (Today, Analytics, Dashboard).")
        if c1.button("Open the folders", use_container_width=True):
            _open_folder(root)
        if c2.button("Update the Excels now", use_container_width=True):
            with st.spinner("Writing Excel files…"):
                n = len(reports.build())
            st.toast(f"{n} Excel file(s) updated")
        if master.exists():
            c3.download_button("⬇ Tender247_All.xlsx", master.read_bytes(), master.name,
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               use_container_width=True)


def _accuracy(fb: pd.DataFrame) -> None:
    """How accurate the matching is (from your 👍 / 👎) and words the app suggests leaving out."""
    yes, no, pct = accuracy(fb)
    with st.expander(f"How accurate is the matching? {'' if pct is None else f'{pct:.0f}% useful'}",
                     expanded=bool(no)):
        if pct is None:
            st.write("Mark a few tenders above with 👍 or 👎. The app then shows how many matches are really useful "
                     "and suggests words to leave out.")
            return
        st.write(f"You marked **{yes} useful** and **{no} not for us**: **{pct:.0f}%** of the matches you checked "
                 "were useful. Aim: above 80%.")
        sug = suggest_leave_outs(fb)
        if not sug:
            st.caption("No leave-out words to suggest yet (needs 2+ 👎 tenders sharing a word that no 👍 tender has).")
            return
        st.markdown("**Words found only in tenders you marked 👎.** Click one to leave such tenders out from now on:")
        cols = st.columns(4)
        for i, (w, n) in enumerate(sug):
            if cols[i % 4].button(f"⛔ {w}  ({n})", key=f"sug_{w}", use_container_width=True):
                from collector.runfile import write_config
                from common import save_filters
                f = filters()
                f["exclude"] = list(f["exclude"]) + [w]
                save_filters(f)
                write_config()
                st.toast(f"'{w}' added to the leave-out words (Filter board).")
                st.rerun()


def _missing_bidders() -> None:
    """Results filed without a real bidder list, with what to do."""
    from collector.runfile import INCOMPLETE_SQL
    con = db()
    df = pd.read_sql(f"SELECT * FROM tenders WHERE tender_id IN ({INCOMPLETE_SQL}) ORDER BY fetched_at DESC", con)
    con.close()
    if not df.empty:                      # only results your Filter board still shows
        from dashboard.filters import apply_tenders
        groups = filters()["buyer_groups"] or {}
        df["buyer_type"] = [buyer_type(b, t, groups) for b, t in zip(df["buyer"], df["title"])]
        df = apply_tenders(df)[["tender_id", "title", "state", "stage", "url"]] \
            .rename(columns={"title": "Tender", "state": "State", "stage": "Stage", "url": "Link"})
    if df.empty:
        return
    with st.expander(f"📋 Results missing bidders ({len(df)})"):
        st.markdown("Tender247 did not show the full bidder list for these results yet (often *Financial (Refer To "
                    "Docs.)*). Two ways they get completed:\n"
                    "1. **By itself:** T247 Run opens them again when Tender247 updates them.\n"
                    "2. **Now:** click *Open*, then on Tender247 click **Download All Documents**. With Watch on, the "
                    "app reads the bidders from the GeM result PDFs about a minute later.")
        st.dataframe(df, hide_index=True, use_container_width=True,
                     column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open"),
                                    "tender_id": None})


def _open_folder(folder) -> None:
    """Open a folder in the file manager on Windows, Mac or Linux."""
    import os
    import sys
    if sys.platform.startswith("win"):
        os.startfile(str(folder))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])


def _online_file() -> bytes:
    """tenders.db + filters.yaml in one zip, for the online version (dashboard/online.py)."""
    import io
    import sqlite3
    import tempfile
    import zipfile
    from pathlib import Path

    from common import FILTERS_FILE, path
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "tenders.db"
        src, dst = sqlite3.connect(path("db")), sqlite3.connect(copy)
        src.backup(dst)                      # a clean copy even while Watch is writing
        src.close()
        dst.close()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(copy, "tenders.db")
            if FILTERS_FILE.exists():
                z.write(FILTERS_FILE, "filters.yaml")
        return buf.getvalue()

