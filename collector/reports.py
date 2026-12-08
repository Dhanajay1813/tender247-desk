"""Excel files inside the sorted folders, rebuilt after every filing.

data/tenders/Tender247_All.xlsx                              everything that matches you
data/tenders/<Buyer group>/<Buyer group>_Summary.xlsx        that buyer group
data/tenders/<Buyer group>/<State>/<State>_Summary.xlsx      that buyer group in that state

Each file: Results (one row per result), Bidders (every bid), Companies (who bids / wins), Live tenders (open
matches for that place). The master also has Competitors, Dealer candidates and By state.
Not_matching gets no Excel. Files are only ever written by this module, so overwriting them is safe.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from common import ROOT, all_keywords, buyer_type, db, filters, keywords, path, safe_name
from dashboard import insights
from dashboard.filters import apply_cards

MASTER = "Tender247_All.xlsx"
SUFFIX = "_Summary.xlsx"


def _load():
    con = db()
    t = pd.read_sql("SELECT * FROM tenders", con)
    b = pd.read_sql("SELECT * FROM bids", con)
    s = pd.read_sql("SELECT s.*, CASE WHEN t.tender_id IS NULL THEN 'to open' ELSE 'filed' END AS status "
                    "FROM shortlist s LEFT JOIN tenders t ON t.tender_id=s.tender_id WHERE s.stream='tenders'", con)
    con.close()
    return t, b, s


def _group_dir(group: str) -> str:
    """Buyer-group folder name exactly as filing makes it (category name as is, only path characters removed)."""
    return str(group).replace("/", "-").replace("\\", "-").strip() or "Other"


def _companies(bids: pd.DataFrame, comps: list[str]) -> pd.DataFrame:
    if bids.empty:
        return bids
    g = bids.groupby("bidder").agg(Bids=("tender_id", "nunique"), Wins=("is_winner", "sum"),
                                   States=("state", lambda x: ", ".join(sorted({s for s in x if s})))).reset_index()
    g["Win rate %"] = insights.win_rate(g["Wins"], g["Bids"])
    keys = {insights.company_key(c) for c in comps}
    g["Your competitor"] = g["bidder"].map(
        lambda n: "yes" if any(insights.company_key(n) == k or insights.company_key(n).startswith(k + " ")
                               for k in keys) else "")
    return g.rename(columns={"bidder": "Company"}).sort_values(["Wins", "Bids"], ascending=False)


def _sheets(r: pd.DataFrame, b: pd.DataFrame, live: pd.DataFrame, comps: list[str]) -> dict[str, pd.DataFrame]:
    rv = r.drop(columns=["Month", "Year"], errors="ignore").copy()
    if not rv.empty:
        rv["Words"] = rv["Words"].map(", ".join)
        rv["Date"] = rv["Date"].dt.date
        rv["Winner is competitor"] = rv["Winner is competitor"].map({True: "yes", False: ""})
        rv = rv.sort_values("Date", ascending=False).rename(columns={"Value": "Value ₹", "L1": "L1 price ₹"})
        first = ["Date", "State", "Buyer", "Tender", "Words", "Value ₹", "Bidders", "Winner", "Winner is competitor",
                 "L1 price ₹", "L2 gap %", "Link"]
        rv = rv[[c for c in first if c in rv] + [c for c in rv if c not in first]]
    bb = b[b["tender_id"].isin(r["tender_id"])].merge(
        r[["tender_id", "Tender", "Buyer", "State"]], on="tender_id", how="left") if not r.empty else b.iloc[0:0]
    if not bb.empty:
        bb = bb[["State", "Buyer", "Tender", "bidder", "price", "rank", "is_winner", "status", "tender_id"]] \
            .rename(columns={"bidder": "Company", "price": "Price ₹", "rank": "Rank", "is_winner": "Won",
                             "status": "Status"}).sort_values(["tender_id", "Rank"])
        bb["Won"] = bb["Won"].map({1: "yes", 0: ""})
    lv = live.drop(columns=["Words", "Buyer group"], errors="ignore") if not live.empty else live
    return {"Results": rv, "Bidders": bb,
            "Companies": _companies(b[b["tender_id"].isin(r["tender_id"])].assign(
                state=lambda d: d["tender_id"].map(dict(zip(r["tender_id"], r["State"])))), comps)
            if not r.empty else pd.DataFrame(),
            "Live tenders": lv}


def _write(file: Path, sheets: dict[str, pd.DataFrame]) -> None:
    """Write with bold headers, filters, frozen top row and sensible widths; atomic (temp file then rename)."""
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    tmp = file.with_name("." + file.name + ".tmp")
    with pd.ExcelWriter(tmp, engine="openpyxl") as xl:
        wrote = False
        for name, df in sheets.items():
            if df is None or df.empty:
                continue
            df.to_excel(xl, sheet_name=name[:31], index=False)
            ws = xl.sheets[name[:31]]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1F4E79")
            for i, col in enumerate(df.columns, 1):
                longest = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)])
                ws.column_dimensions[get_column_letter(i)].width = min(max(10, longest + 2), 60)
                if col in ("Link", "url"):
                    for row in range(2, len(df) + 2):
                        c = ws.cell(row=row, column=i)
                        if c.value:
                            c.hyperlink, c.value, c.font = str(c.value), "Open", Font(color="0563C1", underline="single")
            wrote = True
        if not wrote:
            pd.DataFrame({"Note": ["No data yet"]}).to_excel(xl, sheet_name="Empty", index=False)
    os.replace(tmp, file)


def build() -> list[Path]:
    """Rebuild every Excel. Returns the files written."""
    t, b, s = _load()
    root = path("tenders_dir")
    if t.empty and s.empty:
        return []
    f = filters()
    kws, comps = all_keywords(f), f["competitors"]
    groups = f["buyer_groups"] or {}
    t["buyer_type"] = t["category"]
    t = t[t["category"] != "Not_matching"]
    r = insights.results_frame(t, b, None, comps)
    if not r.empty:
        r = r.merge(t[["tender_id", "folder"]], on="tender_id", how="left")
        r["Folder"] = r.pop("folder")
    if not s.empty:
        s["buyer_type"] = [buyer_type(x, groups=groups) for x in s["card_text"]]
    live = insights.live_matches(apply_cards(s)) if not s.empty else pd.DataFrame()
    if not live.empty:
        live["Buyer group"] = live["tender_id"].map(dict(zip(s["tender_id"], s["buyer_type"])))

    written: list[Path] = []
    sheets = _sheets(r, b, live, comps)
    if comps:
        summ, _ = insights.competitor_watch(b, t, comps)
        sheets["Competitors"] = summ
    sheets["Dealer candidates"] = insights.dealer_candidates(b, t, comps, None)
    if not r.empty:
        sheets["By state"] = r.groupby("State").agg(Results=("tender_id", "count"), Bids=("Bidders", "sum"),
                                                     Awarded_value=("Value", "sum")).reset_index() \
            .sort_values("Results", ascending=False)
    root.mkdir(parents=True, exist_ok=True)
    _write(root / MASTER, sheets)
    written.append(root / MASTER)

    if r.empty:
        return written
    parts = r["Folder"].fillna("").map(lambda p: Path(p).relative_to(root.relative_to(ROOT)).parts
                                       if p.startswith(str(root.relative_to(ROOT))) else ())
    r["_group"] = parts.map(lambda p: p[0] if len(p) > 1 else None)
    r["_state"] = parts.map(lambda p: p[1] if len(p) > 1 else None)
    rr = r.dropna(subset=["_group"]).drop(columns=["Folder"])
    places: dict[tuple[str, str], str] = {(g, d): st for g, d, st in zip(rr["_group"], rr["_state"], rr["State"])}
    if not live.empty:   # live matches get a folder too, even where nothing has been filed yet
        lv = live[(live["Buyer group"].fillna("Other") != "Other") & live["State"].notna()]
        for g, st in zip(lv["Buyer group"], lv["State"]):
            places.setdefault((_group_dir(g), safe_name(st)), st)
    for group in sorted({g for g, _ in places}):
        gr = rr[rr["_group"] == group]
        glive = live[live["Buyer group"].map(lambda x: _group_dir(x or "")) == group] if not live.empty else live
        file = root / group / f"{group}{SUFFIX}"
        file.parent.mkdir(parents=True, exist_ok=True)
        _write(file, _sheets(gr.drop(columns=["_group", "_state"]), b, glive, comps))
        written.append(file)
        for (g, state_dir), state in sorted(places.items()):
            if g != group:
                continue
            sr = gr[gr["_state"] == state_dir]
            slive = glive[glive["State"] == state] if not glive.empty else glive
            file = root / group / state_dir / f"{state_dir}{SUFFIX}"
            file.parent.mkdir(parents=True, exist_ok=True)
            _write(file, _sheets(sr.drop(columns=["_group", "_state"]), b, slive, comps))
            written.append(file)
    return written


if __name__ == "__main__":
    files = build()
    print(f"Wrote {len(files)} Excel file(s)")
    for p in files:
        print("  ", p.relative_to(ROOT))
