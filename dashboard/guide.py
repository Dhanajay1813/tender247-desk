"""Start here: a plain step-by-step guide for a first-time user."""
from __future__ import annotations

import streamlit as st

from common import filters


def show() -> None:
    st.title("Start here")
    st.markdown("Tender247 Desk helps you collect tenders from **Tender247** and see who bid, at what price, "
                "and who won. **You** browse Tender247 in your own Chrome, where you are logged in. "
                "The app reads what you save, filters it, sorts it into folders, and shows it on the Dashboard.")

    f = filters()
    ready = bool(f["keywords"] or f["buyer_groups"] or f["states"] or f["portals"])

    with st.container(border=True):
        st.markdown(f"### {'✅' if ready else '1️⃣'} Once: set up your Filter board")
        st.markdown(
            "Open **Filter board** in the sidebar.\n"
            "- **Keywords:** any words you want, e.g. *drone, IoT lab, trainer kit*.\n"
            "- **Buyer groups:** name a group and give its words, e.g. group *ITI* with words *ITI, Industrial "
            "Training Institute*, or group *Colleges* with *college, university*.\n"
            "- **States, portals, part, value, dates:** pick only what you need. Empty means no limit.\n"
            "- Press **Save filters**.")

    with st.container(border=True):
        st.markdown("### 2️⃣ Log in to Tender247 in your own Chrome")
        st.markdown("Open Google Chrome as usual and log in to Tender247. You only need to do this when "
                    "Tender247 logs you out.")

    with st.container(border=True):
        st.markdown("### 3️⃣ Search and save each page of results")
        st.markdown(
            "Go to **Collect**.\n"
            "1. Press **Open Results in Chrome** (or Tenders), click **Profile Query** and pick your query. "
            "No need to type keywords: the app filters by your Filter board.\n"
            "2. Turn on **Watch for saved pages**.\n"
            "3. On page 1 of the list in Chrome press **Ctrl+S** → choose **Webpage, Complete** → **Save**.\n"
            "4. A pop-up says *Page 1 done*. Go to page 2 in Chrome and press **Ctrl+S** again. Repeat to the last page.\n"
            "5. The **Shortlist** fills up with the tenders that match your Filter board.")

    with st.container(border=True):
        st.markdown("### 4️⃣ Open and save the tenders you want")
        st.markdown(
            "In the Shortlist, click **Open in Chrome** on a tender. On its page press **Ctrl+S** → "
            "**Webpage, Complete** → **Save**. That is enough.\n\n"
            "*Optional:* click **Download All Documents** on the page if you also want its PDFs and BOQ.")

    with st.container(border=True):
        st.markdown("### 5️⃣ Pick up, filter and sort")
        st.markdown(
            "Back in **Collect**, press **Pick up, filter and sort**. The app:\n"
            "- moves what you saved out of Downloads,\n"
            "- checks each tender against your Filter board,\n"
            "- sorts it into `data/tenders/<Buyer group>/<State>/<Results or Tenders>/<Year>/`,\n"
            "- reads buyer, state, value, bidders, prices, ranks and the winner.\n\n"
            "Tenders that don't match go to **Not_matching**: kept, never deleted.")

    with st.container(border=True):
        st.markdown("### 6️⃣ See the results")
        st.markdown("Open **Dashboard**: dealer view (partners, competitors), tenders, bids and documents, "
                    "each with a CSV download.")

    st.caption("Good to know: the app never opens Tender247 by itself and never downloads for you. "
               "Everything comes from pages you save. Files in Downloads older than 12 hours are left alone.")
