"""Dealer view: one row per bidder, tagged by config/dealer_rules.yaml."""
from __future__ import annotations

import pandas as pd

from common import load_yaml, norm


def dealer_table(bids: pd.DataFrame, tenders: pd.DataFrame) -> pd.DataFrame:
    if bids.empty:
        return pd.DataFrame()
    rules = load_yaml("dealer_rules.yaml")
    ours = {norm(n) for n in rules.get("our_company_names") or [] if n and n != "TODO"}

    b = bids.merge(tenders[["tender_id", "category", "state"]], on="tender_id", how="left")
    b = b[~b["bidder"].map(norm).isin(ours)]
    l1 = b.groupby("tender_id")["price"].min().rename("l1_price")
    b = b.join(l1, on="tender_id")
    b["gap_vs_l1"] = (b["price"] / b["l1_price"] - 1).where(b["price"].notna() & (b["l1_price"] > 0))

    g = b.groupby("bidder")
    out = pd.DataFrame({
        "bids": g["tender_id"].nunique(),
        "wins": g["is_winner"].sum(),
        "avg_gap_vs_L1_%": (g["gap_vs_l1"].mean() * 100).round(1),
        "categories": g["category"].agg(lambda s: ", ".join(sorted({x for x in s if x}))),
        "states": g["state"].agg(lambda s: ", ".join(sorted({x for x in s if x}))),
    })
    out["win_rate_%"] = (out["wins"] / out["bids"] * 100).round(1)
    out["tag"] = [_tag(r, rules) for _, r in out.iterrows()]
    cols = ["tag", "bids", "wins", "win_rate_%", "avg_gap_vs_L1_%", "categories", "states"]
    return out[cols].sort_values(["bids", "wins"], ascending=False).reset_index()


def _tag(row, rules: dict) -> str:
    wr = row["wins"] / row["bids"] if row["bids"] else 0
    cats = set(filter(None, row["categories"].split(", ")))
    states = set(filter(None, row["states"].split(", ")))
    for r in rules.get("rules") or []:
        if row["bids"] < r.get("min_bids", 0):
            continue
        if wr < r.get("min_win_rate", 0) or wr > r.get("max_win_rate", 1):
            continue
        if r.get("categories_any") and not cats & set(r["categories_any"]):
            continue
        if r.get("states_any") and not states & set(r["states_any"]):
            continue
        return r["tag"]
    return rules.get("default_tag", "Occasional")
