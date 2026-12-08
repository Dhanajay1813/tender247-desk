"""Tender247 Desk, ONLINE version (Streamlit Community Cloud). Read-only: Today, Analytics, Dashboard.

You upload Tender247_online.zip (PC app: Today → ⬇ File for the online app), or tenders.db (+ filters.yaml).
It is used for that visit only and never stored. Collecting tenders only works in the PC app.
Deploy: main file path = dashboard/online.py
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import common  # noqa: E402

st.set_page_config(page_title="Tender247 Desk (online)", layout="wide")

with st.sidebar:
    st.header("Tender247 Desk")
    up = st.file_uploader("Your data file", type=["zip", "db", "sqlite"],
                          help="Tender247_online.zip from the PC app (Today → ⬇ File for the online app). "
                               "Used for this visit only, never stored.")


def _unpack(up) -> tuple[Path, Path]:
    """Put this visit's upload in its own temp folder (kept in the session, so reruns don't redo it)."""
    key = (up.name, up.size)
    if st.session_state.get("upload_key") != key:
        tmp = Path(tempfile.mkdtemp())
        db_file, flt = tmp / "tenders.db", tmp / "filters.yaml"
        if up.name.lower().endswith(".zip"):
            with zipfile.ZipFile(up) as z:
                names = z.namelist()
                if "tenders.db" not in names:
                    raise ValueError("this zip has no tenders.db in it")
                db_file.write_bytes(z.read("tenders.db"))
                if "filters.yaml" in names:
                    flt.write_bytes(z.read("filters.yaml"))
        else:
            db_file.write_bytes(up.getvalue())
        st.session_state["upload_key"], st.session_state["upload_files"] = key, (db_file, flt)
    return st.session_state["upload_files"]


if not up:
    st.title("Tender247 Desk (online)")
    st.info("Upload **Tender247_online.zip** in the left sidebar to see the data.  \n"
            "Where to get it: in the Tender247 Desk app on the PC → **Today** → **⬇ File for the online app**.  \n"
            "It is used only while this page is open and is not stored anywhere.")
    st.stop()

try:
    db_file, flt = _unpack(up)
    con = sqlite3.connect(db_file)
    con.execute("SELECT 1 FROM tenders LIMIT 1")
    con.close()
except (zipfile.BadZipFile, ValueError, sqlite3.DatabaseError) as e:
    st.session_state.pop("upload_key", None)
    st.error(f"That is not a Tender247 Desk data file ({e}).")
    st.stop()

common.use_uploaded(db_file, flt)       # every page now reads this visitor's file (and Filter board, if in the zip)

page = st.sidebar.radio("Page", ["Today", "Analytics", "Dashboard"], key="page")
st.sidebar.caption("Read-only copy. Collecting is done in the app on the PC.")
if page == "Today":
    from dashboard.today import show
    show()
    st.stop()
if page == "Analytics":
    from dashboard.analytics import show
    show()
    st.stop()

from dashboard.view import show  # noqa: E402

st.title("Dashboard")
con = common.db()
tenders = pd.read_sql("SELECT * FROM tenders", con)
bids = pd.read_sql("SELECT * FROM bids", con)
documents = pd.read_sql("SELECT * FROM documents", con)
rows = con.execute("SELECT key, phone, address FROM company_contacts").fetchall()
con.close()
contacts = {k: {"phone": p or "", "address": a or ""} for k, p, a in rows}
if tenders.empty:
    st.info("The database has no tenders yet.")
    st.stop()
show(tenders, bids, documents, common.filters(), contacts)
