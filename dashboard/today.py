"""Today: the first page you see. What to look at now: live tenders that match you (soonest closing first),
what is new since yesterday, and what your competitors did lately."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from common import buyer_type, db, filters, keywords
from dashboard.filters import apply_cards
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
    live = live_matches(apply_cards(cards) if not cards.empty else cards, keywords())
    day_ago = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    con = db()
    new_results = con.execute("SELECT COUNT(*) FROM tenders WHERE stream='results' AND fetched_at >= ?",
                              (day_ago,)).fetchone()[0]
    con.close()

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
        only_new = st.toggle("Only the ones new in the last 24 h")
        view = new if only_new else live
        warn = view["Days left"].map(lambda d: "⚠️" if pd.notna(d) and d <= SOON_DAYS else "")
        view = view.assign(**{"⚠": warn})
        st.dataframe(view[["⚠", "Closes", "Days left", "Score", "Your words", "Value", "EMD", "State", "City",
                           "Status", "Tender", "Link"]], hide_index=True, use_container_width=True,
                     column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open in Chrome"),
                                    "Value": st.column_config.NumberColumn("Value ₹", format="%d"),
                                    "EMD": st.column_config.NumberColumn("EMD ₹", format="%d"),
                                    "Score": st.column_config.NumberColumn(help="How many of your words it has"),
                                    "Tender": st.column_config.TextColumn("What the list showed", width="large")})
        st.caption("Value 'empty' = Tender247 shows 'Refer Docs'. Open a tender in Chrome to read it in full.")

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
        c1, c2, c3 = st.columns(3)
        if c1.button("Open the folders", use_container_width=True):
            subprocess.Popen(["xdg-open", str(root)])
        if c2.button("Update the Excels now", use_container_width=True):
            with st.spinner("Writing Excel files…"):
                n = len(reports.build())
            st.toast(f"{n} Excel file(s) updated")
        if master.exists():
            c3.download_button("⬇ Tender247_All.xlsx", master.read_bytes(), master.name,
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               use_container_width=True)
