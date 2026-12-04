"""Tests use small made-up files (test fixtures only - not real tender data)."""
import sqlite3

import pandas as pd
import pytest

import common
from dashboard.dealers import dealer_table
from parser.excel import extract_bids, to_number


@pytest.fixture(autouse=True)
def tmp_root(tmp_path, monkeypatch):
    """Point the database at a temp folder so tests never touch real data."""
    real = common.settings

    def fake_settings():
        s = real()
        s["paths"]["db"] = str(tmp_path / "t.db")
        return s

    monkeypatch.setattr(common, "settings", fake_settings)
    return tmp_path


def _xlsx(tmp_path, rows, name="bids.xlsx"):
    f = tmp_path / name
    pd.DataFrame(rows).to_excel(f, header=False, index=False)
    return f


def test_header_found_below_title_rows(tmp_path):
    f = _xlsx(tmp_path, [
        ["Bid result sheet", None, None],
        [None, None, None],
        ["Rank", "Bidder Name", "Quoted Price"],
        ["L1", "Alpha Labs", "1,20,000"],
        ["L2", "Beta Tech", "₹ 1,35,500.50"],
    ])
    rows = extract_bids(f)
    assert [r["bidder"] for r in rows] == ["Alpha Labs", "Beta Tech"]
    assert rows[0]["rank"] == 1 and rows[0]["is_winner"] == 1
    assert rows[1]["price"] == 135500.50 and rows[1]["is_winner"] == 0


def test_sheet_without_bidder_column_is_skipped(tmp_path):
    f = _xlsx(tmp_path, [["Item", "Qty"], ["Kit", "2"]])
    assert extract_bids(f) == []


def test_to_number():
    assert to_number("Rs. 2,50,000") == 250000
    assert to_number("") is None


def test_categorise_default():
    assert common.categorise("Supply of something unrelated") == "Uncategorised"


def test_dealer_table_counts():
    tenders = pd.DataFrame({"tender_id": ["T1", "T2"], "category": ["IoT", "IoT"], "state": ["Kerala", "Goa"]})
    bids = pd.DataFrame({
        "tender_id": ["T1", "T1", "T2"],
        "bidder": ["Alpha", "Beta", "Alpha"],
        "price": [100.0, 110.0, 200.0],
        "is_winner": [1, 0, 1],
    })
    d = dealer_table(bids, tenders).set_index("bidder")
    assert d.loc["Alpha", "bids"] == 2 and d.loc["Alpha", "wins"] == 2
    assert d.loc["Beta", "avg_gap_vs_L1_%"] == 10.0


def test_db_schema_creates_tables():
    con = common.db()
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"tenders", "bids", "documents"} <= names
