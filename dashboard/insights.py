"""The thinking part of the app: what to bid on today, who to call, what prices win, what competitors do.

Plain functions on tables (pandas), used by the Today page and the Dashboard tabs:
  live_matches()      live tenders that match your Filter board, soonest closing first
  dealer_candidates() per state: companies that bid often in your areas but rarely win = people to call
  price_check()       per result: winning (L1) price, how far the others were, and Akademika's price
  word_prices()       per keyword: how many results and the usual winning price
  competitor_watch()  your named competitors: bids, wins, win rate, where
  scorecard()         Akademika's own bids, wins and who beat us
  excel_bytes()       several tables as one Excel file (one sheet each)
"""
from __future__ import annotations

import io
from datetime import date

import pandas as pd

from collector.cardinfo import days_left, parse_card
from collector.company import company_key
from common import load_yaml, matched_words

EMPTY = pd.DataFrame()


def _our_keys() -> set[str]:
    names = load_yaml("dealer_rules.yaml").get("our_company_names") or []
    return {company_key(n) for n in names if n and n != "TODO"}


def _with_keys(bids: pd.DataFrame) -> pd.DataFrame:
    b = bids.copy()
    b["key"] = b["bidder"].fillna("").map(company_key)
    return b


# ---- Today -------------------------------------------------------------------------------------
def live_matches(cards: pd.DataFrame, keywords: list[str], today: date | None = None) -> pd.DataFrame:
    """Live tender cards (already filtered by your board) that have not closed, soonest closing first."""
    if cards.empty:
        return EMPTY
    rows = []
    for _, c in cards[cards["stream"] == "tenders"].iterrows():
        info = parse_card(c["card_text"])
        left = days_left(info["closing_date"], today)
        if left is not None and left < 0:
            continue
        words = matched_words(c["card_text"], keywords)
        rows.append({"Closes": info["closing_date"], "Days left": left, "Score": len(words),
                     "Your words": ", ".join(words), "Value": info["value"], "EMD": info["emd"],
                     "State": info["state"], "City": info["city"], "Tender": c["card_text"],
                     "Status": c.get("status"), "Seen": c.get("seen_at"), "Link": c["url"],
                     "tender_id": c["tender_id"]})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["Days left"] = out["Days left"].astype("Int64")
    return out.sort_values(["Days left", "Score"], ascending=[True, False], na_position="last", kind="stable")


# ---- Dealer candidates -------------------------------------------------------------------------
def dealer_candidates(bids: pd.DataFrame, tenders: pd.DataFrame, competitors: list[str] | None = None,
                      contacts: dict | None = None, rules: dict | None = None) -> pd.DataFrame:
    """One row per state + company that bids often there but rarely wins (not us, not a named competitor)."""
    if bids.empty or tenders.empty:
        return EMPTY
    rules = rules if rules is not None else (load_yaml("dealer_rules.yaml").get("candidates") or {})
    min_bids = int(rules.get("min_bids_in_state", 2))
    max_wr = float(rules.get("max_win_rate", 0.34))
    skip = _our_keys() | {company_key(c) for c in competitors or []}
    b = _with_keys(bids).merge(tenders[["tender_id", "state", "title"]], on="tender_id", how="left")
    b = b[~b["key"].isin(skip) & (b["key"] != "")]
    b["state"] = b["state"].fillna("(state unknown)")
    g = b.groupby(["state", "key"])
    out = pd.DataFrame({
        "Company": g["bidder"].agg(lambda s: s.mode().iat[0]),
        "Bids": g["tender_id"].nunique(),
        "Wins": g["is_winner"].sum().astype(int),
        "Tenders": g["title"].agg(lambda s: " | ".join(sorted({str(x)[:80] for x in s if x})[:5])),
    }).reset_index()
    out["Win rate %"] = (out["Wins"] / out["Bids"] * 100).round(0)
    out = out[(out["Bids"] >= min_bids) & (out["Wins"] / out["Bids"] <= max_wr)]
    contacts = contacts or {}
    out["Phone"] = out["key"].map(lambda k: (contacts.get(k) or {}).get("phone", ""))
    out["Address"] = out["key"].map(lambda k: (contacts.get(k) or {}).get("address", ""))
    out = out.rename(columns={"state": "State"})
    return out.sort_values(["State", "Bids"], ascending=[True, False])[
        ["State", "Company", "Bids", "Wins", "Win rate %", "Phone", "Address", "Tenders"]]


# ---- Prices ------------------------------------------------------------------------------------
def price_check(bids: pd.DataFrame, tenders: pd.DataFrame) -> pd.DataFrame:
    """Per result with prices: winner and L1 price, 2nd price and gap, middle gap of the rest, our price + gap."""
    if bids.empty:
        return EMPTY
    b = _with_keys(bids)
    b = b[b["price"].notna() & (b["price"] > 0)]
    if b.empty:
        return EMPTY
    ours = _our_keys()
    rows = []
    for tid, grp in b.groupby("tender_id"):
        grp = grp.sort_values("price")
        l1 = grp["price"].iat[0]
        win = grp[grp["is_winner"] == 1]
        mine = grp[grp["key"].isin(ours)]
        rows.append({
            "tender_id": tid, "Bidders": len(grp),
            "Winner": (win["bidder"].iat[0] if not win.empty else grp["bidder"].iat[0]),
            "L1 price": l1,
            "L2 price": grp["price"].iat[1] if len(grp) > 1 else None,
            "L2 above L1 %": round((grp["price"].iat[1] / l1 - 1) * 100, 1) if len(grp) > 1 else None,
            "Others above L1 % (middle)": round(((grp["price"].iloc[1:] / l1 - 1) * 100).median(), 1)
            if len(grp) > 1 else None,
            "Our price": mine["price"].iat[0] if not mine.empty else None,
            "We were above L1 %": round((mine["price"].iat[0] / l1 - 1) * 100, 1) if not mine.empty else None,
        })
    out = pd.DataFrame(rows)
    t = tenders[["tender_id", "title", "buyer", "state", "keyword"]].rename(
        columns={"title": "Tender", "buyer": "Buyer", "state": "State", "keyword": "Words"})
    return t.merge(out, on="tender_id", how="inner")


def word_prices(prices: pd.DataFrame, keywords: list[str]) -> pd.DataFrame:
    """Per keyword: results with prices, lowest / middle / highest winning price, middle L2 gap."""
    if prices.empty:
        return EMPTY
    rows = []
    for w in keywords:
        hit = prices[prices["Tender"].fillna("").map(lambda t: bool(matched_words(t, [w])))]
        if hit.empty:
            continue
        rows.append({"Keyword": w, "Results": len(hit), "Lowest L1": hit["L1 price"].min(),
                     "Middle L1": hit["L1 price"].median(), "Highest L1": hit["L1 price"].max(),
                     "Middle L2 gap %": hit["L2 above L1 %"].median()})
    return pd.DataFrame(rows).sort_values("Results", ascending=False) if rows else EMPTY


# ---- Competitors -------------------------------------------------------------------------------
def competitor_watch(bids: pd.DataFrame, tenders: pd.DataFrame, competitors: list[str]) -> tuple[pd.DataFrame,
                                                                                                  pd.DataFrame]:
    """(summary per competitor, their latest bids). Names match loosely ('Pvt Ltd' = 'Private Limited')."""
    names = {company_key(c): c for c in competitors or [] if str(c).strip()}
    if bids.empty or not names:
        return EMPTY, EMPTY
    b = _with_keys(bids)
    b = b[b["key"].map(lambda k: any(k == n or k.startswith(n + " ") for n in names))]
    if b.empty:
        return pd.DataFrame({"Competitor": list(names.values()), "Bids": 0, "Wins": 0}), EMPTY
    b["Competitor"] = b["key"].map(lambda k: next(names[n] for n in names if k == n or k.startswith(n + " ")))
    b = b.merge(tenders[["tender_id", "title", "buyer", "state", "fetched_at", "url"]], on="tender_id", how="left")
    g = b.groupby("Competitor")
    summ = pd.DataFrame({"Bids": g["tender_id"].nunique(), "Wins": g["is_winner"].sum().astype(int),
                         "Won value ₹": g.apply(lambda x: x.loc[x["is_winner"] == 1, "price"].sum(),
                                                include_groups=False),
                         "States": g["state"].agg(lambda s: ", ".join(sorted({x for x in s if x})))}).reset_index()
    summ["Win rate %"] = (summ["Wins"] / summ["Bids"] * 100).round(0)
    missing = [c for c in names.values() if c not in set(summ["Competitor"])]
    summ = pd.concat([summ, pd.DataFrame({"Competitor": missing, "Bids": 0, "Wins": 0})], ignore_index=True)
    latest = b.sort_values("fetched_at", ascending=False)[
        ["Competitor", "title", "buyer", "state", "price", "rank", "is_winner", "fetched_at", "url"]].rename(
        columns={"title": "Tender", "buyer": "Buyer", "state": "State", "price": "Price", "rank": "Rank",
                 "is_winner": "Won", "fetched_at": "Filed", "url": "Link"})
    return summ.sort_values("Bids", ascending=False), latest


# ---- Akademika scorecard -----------------------------------------------------------------------
def scorecard(bids: pd.DataFrame, tenders: pd.DataFrame) -> dict:
    """Our bids, wins, win rate; by state; and who won the ones we lost."""
    ours = _our_keys()
    if bids.empty or not ours:
        return {"bids": 0, "wins": 0, "by_state": EMPTY, "lost_to": EMPTY, "rows": EMPTY}
    b = _with_keys(bids)
    mine = b[b["key"].isin(ours)].merge(tenders[["tender_id", "title", "buyer", "state"]], on="tender_id",
                                        how="left")
    if mine.empty:
        return {"bids": 0, "wins": 0, "by_state": EMPTY, "lost_to": EMPTY, "rows": EMPTY}
    g = mine.groupby(mine["state"].fillna("(state unknown)"))
    by_state = pd.DataFrame({"Bids": g["tender_id"].nunique(), "Wins": g["is_winner"].sum().astype(int)})
    by_state["Win rate %"] = (by_state["Wins"] / by_state["Bids"] * 100).round(0)
    lost = mine[mine["is_winner"] != 1]["tender_id"]
    winners = b[b["tender_id"].isin(lost) & (b["is_winner"] == 1)]
    lost_to = (winners.groupby("bidder")["tender_id"].nunique().rename("Times they beat us")
               .sort_values(ascending=False).reset_index().rename(columns={"bidder": "Winner"}))
    rows = mine[["title", "buyer", "state", "price", "rank", "is_winner", "tender_id"]].rename(
        columns={"title": "Tender", "buyer": "Buyer", "state": "State", "price": "Our price", "rank": "Rank",
                 "is_winner": "Won"})
    return {"bids": int(mine["tender_id"].nunique()), "wins": int(mine["is_winner"].sum()),
            "by_state": by_state.reset_index().rename(columns={"state": "State"}), "lost_to": lost_to,
            "rows": rows}


# ---- Excel -------------------------------------------------------------------------------------
def excel_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    """One Excel file, one sheet per table (empty tables are left out)."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        wrote = False
        for name, df in sheets.items():
            if df is not None and not df.empty:
                df.to_excel(xl, sheet_name=name[:31], index=False)
                wrote = True
        if not wrote:
            pd.DataFrame({"Note": ["No data yet"]}).to_excel(xl, sheet_name="Empty", index=False)
    return buf.getvalue()
