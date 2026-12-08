"""Shared helpers: paths, config loading, SQLite database."""
from __future__ import annotations

import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"


def load_yaml(name: str) -> dict:
    with open(CONFIG / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def settings() -> dict:
    return load_yaml("settings.yaml")


_VISIT = threading.local()   # online version only: this visitor's uploaded files (each visit has its own thread)


def use_uploaded(db_file: Path, filters_file: Path) -> None:
    """Online version: read this visitor's uploaded database and Filter board instead of the PC files."""
    _VISIT.db, _VISIT.filters = db_file, filters_file


def online() -> bool:
    """True in the online version (dashboard/online.py), where there are no folders, Chrome or Downloads."""
    return getattr(_VISIT, "db", None) is not None


def _filters_file() -> Path:
    return getattr(_VISIT, "filters", None) or FILTERS_FILE


def path(key: str) -> Path:
    if key == "db" and online():
        return _VISIT.db
    p = ROOT / settings()["paths"][key]
    if key != "db":
        p.mkdir(parents=True, exist_ok=True)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
    return p


FILTERS_FILE = CONFIG / "filters.yaml"
EMPTY_FILTERS = {"keywords": [], "exclude": [], "buyer_groups": {}, "only_buyer_groups": False, "states": [],
                 "portals": [], "parts": [], "value_min": 0, "value_max": 0, "closing_from": None, "closing_to": None,
                 "competitors": [], "weak_keywords": [], "lab_words": [], "skip_parts": True, "only_india": True}

# Words that show a tender is for a lab / training (a broad keyword only counts next to one of these).
LAB_WORDS_DEFAULT = ["lab", "labs", "laboratory", "trainer", "trainers", "training", "kit", "kits", "workbench",
                     "work bench", "experiment", "experiments", "practical", "educational", "teaching", "test bench",
                     "tinkering", "demonstration", "learning", "curriculum", "student", "students"]
# Spare parts / single chips (not lab kits): part numbers, "IC, SMD", pin counts.
PARTS_RE = re.compile(r"\b(mpn|part\s*no|part\s*number|ic\s*,?\s*smd|smd\s*ic|\d+\s*pins?)\b", re.I)
# Tenders from other countries (Tender247 also lists some).
ABROAD_RE = re.compile(r"\b(sri lanka|nepal|bhutan|bangladesh|maldives|myanmar|afghanistan|mauritius|africa|"
                       r"uzbekistan|vietnam|cambodia|laos|kenya|tanzania|ghana|nigeria)\b", re.I)


def filters() -> dict:
    """The filter board (written by the app's Filter board page). Empty = no limits."""
    d = {}
    if _filters_file().exists():
        with open(_filters_file(), encoding="utf-8") as fh:
            d = yaml.safe_load(fh) or {}
    return {**EMPTY_FILTERS, **{k: v for k, v in d.items() if v is not None or k.startswith("closing")}}


def save_filters(d: dict) -> None:
    with open(_filters_file(), "w", encoding="utf-8") as f:
        f.write("# Filter board - edited in the Tender247 Desk app (Filter board page).\n")
        yaml.safe_dump({**EMPTY_FILTERS, **d}, f, allow_unicode=True, sort_keys=False)


def keywords() -> list[str]:
    """Your specific keywords (count on their own)."""
    return [w for w in filters()["keywords"] if str(w).strip()]


def all_keywords(f: dict | None = None) -> list[str]:
    """Specific + broad keywords (for lists and slicers)."""
    f = f or filters()
    return [w for w in list(f["keywords"]) + list(f["weak_keywords"] or []) if str(w).strip()]


def lab_words(f: dict | None = None) -> list[str]:
    f = f or filters()
    return [w for w in (f.get("lab_words") or LAB_WORDS_DEFAULT) if str(w).strip()]


def found_words(text, f: dict | None = None) -> list[str]:
    """Your keywords in this tender. Specific keywords always count; broad ones only when the tender also has a
    lab word (lab, trainer, kit, training…). len() = the score."""
    f = f or filters()
    words = [w for w in f["keywords"] if str(w).strip()]
    weak = [w for w in (f["weak_keywords"] or []) if str(w).strip()]
    if weak and has_word(text, lab_words(f)):
        words += weak
    return matched_words(text, words)


def left_out_reason(text, f: dict | None = None) -> str:
    """Why this tender is left out ('' = it is not): a leave-out word, a spare part / chip, or abroad."""
    f = f or filters()
    hit = [w for w in f["exclude"] or [] if has_word(text, [w])]
    if hit:
        return f"leave-out word: {hit[0]}"
    if f.get("skip_parts", True) and PARTS_RE.search(str(text or "")):
        return "spare part / chip number"
    if f.get("only_india", True) and ABROAD_RE.search(str(text or "")):
        return "outside India"
    return ""


def has_word(text, words) -> bool:
    """True if any of `words` appears in `text` as whole words (case and punctuation ignored)."""
    t = f" {norm(text or '')} "
    return any(norm(w) and f" {norm(w)} " in t for w in words or [])


def matched_words(text, words) -> list[str]:
    """Your words found in `text`; a word inside a longer found word counts once ("multimeter" in
    "digital multimeter"). len() of this = the tender's score: more of your words = more likely yours."""
    found = [w for w in dict.fromkeys(words or []) if has_word(text, [w])]
    return [w for w in found if not any(o != w and f" {norm(w)} " in f" {norm(o)} " for o in found)]


def norm(text) -> str:
    """Lower-case, collapse spaces, drop punctuation - for matching headers and names."""
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def clip(text: str, head: int = 3000, tail: int = 600) -> str:
    """Shorten a long card text but keep its end too (Tender247 puts buyer, city and state at the end)."""
    text = text or ""
    return text if len(text) <= head + tail else text[:head] + " … " + text[-tail:]


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text)).strip("_")[:80] or "unknown"


def categorise(title: str) -> str:
    cfg = load_yaml("categories.yaml")
    t = norm(title)
    for cat, words in (cfg.get("categories") or {}).items():
        for w in words or []:
            if norm(w) and f" {norm(w)} " in f" {t} ":
                return cat
    return cfg.get("default", "Uncategorised")


def buyer_type(buyer: str | None, title: str | None = None, groups: dict | None = None) -> str:
    """Your buyer group (Filter board -> Buyer groups) from the buyer name, or the title if the buyer is empty.
    "Other" = matches none of your groups."""
    text = buyer or title or ""
    for group, words in ((filters()["buyer_groups"] if groups is None else groups) or {}).items():
        if has_word(text, words):
            return group
    return "Other"


SCHEMA = """
CREATE TABLE IF NOT EXISTS tenders (
    tender_id     TEXT PRIMARY KEY,
    title         TEXT,
    buyer         TEXT,
    state         TEXT,
    category      TEXT,
    closing_date  TEXT,
    value         REAL,
    url           TEXT,
    folder        TEXT,
    keyword       TEXT,
    fetched_at    TEXT,
    parsed_at     TEXT
);
CREATE TABLE IF NOT EXISTS bids (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id   TEXT REFERENCES tenders(tender_id),
    bidder      TEXT,
    price       REAL,
    rank        INTEGER,
    status      TEXT,
    is_winner   INTEGER,
    source_file TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tender_id  TEXT REFERENCES tenders(tender_id),
    path       TEXT,
    kind       TEXT
);
CREATE TABLE IF NOT EXISTS shortlist (
    tender_id  TEXT PRIMARY KEY,   -- T.../R... as in tenders
    stream     TEXT,
    url        TEXT,
    card_text  TEXT,               -- what the search list showed for it
    buyer_type TEXT,
    list_file  TEXT,
    seen_at    TEXT
);
CREATE TABLE IF NOT EXISTS companies (          -- Analytics -> Company Profile pages
    key        TEXT PRIMARY KEY,                   -- collector.company.company_key(name)
    name       TEXT,
    participated_n INTEGER, participated_value REAL,
    awarded_n      INTEGER, awarded_value      REAL,
    lost_n         INTEGER, lost_value         REAL,
    l1_n           INTEGER, l1_value           REAL,
    financial_n    INTEGER, financial_value    REAL,
    technical_n    INTEGER, technical_value    REAL,
    date_from  TEXT, date_to TEXT,                 -- the date range the profile was shown for
    departments TEXT, ownership TEXT,              -- "; "-joined names
    results_total INTEGER,                         -- participated results Tender247 says exist
    folder     TEXT,
    saved_at   TEXT
);
CREATE TABLE IF NOT EXISTS company_states (
    key TEXT, state TEXT, published INTEGER, participated INTEGER, awarded INTEGER
);
CREATE TABLE IF NOT EXISTS company_results (
    key TEXT, tender_id TEXT, result_id TEXT, stage TEXT, stage_date TEXT, published TEXT, winner TEXT,
    title TEXT, place TEXT, state TEXT, department TEXT, ownership TEXT,
    contract_value REAL, estimated_value REAL, url TEXT,
    PRIMARY KEY (key, tender_id)
);
CREATE TABLE IF NOT EXISTS feedback (          -- your 👍 / 👎 on the Today page (accuracy + safety check)
    tender_id  TEXT PRIMARY KEY,
    verdict    TEXT,                             -- yes | no
    card_text  TEXT,
    at         TEXT
);
CREATE TABLE IF NOT EXISTS company_contacts (   -- typed in by you after a Google search
    key     TEXT PRIMARY KEY,                       -- collector.company.company_key(name)
    name    TEXT,
    phone   TEXT,
    address TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_bids_tender ON bids(tender_id);
CREATE INDEX IF NOT EXISTS idx_bids_bidder ON bids(bidder);
"""


# Columns added after v0.1; db() adds them to an older database.
EXTRA_COLUMNS = {
    "tenders": {"stream": "TEXT", "source": "TEXT", "stage": "TEXT", "org_tender_id": "TEXT", "emd": "REAL"},
    "documents": {"doc_type": "TEXT", "original_name": "TEXT", "ocr_text": "TEXT"},
}


def db() -> sqlite3.Connection:
    con = sqlite3.connect(path("db"))
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    for table, cols in EXTRA_COLUMNS.items():
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols.items():
            if col not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    con.commit()
    return con


def source_name(url: str | None, org_tender_id: str | None = None) -> str:
    """Short portal name (GeM, CPPP, ...) from the tender's website link, using settings.yaml 'sources'."""
    from urllib.parse import urlparse
    if org_tender_id and str(org_tender_id).upper().startswith("GEM/"):
        return "GeM"
    host = (urlparse(url or "").hostname or "").lower().removeprefix("www.")
    if not host:
        return "Unknown"
    for key, name in (settings().get("sources") or {}).items():
        if host == key or host.endswith("." + key):
            return name
    return safe_name(host.split(".")[0])


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")
