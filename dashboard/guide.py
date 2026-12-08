"""Start here: the daily routine in 3 steps (for anyone, no training needed), then the one-time setup."""
from __future__ import annotations

import streamlit as st

from collector.runfile import EXTENSION_DIR
from common import filters, settings


def show() -> None:
    st.title("Start here")
    st.markdown("Tender247 Desk collects tenders and results from **Tender247** and shows **who bid, at what price "
                "and who won**. You browse Tender247 in your own Chrome; the app reads what you save.")

    st.header("Every day (about 15 minutes)")
    links = settings()["tender247"]["streams"]
    with st.container(border=True):
        st.markdown("### 1️⃣ Switch on Watch")
        st.markdown("In the **left sidebar** turn on **Watch Downloads**. Leave this app open the whole time.")
    with st.container(border=True):
        st.markdown("### 2️⃣ New tenders: save each list page")
        st.link_button("Open Tenders in Chrome", links["tenders"]["list_url"])
        st.markdown("In Chrome click **Active Tenders** (not *Today*) → your **Profile Query**. On **each page** of "
                    "the list press **Ctrl+S** → **Webpage, Complete** → **Save**. A pop-up says *Page 1 done*: go "
                    "to the next page and press **Ctrl+S** again, until the last page.")
    with st.container(border=True):
        st.markdown("### 3️⃣ Results: press Start")
        st.link_button("Open Results in Chrome", links["results"]["list_url"])
        st.markdown("On the Results list press **Start** in the **T247 Run** box (bottom right). It opens the "
                    "bidder list of every result that matches your keywords and files it here by itself. It "
                    "stops by itself. If Tender247 shows a security check, it stops: tell Dhananjay.")
    with st.container(border=True):
        st.markdown("### 4️⃣ Teach the app (1 minute)")
        st.markdown("On **Today**, in the first column of the list, mark tenders **👍 Useful** or **👎 Not for us**. "
                    "The app shows how accurate it is and suggests words to leave out: one click adds them.")
    st.success("Done. **Today** = live tenders closing soon. **Analytics** = charts and findings (click a state bar "
               "to filter). **Dashboard** = bidders, dealer candidates, prices, competitors. Excel files are in the "
               "sorted folders (Today → *Open the folders*).")

    st.header("Sometimes")
    with st.container(border=True):
        st.markdown("- **A tender looks interesting:** open it in Chrome (from Today or Collect), press **Ctrl+S**. "
                    "For a result, also click **Download All Documents**: GeM result PDFs give prices and ranks. "
                    "With Watch on it is filed about a minute later.\n"
                    "- **A result has no bidder list:** Today → *Results missing bidders* tells you which ones and "
                    "what to click.\n"
                    "- **Changing words on the Filter board:** the green/red *Safety check* box tells you before "
                    "saving if the change would hide tenders you marked 👍.\n"
                    "- **Look up a bidder:** Collect → Step 6 (Company Profile page, then phone and address).\n"
                    "- **Tender247 logged you out:** log in again in Chrome. The app does not need the password.")

    st.header("Once (setup)")
    f = filters()
    with st.container(border=True):
        st.markdown(f"### {'✅' if f['keywords'] else '⬜'} Filter board")
        st.markdown("Open **Filter board**: **specific words** (FPGA trainer, SDR…), **broad words** (Communication, "
                    "IoT… they only count in lab/trainer tenders), words to leave out, **buyer groups**, states, and "
                    "**My competitors**. Press **Save filters**.")
    with st.container(border=True):
        st.markdown("### ⬜ T247 Run in Chrome")
        st.markdown("Chrome → type **chrome://extensions** → turn on **Developer mode** (top right) → "
                    "**Load unpacked** → choose this folder:")
        st.code(str(EXTENSION_DIR), language=None)
        st.markdown("Reload the Tender247 Results tab. The first time Chrome asks to **download multiple files**: "
                    "click **Allow**.")

    st.caption("Good to know: the app never logs in to Tender247 and never clicks there by itself, except the "
               "T247 Run button you start. Nothing is ever deleted: tenders that don't match go to Not_matching.")
