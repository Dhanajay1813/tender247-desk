"""The Dashboard screen (dealer view, tenders, bids, documents). Used by the PC app and the online app."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from common import buyer_type, filters
from dashboard.dealers import dealer_table
from dashboard import insights
from dashboard.filters import apply_tenders, summary

NOT_MATCHING = "Not_matching"   # same as collector.importer.NOT_MATCHING (kept here so the online app is light)


def show(tenders: pd.DataFrame, bids: pd.DataFrame, documents: pd.DataFrame, f: dict | None = None,
         contacts: dict | None = None) -> None:
    """Filters in the sidebar, headline numbers, and the tabs. `f` = Filter board (None = this PC's);
    `contacts` = phone/address you typed in, by company key."""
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

    comps = (f if f is not None else filters()).get("competitors") or []
    kws = [w for w in (f if f is not None else filters()).get("keywords") or [] if str(w).strip()]
    d = dealer_table(b, t)
    cand = insights.dealer_candidates(b, t, comps, contacts)
    prices = insights.price_check(b, t)
    wprices = insights.word_prices(prices, kws)
    csum, clatest = insights.competitor_watch(b, t, comps)
    card = insights.scorecard(b, t)
    tshow = t[["tender_id", "stream", "category", "source", "title", "buyer", "buyer_type", "state", "closing_date",
               "value", "emd", "stage", "org_tender_id", "folder", "url"]]
    bshow = b.merge(t[["tender_id", "title", "buyer", "buyer_type", "state"]], on="tender_id", how="left")[
        ["tender_id", "title", "buyer", "buyer_type", "state", "bidder", "price", "rank", "is_winner", "status",
         "source_file"]]
    st.download_button("⬇ Download everything as Excel", insights.excel_bytes({
        "Dealer candidates": cand, "Dealer view": d, "Prices": prices, "Prices by keyword": wprices,
        "Competitors": csum, "Competitor bids": clatest, "Akademika": card["rows"],
        "Akademika lost to": card["lost_to"], "Tenders": tshow, "Bids": bshow}),
        "tender247_desk.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="One Excel file with a sheet for each tab, as filtered now.")

    tabs = st.tabs(["Dealer candidates", "Dealer view", "Prices", "Competitors", "Akademika", "Tenders", "Bids",
                    "Documents"])
    money = st.column_config.NumberColumn(format="₹ %d")

    with tabs[0]:
        st.caption("Per state: companies that bid often there but rarely win: possible dealers / partners to call. "
                   "Akademika and your competitors (Filter board) are left out. Rules: config/dealer_rules.yaml → "
                   "candidates (placeholders until you set them). Phone/address: Collect → Step 6.")
        if cand.empty:
            st.info("No candidates yet: they appear once results with bidders are filed.")
        else:
            pick = st.multiselect("States", sorted(cand["State"].unique()), placeholder="All states", key="cand_st")
            st.dataframe(cand[cand["State"].isin(pick)] if pick else cand, hide_index=True,
                         use_container_width=True)

    with tabs[1]:
        if d.empty:
            st.info("No bid rows yet for this filter.")
        else:
            tags = st.multiselect("Tag", sorted(d["tag"].unique()), default=sorted(d["tag"].unique()))
            st.dataframe(d[d["tag"].isin(tags)], use_container_width=True, hide_index=True)

    with tabs[2]:
        st.caption("Prices are the TOTAL bid for the tender, not per item: compare tenders of a similar size. "
                   "'Others above L1 % (middle)' = how far the typical losing bid was above the winner.")
        if prices.empty:
            st.info("No prices yet: they come from bidder lists with rates and GeM financial-result PDFs.")
        else:
            if not wprices.empty:
                st.markdown("**By your keyword**")
                st.dataframe(wprices, hide_index=True, use_container_width=True,
                             column_config={c: money for c in ("Lowest L1", "Middle L1", "Highest L1")})
            st.markdown("**Each result**")
            st.dataframe(prices, hide_index=True, use_container_width=True,
                         column_config={c: money for c in ("L1 price", "L2 price", "Our price")})

    with tabs[3]:
        if not comps:
            st.info("Add the companies you want to watch on the **Filter board** → *My competitors*.")
        else:
            st.dataframe(csum, hide_index=True, use_container_width=True,
                         column_config={"Won value ₹": money})
            if not clatest.empty:
                st.markdown("**Their bids, newest first**")
                st.dataframe(clatest, hide_index=True, use_container_width=True,
                             column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open"),
                                            "Price": money})

    with tabs[4]:
        if not card["bids"]:
            st.info("No Akademika bids in the filed results yet (names in config/dealer_rules.yaml → "
                    "our_company_names).")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Our bids", card["bids"])
            c2.metric("Won", card["wins"])
            c3.metric("Win rate", f"{card['wins'] / card['bids'] * 100:.0f} %")
            st.markdown("**By state**")
            st.dataframe(card["by_state"], hide_index=True, use_container_width=True)
            if not card["lost_to"].empty:
                st.markdown("**Who won when we lost**")
                st.dataframe(card["lost_to"], hide_index=True, use_container_width=True)
            st.markdown("**Our bids**")
            st.dataframe(card["rows"], hide_index=True, use_container_width=True,
                         column_config={"Our price": money})

    with tabs[5]:
        st.dataframe(tshow, use_container_width=True, hide_index=True,
                     column_config={"url": st.column_config.LinkColumn("Tender247 link")})

    with tabs[6]:
        st.dataframe(bshow.sort_values(["tender_id", "rank"]), use_container_width=True, hide_index=True)

    with tabs[7]:
        dd = documents[documents["tender_id"].isin(t["tender_id"])]
        types = st.multiselect("Document type", sorted(dd["doc_type"].dropna().unique()))
        if types:
            dd = dd[dd["doc_type"].isin(types)]
        dd = dd.merge(t[["tender_id", "category", "source", "title"]], on="tender_id", how="left")
        st.dataframe(dd[["tender_id", "category", "source", "doc_type", "path", "ocr_text", "original_name", "title"]],
                     use_container_width=True, hide_index=True)
