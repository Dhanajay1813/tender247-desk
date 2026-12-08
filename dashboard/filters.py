"""Filter board: one panel of filters (like Tender247's filter panel), written by you, used everywhere.

Saved in config/filters.yaml. Applied to the Shortlist (cards read from saved search pages) and the Dashboard.
Everything starts empty = no limits. Nothing here is pre-filled by the tool.
"""
from __future__ import annotations

import re
from datetime import date

import pandas as pd
import streamlit as st

from common import LAB_WORDS_DEFAULT, filters, found_words, has_word, left_out_reason, save_filters, settings

STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands", "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
]
WORDS = "Words (separated by ;)"
PARTS = {"tenders": "Tenders (new / live)", "results": "Results (bidders, winners)"}


def portals() -> dict[str, list[str]]:
    """Portal name -> words that identify it in a card's text (its name and its web address)."""
    out: dict[str, list[str]] = {}
    for host, name in (settings().get("sources") or {}).items():
        out.setdefault(name, [name]).append(host.split(".")[0])
    return out


def _lines(text: str) -> list[str]:
    return [w.strip() for w in text.replace(",", "\n").splitlines() if w.strip()]


def board() -> None:
    """The Filter board page."""
    f = filters()
    st.title("Filter board")
    st.caption("Write your own words; leave a box empty for no limit. Press **Save filters** at the bottom. "
               "The Shortlist and the Dashboard follow these filters.")

    with st.container(border=True):
        st.markdown("#### What to look for")
        st.caption("One word or phrase per line. **Specific words** count on their own. **Broad words** "
                   "(like *Communication* or *multimeter*) appear in many tenders that are not yours, so they "
                   "only count when the tender also says *lab, trainer, kit, training…* (the lab words below).")
        c1, c2, c3 = st.columns(3)
        kw = c1.text_area("✅ Specific words (count on their own)", "\n".join(f["keywords"]), height=180,
                          help="Words that almost always mean a tender for you: FPGA trainer, 8051, SDR, drone…")
        weak = c2.text_area("🟡 Broad words (count only with a lab word)", "\n".join(f["weak_keywords"] or []),
                            height=180, help="Words that also appear in tenders that are not yours: "
                                             "Communication, Data Acquisition, multimeter, IoT…")
        ex = c3.text_area("⛔ Leave out tenders with these words", "\n".join(f["exclude"]), height=180,
                          help="Any tender with one of these words is left out, even if it has your keywords.")
        with st.expander("Lab words and automatic leave-outs"):
            labs = st.text_area("Lab words (a broad word needs one of these in the same tender)",
                                "\n".join(f["lab_words"] or LAB_WORDS_DEFAULT), height=120)
            c1, c2 = st.columns(2)
            skip_parts = c1.toggle("Leave out spare parts and single chips (part numbers, 'IC SMD', pin counts)",
                                   value=bool(f.get("skip_parts", True)))
            only_india = c2.toggle("Leave out tenders from other countries", value=bool(f.get("only_india", True)))

    with st.container(border=True):
        st.markdown("#### Buyers (your own groups)")
        st.caption("Make groups of buyers you want, with the words that identify them in the buyer name, "
                   "separated by **;** (a name may contain commas). Example: group *Colleges* with words "
                   "*college; university*. Add rows with the + below the table.")
        groups = pd.DataFrame([{"Group": g, WORDS: "; ".join(ws)}
                               for g, ws in (f["buyer_groups"] or {}).items()]
                              or [], columns=["Group", WORDS])
        edited = st.data_editor(groups, num_rows="dynamic", use_container_width=True, hide_index=True,
                                key="groups_editor")
        only = st.toggle("Show only tenders from my buyer groups", value=bool(f["only_buyer_groups"]))

    with st.container(border=True):
        st.markdown("#### Where")
        c1, c2 = st.columns(2)
        states = c1.multiselect("States", STATES, default=[s for s in f["states"] if s in STATES],
                                placeholder="All states")
        p_names = list(portals())
        prt = c2.multiselect("Portals (GeM, CPPP, state e-procurement…)", p_names,
                             default=[p for p in f["portals"] if p in p_names], placeholder="All portals")

    with st.container(border=True):
        st.markdown("#### Type, value and dates")
        c1, c2, c3 = st.columns(3)
        parts = c1.multiselect("Part", list(PARTS), default=[p for p in f["parts"] if p in PARTS],
                               format_func=PARTS.get, placeholder="Both")
        vmin = c2.number_input("Value from (₹)", min_value=0, value=int(f["value_min"] or 0), step=100000)
        vmax = c3.number_input("Value up to (₹, 0 = no limit)", min_value=0, value=int(f["value_max"] or 0),
                               step=100000)
        c1, c2 = st.columns(2)
        dfrom = c1.date_input("Closing date from", value=_d(f["closing_from"]), format="DD/MM/YYYY")
        dto = c2.date_input("Closing date to", value=_d(f["closing_to"]), format="DD/MM/YYYY")
        st.caption("Value and dates are checked on filed tenders (Dashboard). Cards on search pages are "
                   "checked by keywords, buyers, states, portals and part.")

    with st.container(border=True):
        st.markdown("#### My competitors")
        st.caption("Company names you want to keep an eye on, one per line (as they appear in bidder lists; "
                   "'Pvt Ltd' and 'Private Limited' count as the same). They show on the Dashboard → **Competitors** "
                   "tab and are left out of **Dealer candidates**. They do not filter tenders.")
        comp = st.text_area("Competitors", "\n".join(f["competitors"]), height=110, label_visibility="collapsed")

    _safety_check({**f, "keywords": _lines(kw), "weak_keywords": _lines(weak), "exclude": _lines(ex),
                   "lab_words": _lines(labs), "skip_parts": skip_parts, "only_india": only_india})

    c1, c2, _ = st.columns([1, 1, 3])
    if c1.button("Save filters", type="primary", use_container_width=True):
        bg = {}
        for _, row in edited.iterrows():
            name = str(row.get("Group") or "").strip()
            words = [w.strip() for w in re.split(r"[;\n]", str(row.get(WORDS) or "")) if w.strip()]
            if name and words:
                bg[name] = words
        save_filters({"keywords": _lines(kw), "weak_keywords": _lines(weak), "exclude": _lines(ex),
                      "lab_words": _lines(labs), "skip_parts": skip_parts, "only_india": only_india,
                      "buyer_groups": bg,
                      "only_buyer_groups": only, "states": states, "portals": prt, "parts": parts,
                      "value_min": vmin, "value_max": vmax,
                      "closing_from": dfrom.isoformat() if dfrom else None,
                      "closing_to": dto.isoformat() if dto else None,
                      "competitors": [w.strip() for w in comp.splitlines() if w.strip()]})
        from collector.runfile import write_config
        write_config()                          # the T247 Run extension uses the same keywords
        st.success("Saved. The Shortlist and Dashboard now use these filters.")
    if c2.button("Clear all", use_container_width=True):
        save_filters({"competitors": f["competitors"]})
        st.rerun()


def _safety_check(new: dict) -> None:
    """Before saving: would these words hide tenders you marked 👍 on the Today page?"""
    from dashboard.feedback import check, load, short
    fb = load()
    if fb.empty:
        st.caption("🛡️ Safety check: mark tenders 👍 / 👎 on the **Today** page, and this box will tell you if a "
                   "change here would hide tenders you found useful.")
        return
    r = check(new, fb)
    if len(r["lost"]):
        st.error(f"🛡️ Safety check: with these words, **{len(r['lost'])} of the {r['yes']} tenders you marked 👍 "
                 "would be hidden**. Check the words before saving:")
        for t in r["lost"]["card_text"].head(5):
            st.markdown(f"- {short(t)}")
    else:
        st.success(f"🛡️ Safety check: all {r['yes']} tenders you marked 👍 still match. "
                   f"{r['caught']} of the {r['no']} you marked 👎 are left out.")


def _d(v) -> date | None:
    try:
        return date.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


def summary(f: dict | None = None) -> str:
    """One line describing the active filters."""
    f = f or filters()
    bits = []
    if f["keywords"]:
        bits.append("keywords: " + ", ".join(f["keywords"][:5]) + ("…" if len(f["keywords"]) > 5 else ""))
    if f["only_buyer_groups"] and f["buyer_groups"]:
        bits.append("buyers: " + ", ".join(f["buyer_groups"]))
    if f["states"]:
        bits.append(f"{len(f['states'])} state(s)")
    if f["portals"]:
        bits.append("portals: " + ", ".join(f["portals"]))
    if f["parts"]:
        bits.append(" + ".join(f["parts"]))
    if f["exclude"]:
        bits.append(f"leaving out {len(f['exclude'])} word(s)")
    return "Filters: " + ("; ".join(bits) if bits else "none (showing everything)")


def _common(df: pd.DataFrame, text: pd.Series, f: dict) -> pd.Series:
    keep = pd.Series(True, index=df.index)
    if f["keywords"] or f["weak_keywords"]:
        keep &= text.map(lambda t: bool(found_words(t, f)))
    keep &= text.map(lambda t: not left_out_reason(t, f))
    if f["only_buyer_groups"] and f["buyer_groups"]:
        keep &= df["buyer_type"] != "Other"
    if f["parts"] and "stream" in df:
        keep &= df["stream"].isin(f["parts"])
    return keep


def apply_cards(df: pd.DataFrame, f: dict | None = None) -> pd.DataFrame:
    """Filter shortlist cards (columns: card_text, stream, buyer_type)."""
    f = f or filters()
    if df.empty:
        return df
    text = df["card_text"].fillna("")
    keep = _common(df, text, f)
    if f["states"]:
        keep &= text.map(lambda t: has_word(t, f["states"]))
    if f["portals"]:
        words = [w for p in f["portals"] for w in portals().get(p, [p])]
        keep &= text.map(lambda t: has_word(t, words))
    return df[keep]


def apply_tenders(df: pd.DataFrame, f: dict | None = None) -> pd.DataFrame:
    """Filter filed tenders (columns: title, buyer, state, source, value, closing_date, stream, buyer_type)."""
    f = f or filters()
    if df.empty:
        return df
    text = (df["title"].fillna("") + " " + df["buyer"].fillna(""))
    keep = _common(df, text, f)
    if f["states"]:
        keep &= df["state"].fillna("").map(lambda s: has_word(s, f["states"]))
    if f["portals"]:
        keep &= df["source"].isin(f["portals"])
    if f["value_min"]:
        keep &= df["value"].fillna(0) >= f["value_min"]
    if f["value_max"]:
        keep &= df["value"].fillna(0) <= f["value_max"]
    if f["closing_from"]:
        keep &= df["closing_date"].fillna("") >= str(f["closing_from"])
    if f["closing_to"]:
        keep &= df["closing_date"].fillna("9999") <= str(f["closing_to"])
    return df[keep]
