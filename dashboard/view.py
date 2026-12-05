"""The Dashboard screen (dealer view, tenders, bids, documents). Used by the PC app and the online app."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from common import buyer_type
from dashboard.dealers import dealer_table
from dashboard.filters import apply_tenders, summary

NOT_MATCHING = "Not_matching"   # same as collector.importer.NOT_MATCHING (kept here so the online app is light)


def show(tenders: pd.DataFrame, bids: pd.DataFrame, documents: pd.DataFrame, f: dict | None = None) -> None:
    """Filters in the sidebar, headline numbers, and the four tabs. `f` = Filter board (None = this PC's)."""
    tenders = tenders.copy()
    groups = None if f is None else (f.get("buyer_groups") or {})
    tenders["buyer_type"] = [buyer_type(b, t, groups) for b, t in zip(tenders["buyer"], tenders["title"])]
    # ---- Filters: the Filter board, plus quick searches -------------------------------
    with st.sidebar:
        st.header("Filters")
        use_board = st.toggle("Use my Filter board", value=True, help=summary(f))
        show_nm = st.toggle(f"Include '{NOT_MATCHING}' tenders", value=False)
        btypes = st.multiselect("Buyer group", sorted(tenders["buyer_type"].unique()))
        cats = st.multiselect("Sorted into (folder)", sorted(tenders["category"].dropna().unique()))
        buyer_q = st.text_input("Buyer contains")
        bidder_q = st.text_input("Bidder contains")

    st.caption(summary(f) if use_board else "Filter board is off: showing everything.")
    t = tenders.copy()
    if use_board:
        t = apply_tenders(t, f)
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
