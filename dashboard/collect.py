"""Collect page: you browse Tender247 in your own Chrome; this page reads, filters and sorts what you saved.

The tool never opens or downloads from Tender247 itself (Tender247's security check blocks robots and
automated access is a paid service). Links here open in your normal Chrome, with your own login.
"""
from __future__ import annotations

import re
import subprocess
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

from collector.importer import AUTO, NOT_MATCHING
from collector import company, runfile
from collector.pickup import _cfg, find_new, pickup
from urllib.parse import quote_plus

from common import ROOT, all_keywords, buyer_type, db, filters, found_words, keywords, matched_words, settings
from dashboard.filters import apply_cards, summary


def _run(step: list[str]) -> tuple[bool, str]:
    r = subprocess.run([sys.executable, *step], cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def show() -> None:
    cfg = settings()
    st.title("Collect")
    st.caption("You browse Tender247 in your own Chrome. This page reads, filters and sorts what you save. "
               "New here? Open **Start here** in the sidebar first.")
    st.info(summary() + "  ·  change them on the **Filter board** page.")

    # ---- Step 1: open your Profile Query ------------------------------------------------
    st.subheader("Step 1 · Open your Profile Query on Tender247")
    streams = cfg["tender247"]["streams"]
    c1, c2 = st.columns(2)
    c1.link_button("Open Results in Chrome (bidders, winners)", streams["results"]["list_url"],
                   use_container_width=True)
    c2.link_button("Open Tenders in Chrome (new / live)", streams["tenders"]["list_url"], use_container_width=True)
    st.markdown("In Chrome, click **Profile Query** and pick your query. No need to type keywords there: "
                "the app checks every tender against your **Filter board** keywords by itself.")
    kws = all_keywords()

    # ---- Step 2: go through the search pages --------------------------------------
    st.subheader("Step 2 · Go through the search pages")
    st.markdown("Turn on **Watch Downloads** (top of the left sidebar; it keeps working on every page). Then on "
                "**each page** of your Profile Query list press **Ctrl+S** → *Webpage, Complete* → Save (to "
                "Downloads). A pop-up tells you when to go to the next page.")
    if not st.session_state.get("watch_on"):
        st.warning("Watch is off: turn on **Watch Downloads** in the sidebar.")
    if st.button("New search (page count back to 1)"):
        st.session_state["pages_done"] = 0
        st.session_state.pop("last_page", None)
    if st.session_state.get("last_page"):
        st.success(st.session_state["last_page"] + "  \n**Go to the next page and press Ctrl+S.**")
    _runner_step()

    # ---- Step 3: shortlist ------------------------------------------------------
    st.subheader("Step 3 · Your shortlist")
    _shortlist()

    # ---- Step 4: save the tenders you want ------------------------------------------------
    st.subheader("Step 4 · Save the tenders you want")
    st.markdown("In the shortlist above, click **Open in Chrome**. On the tender's page press **Ctrl+S** → "
                "*Webpage, Complete* → Save. *Optional:* **Download All Documents** for its PDFs/BOQ (GeM result "
                "PDFs give bidders, prices and ranks too). With **Watch** on it is filed by itself about a minute "
                "later.")
    with st.expander("Have a Tender247 link from somewhere else? (optional)"):
        link = st.text_input("Paste it here", placeholder="https://www.tender247.com/auth/result/...")
        if link.strip().startswith("https://www.tender247.com/"):
            st.link_button("Open in Chrome", link.strip())

    # ---- Step 5: pick up, filter and sort ------------------------------------------------
    st.subheader("Step 5 · Pick up, filter and sort (only if Watch was off)")
    p = _cfg()
    pages, zips = find_new(p["downloads_dir"], p["max_age_hours"])
    st.write(f"Waiting in **{p['downloads_dir']}**: {len(pages)} saved tender page(s), {len(zips)} ZIP(s) "
             f"(last {p['max_age_hours']:g} h)")
    st.caption("Each tender is sorted by itself into **data/tenders/<Buyer group>/<State>/<Results or Tenders>/"
               f"<Year>/**, by your Filter board. Tenders that don't match your filters go to **{NOT_MATCHING}** "
               "(kept, never deleted, and hidden on the Dashboard).")
    keyword = st.selectbox("Found with keyword (optional)", ["(none)", *kws])
    if st.button("Pick up, filter and sort", type="primary", disabled=not (pages or zips)):
        started = datetime.now().isoformat(timespec="seconds")
        with st.status("Working…", expanded=True) as s:
            try:
                log = pickup(AUTO, None if keyword == "(none)" else keyword)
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

    # ---- Step 6: look up bidders -------------------------------------------------------
    st.subheader("Step 6 · Look up bidders")
    _companies_step()


def _shortlist() -> None:
    con = db()
    df = pd.read_sql("SELECT s.tender_id, s.stream, s.card_text, s.url, s.seen_at, "
                     "CASE WHEN t.tender_id IS NULL THEN 'to open' ELSE 'filed' END AS status "
                     "FROM shortlist s LEFT JOIN tenders t ON t.tender_id = s.tender_id ORDER BY s.seen_at DESC", con)
    con.close()
    if df.empty:
        st.caption("Empty. Tenders from the search pages you save (step 2) appear here.")
        return
    groups = filters()["buyer_groups"] or {}
    df["buyer_type"] = [buyer_type(t, groups=groups) for t in df["card_text"]]
    hits = apply_cards(df)
    todo = hits[hits["status"] == "to open"]
    st.write(f"**{len(hits)}** of {len(df)} tenders read match your filters · **{len(todo)}** still to open and save.")
    c1, c2 = st.columns(2)
    show_filed = c1.checkbox("Show filed ones too")
    show_all = c2.checkbox("Ignore filters (show every tender read)")
    view = (df if show_all else hits).copy()
    if not show_filed:
        view = view[view["status"] == "to open"]
    fb = filters()
    view["words"] = [", ".join(found_words(t, fb)) for t in view["card_text"]]
    view["score"] = view["words"].map(lambda w: len([x for x in w.split(", ") if x]))
    view = view.sort_values("score", ascending=False, kind="stable")
    if st.toggle("Highlighted view (your words marked)", value=True):
        for _, r in view.head(60).iterrows():
            with st.container(border=True):
                st.markdown(f"**{r['tender_id']}** · score {r['score']} · {r['buyer_type']} · {r['status']} · "
                            f"[Open in Chrome]({r['url']})")
                st.markdown(highlight(r["card_text"], all_keywords(fb)))
        if len(view) > 60:
            st.caption(f"Showing the top 60 of {len(view)}. Turn off the highlighted view to see all in a table.")
        return
    st.dataframe(view[["tender_id", "score", "words", "buyer_type", "card_text", "url", "status"]], hide_index=True,
                 use_container_width=True,
                 column_config={"url": st.column_config.LinkColumn("Open", display_text="Open in Chrome"),
                                "score": st.column_config.NumberColumn("Score", help="How many of your words it has"),
                                "words": "Your words found",
                                "buyer_type": "Buyer group",
                                "card_text": st.column_config.TextColumn("What the list showed", width="large")})


MD_SPECIAL = re.compile(r"([\\`*_\[\]$<>#|~])")


def highlight(text: str, words: list[str]) -> str:
    """The text with your words marked in orange (whole words, any case), safe to show as Markdown."""
    safe = MD_SPECIAL.sub(r"\\\1", str(text or ""))
    pats = [r"\s+".join(re.escape(MD_SPECIAL.sub(r"\\\1", p)) for p in str(w).split())
            for w in sorted(words, key=len, reverse=True) if str(w).strip()]
    if not pats:
        return safe
    rx = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(pats) + r")(?![A-Za-z0-9])", re.I)
    return rx.sub(lambda m: f":orange-background[**{m.group(1)}**]", safe)


def _just_filed(since: str | None) -> None:
    """The last few filed items, so you can check buyer/state/bidders came through."""
    con = db()
    q = ("SELECT tender_id, stream, category AS sorted_into, keyword, buyer, state, value, title, "
         "(SELECT COUNT(*) FROM bids b WHERE b.tender_id=t.tender_id) AS bidders, "
         "(SELECT bidder FROM bids b WHERE b.tender_id=t.tender_id AND is_winner=1 LIMIT 1) AS winner, folder "
         "FROM tenders t ")
    df = pd.read_sql(q + ("WHERE fetched_at >= ? " if since else "") + "ORDER BY fetched_at DESC LIMIT 10",
                     con, params=(since,) if since else None)
    con.close()
    st.markdown("**Just filed**" if since else "**Last filed**")
    if df.empty:
        st.caption("Nothing filed yet.")
        return
    st.dataframe(df, use_container_width=True, hide_index=True)
    empty = [c for c in ("buyer", "state", "value") if df[c].isna().any()]
    if empty:
        st.warning("Some fields came out empty: " + ", ".join(empty) + ". Tell Claude which tender, to fix it.")


def _companies_step() -> None:
    """Step 6: bidders to look up on Company Profile, and the companies already on file."""
    with st.container():
        st.markdown("On Tender247: **Analytics → Company Profile** → search the name (box on the right) → "
                    "open it. Click **View More** until all results show, then **Ctrl+S** → "
                    "*Webpage, Complete* → Save. "
                    "With **Watch** on it is filed by itself; otherwise click the button below.")
        c1, c2 = st.columns(2)
        c1.link_button("Open Company Profile in Chrome", settings()["company_profile"]["url"],
                       use_container_width=True)
        if c2.button("Read saved company pages", use_container_width=True):
            for r in company.process_new() or [{"file": "-", "name": None}]:
                st.write(company.summary_line(r) if r["file"] != "-" else "No company pages saved in Downloads.")
        if st.session_state.get("last_company"):
            st.caption("Last saved: " + st.session_state["last_company"])
        st.caption("Phone and address: search the company on Google (Search link), type them into the table, "
                   "then click **Save phone and address**.")
        todo = pd.DataFrame(company.to_look_up())
        st.markdown(f"**Bidders to look up** ({len(todo)}) - from result pages and saved company profiles. "
                    "Click a name cell and press Ctrl+C to copy it.")
        if not todo.empty:
            _contact_editor(todo, "bidder", "todo", {"seen_in": "Seen in (tenders)"})
        con = db()
        have = pd.read_sql("SELECT name, participated_n AS participated, awarded_n AS awarded, lost_n AS lost, "
                           "l1_n AS l1, awarded_value, results_total, "
                           "(SELECT COUNT(*) FROM company_results r WHERE r.key=c.key) AS results_read, saved_at "
                           "FROM companies c ORDER BY saved_at DESC", con)
        con.close()
        st.markdown(f"**Companies on file** ({len(have)})")
        if not have.empty:
            _contact_editor(have, "name", "have", {})


def _contact_editor(df: pd.DataFrame, name_col: str, key: str, labels: dict) -> None:
    """A table where only Phone and Address can be typed in, with a Save button."""
    known = company.contacts()
    df = df.copy()
    keys = [company.company_key(n) for n in df[name_col]]
    df.insert(1, "phone", [known.get(k, {}).get("phone", "") for k in keys])
    df.insert(2, "address", [known.get(k, {}).get("address", "") for k in keys])
    df["google"] = [f"https://www.google.com/search?q={quote_plus(n)}" for n in df[name_col]]
    edited = st.data_editor(
        df, hide_index=True, use_container_width=True, key=f"contacts_{key}",
        disabled=[c for c in df.columns if c not in ("phone", "address")],
        column_config={**labels, "phone": st.column_config.TextColumn("Phone"),
                       "address": st.column_config.TextColumn("Address", width="large"),
                       "google": st.column_config.LinkColumn("Google", display_text="Search")})
    if st.button("Save phone and address", key=f"save_{key}"):
        n = 0
        for (_, old), (_, new) in zip(df.iterrows(), edited.iterrows()):
            if (old["phone"], old["address"]) != (new["phone"] or "", new["address"] or ""):
                company.save_contact(new[name_col], new["phone"] or "", new["address"] or "")
                n += 1
        if n:
            st.success(f"Saved {n} compan{'y' if n == 1 else 'ies'}.")
        else:
            st.info("Nothing changed.")


def _runner_step() -> None:
    """The T247 Run extension: how to install it once, how to use it, and bidders by state."""
    runfile.write_config()
    st.markdown("#### Faster for Results: the **T247 Run** button in Chrome")
    st.markdown("On the Results list press **Start** (box at the bottom right). For every result that matches your "
                "keywords it opens **LIST OF BIDDERS**, copies it and closes it, then scrolls for the next 20. "
                "Keep **Watch** on: each page is filed here by itself.")
    r = settings().get("runner") or {}
    st.caption(f"Opens bidders only for results with a score of at least **{r.get('min_score', 1)}** (how many of "
               "your words they contain; change `min_score` in config/settings.yaml). "
               f"Pace: {r.get('click_gap_seconds', 5)} s before every click, a {r.get('batch_pause_seconds', 120)} s "
               f"rest every {r.get('pages_per_batch', 5)} pages, at most {r.get('max_pages', 25)} pages per run. "
               "It stops by itself on any security check. Uses your Filter board keywords.")
    if not all_keywords():
        st.warning("Add your keywords on the **Filter board** first: T247 Run only opens bidders of matching results.")
    with st.expander("Install T247 Run in Chrome (once)"):
        st.markdown("1. In Chrome open **chrome://extensions** (type it in the address bar).\n"
                    "2. Turn on **Developer mode** (top right).\n"
                    "3. Click **Load unpacked** and choose this folder:")
        st.code(str(runfile.EXTENSION_DIR), language=None)
        st.markdown("4. Reload the Tender247 Results tab. The **T247 Run** box appears at the bottom right.\n"
                    "5. The first time, Chrome asks to **download multiple files** from tender247.com: click **Allow**.")
    if st.session_state.get("last_run"):
        st.success(st.session_state["last_run"])
    df = runfile.bidders_by_state()
    st.markdown(f"#### Bidders by state ({df['Bidder'].nunique() if not df.empty else 0} companies, "
                f"{df['Result'].nunique() if not df.empty else 0} results)")
    if df.empty:
        st.info("Nothing yet. Bidders appear here after a T247 Run (or saved result pages).")
        return
    states = sorted(x for x in df["State"].dropna().unique())
    pick = st.multiselect("States", states, placeholder="All states")
    if pick:
        df = df[df["State"].isin(pick)]
    fb = filters()
    words = {t: found_words(t, fb) for t in df["Tender"].dropna().unique()}
    df.insert(3, "Score", df["Tender"].map(lambda t: len(words.get(t, []))))
    df.insert(4, "Your words", df["Tender"].map(lambda t: ", ".join(words.get(t, []))))
    df = df.drop(columns=["Keyword"]).sort_values(["State", "Score"], ascending=[True, False], kind="stable")
    st.dataframe(df, hide_index=True, use_container_width=True,
                 column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open"),
                                "Value": st.column_config.NumberColumn(format="₹ %d"),
                                "Rate": st.column_config.NumberColumn(format="₹ %d")})
    from dashboard.insights import excel_bytes
    st.download_button("Download as Excel", excel_bytes({"Bidders by state": df}), "bidders_by_state.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
