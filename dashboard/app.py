"""Tender247 dealer dashboard.   Run:  streamlit run dashboard/app.py"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import db  # noqa: E402
from dashboard.dealers import dealer_table  # noqa: E402

st.set_page_config(page_title="Tender247 dealer dashboard", layout="wide")
st.title("Tender247 dealer dashboard")


def load():
    con = db()
    t = pd.read_sql("SELECT * FROM tenders", con)
    b = pd.read_sql("SELECT * FROM bids", con)
    con.close()
    return t, b


# ---- Refresh -------------------------------------------------------------
with st.sidebar:
    st.header("Update data")
    if st.button("Refresh (download new tenders)", type="primary", width="stretch"):
        for step in (["-m", "collector.run"], ["-m", "parser.run"]):
            with st.status(f"Running {step[1]}…", expanded=True) as s:
                r = subprocess.run([sys.executable, *step], cwd=ROOT, capture_output=True, text=True)
                st.code((r.stdout + r.stderr)[-4000:] or "(no output)")
                s.update(state="complete" if r.returncode == 0 else "error")
                if r.returncode != 0:
                    break
    if st.button("Re-read all Excels", width="stretch"):
        r = subprocess.run([sys.executable, "-m", "parser.run", "--all"], cwd=ROOT, capture_output=True, text=True)
        st.code((r.stdout + r.stderr)[-4000:])

tenders, bids = load()

if tenders.empty:
    st.info("No tenders yet. Fill the setup in config/, then press Refresh.")
    st.stop()

# ---- Filters -------------------------------------------------------------
with st.sidebar:
    st.header("Filters")
    cats = st.multiselect("Category", sorted(tenders["category"].dropna().unique()))
    states = st.multiselect("State", sorted(tenders["state"].dropna().unique()))
    kws = st.multiselect("Keyword", sorted(tenders["keyword"].dropna().unique()))
    buyer_q = st.text_input("Buyer contains")
    bidder_q = st.text_input("Bidder contains")

t = tenders.copy()
if cats:
    t = t[t["category"].isin(cats)]
if states:
    t = t[t["state"].isin(states)]
if kws:
    t = t[t["keyword"].isin(kws)]
if buyer_q:
    t = t[t["buyer"].fillna("").str.contains(buyer_q, case=False)]
b = bids[bids["tender_id"].isin(t["tender_id"])]
if bidder_q:
    b = b[b["bidder"].str.contains(bidder_q, case=False)]
    t = t[t["tender_id"].isin(b["tender_id"])]

# ---- Headline numbers ----------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Tenders", len(t))
c2.metric("With bid results", b["tender_id"].nunique())
c3.metric("Bid rows", len(b))
c4.metric("Unique bidders", b["bidder"].nunique())

tab1, tab2, tab3 = st.tabs(["Dealer view", "Tenders", "Bids"])

with tab1:
    d = dealer_table(b, t)
    if d.empty:
        st.info("No bid rows yet for this filter.")
    else:
        tags = st.multiselect("Tag", sorted(d["tag"].unique()), default=sorted(d["tag"].unique()))
        st.dataframe(d[d["tag"].isin(tags)], width="stretch", hide_index=True)
        st.download_button("Download dealer list (CSV)", d.to_csv(index=False), "dealers.csv")

with tab2:
    show = t[["tender_id", "title", "buyer", "state", "category", "closing_date", "value", "keyword", "folder", "url"]]
    st.dataframe(show, width="stretch", hide_index=True,
                 column_config={"url": st.column_config.LinkColumn("Tender247 link")})
    st.download_button("Download tenders (CSV)", show.to_csv(index=False), "tenders.csv")

with tab3:
    show = b.merge(t[["tender_id", "title", "buyer", "state"]], on="tender_id", how="left")
    show = show[["tender_id", "title", "buyer", "state", "bidder", "price", "rank", "is_winner", "status", "source_file"]]
    st.dataframe(show.sort_values(["tender_id", "rank"]), width="stretch", hide_index=True)
    st.download_button("Download bids (CSV)", show.to_csv(index=False), "bids.csv")
