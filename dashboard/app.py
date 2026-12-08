"""Tender247 Desk (desktop app).   Run:  app/tender247-desk.sh   or   streamlit run dashboard/app.py"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import db  # noqa: E402

st.set_page_config(page_title="Tender247 Desk", layout="wide")
PAGES = ["Today", "Analytics", "Start here", "Filter board", "Collect", "Dashboard"]
page = st.sidebar.radio("Tender247 Desk", PAGES, key="page")

from dashboard.watch import sidebar as watch  # noqa: E402

watch()                              # Watch Downloads: in the sidebar, works on every page
if page == "Today":
    from dashboard.today import show as today
    today()
    st.stop()
if page == "Analytics":
    from dashboard.analytics import show as analytics
    analytics()
    st.stop()
if page == "Start here":
    from dashboard.guide import show as guide
    guide()
    st.stop()
if page == "Filter board":
    from dashboard.filters import board
    board()
    st.stop()
if page == "Collect":
    from dashboard.collect import show
    show()
    st.stop()

from dashboard.view import show as dashboard  # noqa: E402

st.title("Dashboard")


def load():
    con = db()
    t = pd.read_sql("SELECT * FROM tenders", con)
    b = pd.read_sql("SELECT * FROM bids", con)
    docs = pd.read_sql("SELECT * FROM documents", con)
    con.close()
    return t, b, docs


def contacts() -> dict:
    from collector.company import contacts as c
    return c()


with st.sidebar:
    if st.button("Re-read all Excels", use_container_width=True,
                 help="Only needed after the Excel reading rules change"):
        r = subprocess.run([sys.executable, "-m", "parser.run", "--all"], cwd=ROOT, capture_output=True, text=True)
        st.code((r.stdout + r.stderr)[-4000:])

tenders, bids, documents = load()
if tenders.empty:
    st.info("No tenders yet. Go to **Collect** and follow the steps (or read **Start here** first).")
    st.stop()
dashboard(tenders, bids, documents, contacts=contacts())
