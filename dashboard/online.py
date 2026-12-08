"""Tender247 Dashboard, ONLINE version (Streamlit Community Cloud).

Read-only: you upload your tenders.db (from ~/tender247-tool/data/) each visit; it is used for that visit only
and never stored. Optionally upload your config/filters.yaml to use your Filter board.
Collecting tenders only works in the PC app (it needs your Downloads folder and Chrome).
Deploy: main file path = dashboard/online.py
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import yaml  # noqa: E402

import common  # noqa: E402
from dashboard.view import show  # noqa: E402

st.set_page_config(page_title="Tender247 Dashboard", layout="wide")
st.title("Tender247 Dashboard")

with st.sidebar:
    st.header("Your data")
    db_file = st.file_uploader("tenders.db", type=["db", "sqlite"],
                               help="From the PC: ~/tender247-tool/data/tenders.db. Used for this visit only.")
    flt_file = st.file_uploader("filters.yaml (optional)", type=["yaml", "yml"],
                                help="From the PC: ~/tender247-tool/config/filters.yaml (your Filter board).")

if not db_file:
    st.info("Upload **tenders.db** in the sidebar to see the dashboard. It is used only while this page is open "
            "and is not stored anywhere.  \nCollecting tenders is done in the Tender247 Desk app on the PC.")
    st.stop()

tmp = Path(tempfile.mkdtemp())
(tmp / "t.db").write_bytes(db_file.getvalue())
filters_path = tmp / "filters.yaml"
if flt_file:
    filters_path.write_bytes(flt_file.getvalue())
common.FILTERS_FILE = filters_path          # buyer groups + board come only from the uploaded file (or none)
f = common.filters()

try:
    con = sqlite3.connect(tmp / "t.db")
    tenders = pd.read_sql("SELECT * FROM tenders", con)
    bids = pd.read_sql("SELECT * FROM bids", con)
    documents = pd.read_sql("SELECT * FROM documents", con)
    try:
        rows = con.execute("SELECT key, phone, address FROM company_contacts").fetchall()
    except sqlite3.DatabaseError:
        rows = []
    contacts = {k: {"phone": p or "", "address": a or ""} for k, p, a in rows}
    con.close()
except (sqlite3.DatabaseError, pd.errors.DatabaseError) as e:
    st.error(f"That file is not a Tender247 Desk database ({e}).")
    st.stop()

for col in ("stream", "source", "stage", "org_tender_id", "emd"):
    if col not in tenders:
        tenders[col] = None
for col in ("doc_type", "original_name", "ocr_text"):
    if col not in documents:
        documents[col] = None
if tenders.empty:
    st.info("The database has no tenders yet.")
    st.stop()
show(tenders, bids, documents, f, contacts)
