"""Analytics: a Power BI-style page. Slicers on top, headline numbers, findings written for you, and charts.

Click a bar in "Results by state" to filter every other chart to that state (click empty space to clear).
Everything follows your Filter board unless you switch it off.
"""
from __future__ import annotations

from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from collector.cardinfo import parse_card
from common import all_keywords, buyer_type, db, filters, keywords
from dashboard import insights
from dashboard.filters import apply_cards, apply_tenders

# Reference palette, dark-mode steps (dataviz skill: references/palette.md): blue = slot 1, orange = slot 2,
# sequential = one blue ramp, dark (low) to light (high) on the dark surface.
BLUE, ORANGE = "#338ced", "#e76624"
SEQ = ["#0f4a96", "#2370cd", "#519ced", "#9dc8f7"]
GRID = "#3a3a3a"
H = 300
# Axis labels in Indian units: 20k, 1 L, 10 L, 1 Cr
INR = ("datum.value >= 1e7 ? format(datum.value / 1e7, '~r') + ' Cr' : datum.value >= 1e5 ? "
       "format(datum.value / 1e5, '~r') + ' L' : format(datum.value / 1e3, '~r') + 'k'")


def _load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    con = db()
    t = pd.read_sql("SELECT * FROM tenders", con)
    b = pd.read_sql("SELECT * FROM bids", con)
    s = pd.read_sql("SELECT s.*, CASE WHEN t.tender_id IS NULL THEN 'to open' ELSE 'filed' END AS status "
                    "FROM shortlist s LEFT JOIN tenders t ON t.tender_id=s.tender_id WHERE s.stream='tenders'", con)
    con.close()
    return t, b, s


def _style(chart: alt.Chart) -> alt.Chart:
    return chart.configure_axis(gridColor=GRID, domain=False, tickColor=GRID, labelLimit=220, labelFontSize=12) \
        .configure_axisY(labelOverlap=False) \
        .configure_view(strokeWidth=0)


def show() -> None:
    st.title("Analytics")
    t, b, s = _load()
    f = filters()
    kws = all_keywords(f)
    comps = f["competitors"]
    groups = f["buyer_groups"] or {}

    # ---- slicers -----------------------------------------------------------------------------
    use_board = st.toggle("Follow my Filter board", value=True,
                          help="Off = every filed result, also those your Filter board leaves out.")
    if not t.empty:
        t["buyer_type"] = [buyer_type(x, y, groups) for x, y in zip(t["buyer"], t["title"])]
        if use_board:
            t = apply_tenders(t)
            t = t[t["category"] != "Not_matching"]
    rf = insights.results_frame(t, b, None, comps)
    if not s.empty:
        s["buyer_type"] = [buyer_type(x, groups=groups) for x in s["card_text"]]
    live = insights.live_matches(apply_cards(s) if (use_board and not s.empty) else s)
    if not live.empty:
        live["Buyer group"] = live["tender_id"].map(dict(zip(s["tender_id"], s["buyer_type"])))
        live["Words"] = live["Your words"].map(lambda w: [x.strip() for x in str(w).split(",") if x.strip()])

    states = sorted((set(rf["State"]) if not rf.empty else set()) |
                    (set(live["State"].dropna()) if not live.empty else set()))
    groups = sorted(set(rf["Buyer group"]) if not rf.empty else set())
    years = sorted([int(y) for y in rf["Year"].dropna().unique()], reverse=True) if not rf.empty else []
    c1, c2, c3, c4 = st.columns(4)
    pick_states = c1.multiselect("State", states, placeholder="All states")
    pick_groups = c2.multiselect("Buyer group", groups, placeholder="All buyer groups")
    pick_words = c3.multiselect("Keyword", kws, placeholder="All your keywords")
    pick_years = c4.multiselect("Result year", years, placeholder="All years")

    clicked = st.session_state.get("an_state")
    if clicked:
        cc1, cc2 = st.columns([4, 1])
        cc1.info(f"Filtered by clicking: **{clicked}**")
        if cc2.button("Clear", use_container_width=True):
            st.session_state.pop("an_state")
            st.rerun()

    def _f(df: pd.DataFrame, with_click: bool = True) -> pd.DataFrame:
        if df.empty:
            return df
        keep = pd.Series(True, index=df.index)
        sts = pick_states + ([clicked] if (with_click and clicked) else [])
        if sts:
            keep &= df["State"].isin(sts)
        if pick_groups and "Buyer group" in df:
            keep &= df["Buyer group"].isin(pick_groups)
        if pick_words:
            keep &= df["Words"].map(lambda ws: any(w in ws for w in pick_words))
        if pick_years and "Year" in df:
            keep &= df["Year"].isin(pick_years)
        return df[keep]

    r = _f(rf)
    lv = _f(live) if not live.empty else live
    bb = b[b["tender_id"].isin(r["tender_id"])] if not r.empty else b.iloc[0:0]

    # ---- headline numbers ----------------------------------------------------------------------
    soon = lv[lv["Days left"].fillna(99) <= 7] if not lv.empty else lv
    k = st.columns(7)
    k[0].metric("Live matches", len(lv))
    k[1].metric("Close in 7 days", len(soon))
    k[2].metric("Results", len(r))
    k[3].metric("Companies", bb["bidder"].nunique())
    vals = r["Value"].dropna() if not r.empty else pd.Series(dtype=float)
    k[4].metric("Typical result value", _money(vals.median() if len(vals) else 0),
                help=f"The middle value of {len(vals)} results (all together: {_money(vals.sum())}). The middle "
                     "is used because one very large result would distort an average or total.")
    k[5].metric("Bidders / result", f"{r.loc[r['Bidders'] > 0, 'Bidders'].mean():.1f}" if len(r) else "–",
                help="Average number of companies on a result's bidder list")
    gap = r["L2 gap %"].dropna() if not r.empty else pd.Series(dtype=float)
    k[6].metric("Runner-up gap", f"{gap.median():.0f} %" if len(gap) else "–",
                help="How far the 2nd-lowest bid typically is above the winner")

    with st.container(border=True):
        st.markdown("#### What the data says")
        st.markdown("\n".join(f"- {x}" for x in insights.auto_insights(r, bb, lv, comps)))

    if r.empty and lv.empty:
        st.info("Nothing to show for these filters.")
        return

    # ---- charts --------------------------------------------------------------------------------
    left, right = st.columns(2)
    with left:
        st.markdown("**Results by state** · click a bar to filter everything")
        base = _f(rf, with_click=False)
        if not base.empty:
            by = base.groupby("State").agg(Results=("tender_id", "count"), Value=("Value", "sum")).reset_index()
            sel = alt.selection_point(name="pick", fields=["State"])
            ch = alt.Chart(by).mark_bar(cornerRadiusEnd=4, size=14).encode(
                x=alt.X("Results:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")),
                y=alt.Y("State:N", sort="-x", title=None),
                color=alt.condition(sel, alt.value(BLUE), alt.value("#2b3a4f")),
                tooltip=["State", "Results", alt.Tooltip("Value:Q", title="Awarded ₹", format=",.0f")],
            ).add_params(sel).properties(height=alt.Step(28))
            ev = st.altair_chart(_style(ch), use_container_width=True, on_select="rerun", key="an_state_chart")
            picked = (ev or {}).get("selection", {}).get("pick") or []
            new = picked[0].get("State") if picked else None
            if new != st.session_state.get("an_state") and (new or picked == []):
                if new:
                    st.session_state["an_state"] = new
                else:
                    st.session_state.pop("an_state", None)
                st.rerun()
    with right:
        st.markdown("**Top bidders** · won and lost")
        if not bb.empty:
            g = bb.groupby("bidder").agg(Won=("is_winner", "sum"), Bids=("tender_id", "nunique")).reset_index()
            g["Lost"] = g["Bids"] - g["Won"]
            g = g.sort_values(["Bids", "Won"], ascending=False).head(15)
            g["Competitor"] = g["bidder"].map(lambda n: "yes" if _is_comp(n, comps) else "")
            long = g.melt(id_vars=["bidder", "Bids", "Competitor"], value_vars=["Won", "Lost"], var_name="Result",
                          value_name="Count")
            ch = alt.Chart(long).mark_bar(size=12, stroke="#191919", strokeWidth=2).encode(
                x=alt.X("Count:Q", title=None, stack="zero", axis=alt.Axis(tickMinStep=1, format="d")),
                y=alt.Y("bidder:N", sort=alt.EncodingSortField("Bids", order="descending"), title=None),
                color=alt.Color("Result:N", scale=alt.Scale(domain=["Won", "Lost"], range=[BLUE, ORANGE]),
                                legend=alt.Legend(orient="top", title=None)),
                order=alt.Order("Result:N", sort="descending"),
                tooltip=[alt.Tooltip("bidder:N", title="Company"), "Result", "Count", "Bids",
                         alt.Tooltip("Competitor:N", title="Your competitor")],
            ).properties(height=alt.Step(28))
            st.altair_chart(_style(ch), use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.markdown("**Results per month**")
        m = r.dropna(subset=["Month"]) if not r.empty else r
        if not m.empty:
            by = m.groupby("Month").size().reset_index(name="Results")
            ch = alt.Chart(by).mark_bar(cornerRadiusEnd=4, size=10, color=BLUE).encode(
                x=alt.X("Month:T", title=None, timeUnit="yearmonth", axis=alt.Axis(format="%b %y", tickCount="month",
                                                                                     labelAngle=-40)),
                y=alt.Y("Results:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")),
                tooltip=[alt.Tooltip("Month:T", format="%B %Y"), "Results"]).properties(height=H)
            st.altair_chart(_style(ch), use_container_width=True)
    with right:
        st.markdown("**Competition** · how many companies bid per result")
        if not r.empty:
            by = r[r["Bidders"] > 0].groupby("Bidders").size().reset_index(name="Results")
            ch = alt.Chart(by).mark_bar(cornerRadiusEnd=4, size=14, color=BLUE).encode(
                x=alt.X("Bidders:O", title="Bidders on the result"),
                y=alt.Y("Results:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")),
                tooltip=["Bidders", "Results"]).properties(height=H)
            st.altair_chart(_style(ch), use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.markdown("**Typical winning price by keyword** · middle value (total bid)")
        if not r.empty:
            ex = r.explode("Words").dropna(subset=["Words", "L1"])
            if not ex.empty:
                by = ex.groupby("Words").agg(Middle=("L1", "median"), Lowest=("L1", "min"), Highest=("L1", "max"),
                                             Results=("tender_id", "nunique")).reset_index()
                by = by.sort_values("Results", ascending=False).head(15)
                y = alt.Y("Words:N", sort=alt.EncodingSortField("Middle", order="descending"), title=None)
                xs = alt.Scale(type="log")
                tip = [alt.Tooltip("Words:N", title="Keyword"), "Results",
                       alt.Tooltip("Middle:Q", format=",.0f", title="Middle ₹"),
                       alt.Tooltip("Lowest:Q", format=",.0f", title="Lowest ₹"),
                       alt.Tooltip("Highest:Q", format=",.0f", title="Highest ₹")]
                rng = alt.Chart(by).mark_rule(strokeWidth=2, color="#5a6b85").encode(
                    x=alt.X("Lowest:Q", scale=xs, title="Winning price ₹ (line = lowest to highest, dot = middle)",
                            axis=alt.Axis(labelExpr=INR, tickCount=6, grid=False)), x2="Highest:Q", y=y, tooltip=tip)
                dot = alt.Chart(by).mark_point(filled=True, size=90, color=BLUE, stroke="#191919", strokeWidth=2) \
                    .encode(x=alt.X("Middle:Q", scale=xs), y=y, tooltip=tip)
                ch = (rng + dot).properties(height=alt.Step(28))
                st.altair_chart(_style(ch), use_container_width=True)
    with right:
        st.markdown("**Live tenders closing** · next 30 days")
        if not lv.empty:
            d = lv.dropna(subset=["Closes"]).copy()
            d["Closes"] = pd.to_datetime(d["Closes"])
            d = d[(d["Closes"] >= pd.Timestamp(date.today())) &
                  (d["Closes"] <= pd.Timestamp(date.today()) + pd.Timedelta(days=30))]
            if not d.empty:
                by = d.groupby("Closes").size().reset_index(name="Tenders")
                ch = alt.Chart(by).mark_bar(cornerRadiusEnd=4, size=10, color=BLUE).encode(
                    x=alt.X("Closes:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=-40)),
                    y=alt.Y("Tenders:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")),
                    tooltip=[alt.Tooltip("Closes:T", format="%a %d %b"), "Tenders"]).properties(height=H)
                st.altair_chart(_style(ch), use_container_width=True)

    st.markdown("**Where each product is bought** · results by state and keyword")
    if not r.empty:
        ex = r.explode("Words").dropna(subset=["Words"])
        if not ex.empty:
            hm = ex.groupby(["State", "Words"]).size().reset_index(name="Results")
            ch = alt.Chart(hm).mark_rect(cornerRadius=3, stroke="#191919", strokeWidth=2).encode(
                x=alt.X("Words:N", title=None, axis=alt.Axis(labelAngle=-35, orient="top", labelOverlap=False)),
                y=alt.Y("State:N", title=None),
                color=alt.Color("Results:Q", scale=alt.Scale(range=SEQ), legend=alt.Legend(title="Results")),
                tooltip=["State", alt.Tooltip("Words:N", title="Keyword"), "Results"],
            ).properties(height=alt.Step(26))
            st.altair_chart(_style(ch), use_container_width=True)

    with st.expander("Table view and Excel"):
        tab1, tab2 = st.tabs(["Results", "Live tenders"])
        rv = r.assign(Words=r["Words"].map(", ".join)) if not r.empty else r
        with tab1:
            st.dataframe(rv.drop(columns=["Month"], errors="ignore"), hide_index=True, use_container_width=True,
                         column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open"),
                                        "Date": st.column_config.DateColumn(format="DD MMM YYYY")})
        lview = lv.drop(columns=["Words"], errors="ignore") if not lv.empty else lv
        with tab2:
            st.dataframe(lview, hide_index=True, use_container_width=True,
                         column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open")})
        st.download_button("⬇ Download as Excel", insights.excel_bytes({
            "Results": rv.drop(columns=["Month"], errors="ignore"), "Live tenders": lview,
            "Bidders": bb}), "tender247_analytics.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _is_comp(name: str, comps: list[str]) -> bool:
    from collector.company import company_key
    k = company_key(name)
    return any(k == company_key(c) or k.startswith(company_key(c) + " ") for c in comps)


def _money(v: float) -> str:
    """₹ in Indian units: 1.2 Cr, 45 L."""
    v = float(v or 0)
    if v >= 1e7:
        return f"₹ {v / 1e7:.1f} Cr"
    if v >= 1e5:
        return f"₹ {v / 1e5:.1f} L"
    return f"₹ {v:,.0f}"
