"""Tender247 Desk (desktop app).   Run:  app/tender247-desk.sh   or   streamlit run dashboard/app.py"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import buyer_type, db  # noqa: E402
from dashboard.dealers import dealer_table  # noqa: E402

st.set_page_config(page_title="Tender247 Desk", layout="wide")
PAGES = ["Start here", "Filter board", "Collect", "Dashboard"]
page = st.sidebar.radio("Tender247 Desk", PAGES, key="page")
if page == "Start here":
    from dashboard.guide import show as guide
    guide()
    st.stop()
if page == "Filter board":
    from dashboard.filters import board
    board()
    st.stop()
if page == "Collect":
    from dashboard.collect import show
    show()
    st.stop()

from dashboard.filters import apply_tenders, summary  # noqa: E402
from collector.importer import NOT_MATCHING  # noqa: E402

st.title("Dashboard")


def load():
    con = db()
    t = pd.read_sql("SELECT * FROM tenders", con)
    b = pd.read_sql("SELECT * FROM bids", con)
    docs = pd.read_sql("SELECT * FROM documents", con)
    con.close()
    return t, b, docs


with st.sidebar:
    if st.button("Re-read all Excels", use_container_width=True,
                 help="Only needed after the Excel reading rules change"):
        r = subprocess.run([sys.executable, "-m", "parser.run", "--all"], cwd=ROOT, capture_output=True, text=True)
        st.code((r.stdout + r.stderr)[-4000:])

tenders, bids, documents = load()
tenders["buyer_type"] = [buyer_type(b, t) for b, t in zip(tenders["buyer"], tenders["title"])]

if tenders.empty:
    st.info("No tenders yet. Go to **Collect** and follow the steps (or read **Start here** first).")
    st.stop()

# ---- Filters: the Filter board, plus quick searches -------------------------------
with st.sidebar:
    st.header("Filters")
    use_board = st.toggle("Use my Filter board", value=True, help=summary())
    show_nm = st.toggle(f"Include '{NOT_MATCHING}' tenders", value=False)
    btypes = st.multiselect("Buyer group", sorted(tenders["buyer_type"].unique()))
    cats = st.multiselect("Sorted into (folder)", sorted(tenders["category"].dropna().unique()))
    buyer_q = st.text_input("Buyer contains")
    bidder_q = st.text_input("Bidder contains")

st.caption(summary() if use_board else "Filter board is off: showing everything.")
t = tenders.copy()
if use_board:
    t = apply_tenders(t)
if not show_nm:
    t = t[t["category"] != NOT_MATCHING]
if btypes:
    t = t[t["buyer_type"].isin(btypes)]
if cats:
    t = t[t["category"].isin(cats)]
if buyer_q:
    t = t[t["buyer"].fillna("").str.contains(buyer_q, case=False, regex=False)]
b = bids[bids["tender_id"].isin(t["tender_id"])]
if bidder_q:
    b = b[b["bidder"].str.contains(bidder_q, case=False, regex=False)]
    t = t[t["tender_id"].isin(b["tender_id"])]

# ---- Headline numbers ----------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Tenders", len(t))
c2.metric("With bid results", b["tender_id"].nunique())
c3.metric("Bid rows", len(b))
c4.metric("Unique bidders", b["bidder"].nunique())

tab1, tab2, tab3, tab4 = st.tabs(["Dealer view", "Tenders", "Bids", "Documents"])

with tab1:
    d = dealer_table(b, t)
    if d.empty:
        st.info("No bid rows yet for this filter.")
    else:
        tags = st.multiselect("Tag", sorted(d["tag"].unique()), default=sorted(d["tag"].unique()))
        st.dataframe(d[d["tag"].isin(tags)], use_container_width=True, hide_index=True)
        st.download_button("Download dealer list (CSV)", d.to_csv(index=False), "dealers.csv")

with tab2:
    show = t[["tender_id", "stream", "category", "source", "title", "buyer", "buyer_type", "state", "closing_date", "value",
              "emd", "stage", "org_tender_id", "folder", "url"]]
    st.dataframe(show, use_container_width=True, hide_index=True,
                 column_config={"url": st.column_config.LinkColumn("Tender247 link")})
    st.download_button("Download tenders (CSV)", show.to_csv(index=False), "tenders.csv")

with tab3:
    show = b.merge(t[["tender_id", "title", "buyer", "buyer_type", "state"]], on="tender_id", how="left")
    show = show[["tender_id", "title", "buyer", "buyer_type", "state", "bidder", "price", "rank", "is_winner", "status", "source_file"]]
    st.dataframe(show.sort_values(["tender_id", "rank"]), use_container_width=True, hide_index=True)
    st.download_button("Download bids (CSV)", show.to_csv(index=False), "bids.csv")

with tab4:
    dd = documents[documents["tender_id"].isin(t["tender_id"])]
    types = st.multiselect("Document type", sorted(dd["doc_type"].dropna().unique()))
    if types:
        dd = dd[dd["doc_type"].isin(types)]
    dd = dd.merge(t[["tender_id", "category", "source", "title"]], on="tender_id", how="left")
    st.dataframe(dd[["tender_id", "category", "source", "doc_type", "path", "ocr_text", "original_name", "title"]],
                 use_container_width=True, hide_index=True)
