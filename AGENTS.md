# AGENTS.md — Tender247 Dealer Tool / "Tender247 Desk" (Akademika)

Read this file first, then HANDOFF.md. Claude Code and Codex both work on this project, **one at a time**.
Owner: Dhananjay (Akademika). He is not a programmer: explain in plain words, show what to click.

---

## 1. What the tool is for
Akademika sells lab/training equipment (drones, IoT, electronics trainers, VR/AR, skill-development kits).
The tool collects tenders and tender **results** from Tender247 so Dhananjay can see **who bid, at what price,
who won**, for the buyers he cares about, and classify bidders as dealer/partner, competitor or occasional.

## 2. How it works today (the "Desk" app)
Dhananjay browses Tender247 himself in his normal Chrome (his login). The app reads, filters, sorts and
analyses what he saves. The app itself never opens Tender247.

```
Chrome (Dhananjay)                          Tender247 Desk (Streamlit app, localhost:8517)
──────────────────                          ──────────────────────────────────────────────
Profile Query list page ── Ctrl+S ──►  ~/Downloads ──► collector/listpage.py  (Watch, every 3 s)
                                                        reads every card -> shortlist table
                                                        counts Filter-board matches, desktop pop-up
                                                        "Page N done, go to next page"
Tender/result page ─────── Ctrl+S ──►  ~/Downloads ──► collector/pickup.py   -> data/import/_auto/<id>/
(+ optional Download All ZIP)                          collector/importer.py -> sorts + files + DB
                                                        parser/run.py         -> bids from Excels/CSV
                                                        dashboard (Dashboard page)
```

Live collector (`collector/run.py`, Selenium): Tender247's security check stops the automated browser, so
the collector stops at once (exit code 3). Status and history are in HANDOFF.md.

## 3. Project layout
```
AGENTS.md / CLAUDE.md / HANDOFF.md   rules / pointer for Claude / the baton (read + update every session)
app/tender247-desk.sh                desktop launcher: restarts Streamlit on 127.0.0.1:8517, opens
                                     `google-chrome --app=...` (copied to ~/Desktop + ~/.local/share/applications)
app/tender247-desk.desktop
common.py              paths, YAML config, Filter board load/save, word matching, buyer groups, SQLite schema
config/settings.yaml   Tender247 URLs, page selectors (CSS or "xpath:..."), Profile Query names per category,
                       portal host->name map (sources), collector pacing + stop words, pickup folder, paths
config/filters.yaml    the Filter board. WRITTEN BY THE APP from Dhananjay's input. Never pre-fill it.
config/doc_types.yaml  document type words (BOQ, Contract, FinancialResult, Participants, ...) + OCR settings
config/field_map.yaml  Excel header names -> bidder/price/rank/status
config/dealer_rules.yaml  thresholds for dealer/competitor/occasional (placeholders, not agreed)
config/categories.yaml    legacy, only used by common.categorise()
config/.env            Tender247 login (never commit; .env.example is the template)
collector/run.py       live Selenium collector + store_item() (THE one place that files a tender + writes DB)
collector/importer.py  files saved tender pages (+ZIPs) from data/import/<Category or _auto>/; auto_category()
collector/pickup.py    moves Ctrl+S pages + Tender_<id>.zip from ~/Downloads into data/import/_auto/<id>/
collector/listpage.py  reads saved Profile Query LIST pages into `shortlist`; desktop notification
collector/docs.py      unzip, type and rename documents; OCR (Tesseract via PyMuPDF) for scanned PDFs
parser/excel.py        finds the header row in any Excel, extracts bidder/price/rank/status, to_number()
collector/cardinfo.py  parse_card(): closing date, value, EMD, city, state from a list card's text; days_left()
parser/run.py          parses each filed tender's Excels/CSVs into `bids` (falls back to GeM result PDFs); marks winner
parser/gem_pdf.py      bidders from GeM "Qualified Financially" (price, rank) + "Participated" (status) PDFs
dashboard/app.py       entry point; sidebar: Watch switch + pages Today / Start here / Filter board / Collect / Dashboard
dashboard/watch.py     Watch Downloads (sidebar, every page): list pages, T247 Run, company pages, auto-files
                       saved tender pages after pickup.auto_file_after_seconds (importer+parser in background)
dashboard/today.py     Today page: live matching tenders by closing date, new in 24 h, competitor bids
dashboard/analytics.py Analytics page (Power BI style): slicers, KPIs, auto findings, Altair charts, click a state bar to filter
collector/reports.py   Excel per buyer-group / state folder + data/tenders/Tender247_All.xlsx (Watch rebuilds them, max every 2 min)
dashboard/insights.py  dealer_candidates, price_check, word_prices, competitor_watch, scorecard, excel_bytes
dashboard/guide.py     "Start here": daily 3-step routine + one-time setup
dashboard/filters.py   Filter board page + apply_cards() / apply_tenders() + summary()
dashboard/collect.py   Collect page (steps 1-6), shortlist (highlighted view), "Just filed"
dashboard/dealers.py   dealer_table(): per-bidder counts, wins, tag
tests/test_core.py     pytest; made-up fixtures only (never real tender files)
data/                  NEVER COMMIT: tenders.db, tenders/, import/, _inbox/, chrome_profile/, app.log
```

## 4. Data
SQLite `data/tenders.db` (created/migrated by `common.db()`; new columns go in `EXTRA_COLUMNS`, never edit
old CREATE statements in a breaking way):
- `tenders` — tender_id (`T<id>` live tenders, `R<id>` results), title, buyer, state, category (= folder it was
  sorted into: buyer group / Unsorted / Not_matching / a profile name), closing_date (ISO), value (₹ number),
  url, folder, keyword, fetched_at, parsed_at, stream (tenders|results), source (GeM, CPPP, ...), stage,
  org_tender_id, emd.
- `bids` — tender_id, bidder, price, rank, status, is_winner, source_file.
- `documents` — tender_id, path, kind, doc_type, original_name, ocr_text.
- `shortlist` — tender_id, stream, url, card_text, buyer_type, list_file, seen_at (every card read from list pages).

Folders: `data/tenders/<Buyer group>/<State>/<Results|Tenders>/<Year>/<Source>_<ID>/`, files renamed
`<Category>_<Source>_<ID>_<DocType>.<ext>`. Auto-sort: buyer group from the Filter board; "Unsorted" if no group
fits; `Not_matching` if the tender fails the board (kept, hidden on Dashboard by default).

Filter board (`common.filters()`, keys in `common.EMPTY_FILTERS`): keywords, exclude, buyer_groups
{name: [words]}, only_buyer_groups, states, portals, parts, value_min, value_max, closing_from, closing_to,
competitors (names to watch; not a filter).
Empty = no limit. Matching is whole-word, case/punctuation-insensitive (`common.has_word`).

## 5. How to run
```bash
~/anaconda3/bin/python -m pip install -r requirements.txt    # Python 3.13 (anaconda base), Streamlit 1.45
app/tender247-desk.sh             # the desktop app (or the "Tender247 Desk" icon)
streamlit run dashboard/app.py    # same app, in a browser tab
python -m collector.pickup _auto  # pick up from ~/Downloads by hand
python -m collector.importer      # file whatever is in data/import/
python -m parser.run              # read bids
pytest -q                         # all tests must pass
```
After changing code, restart the app (the launcher always restarts it); a running Streamlit keeps old modules.

## 6. Coding style
- Python 3.10+ syntax with `from __future__ import annotations`; type hints on public functions.
- Small modules, small functions; one docstring line saying what it does in plain English, written for
  Dhananjay to understand. Module docstring explains how a person uses that part.
- Config, not code: site selectors, words, paths and limits live in `config/*.yaml`. No hard-coded keywords,
  buyer names or states in code (the STATES list in filters.py is a reference list, not a filter).
- Reuse, don't duplicate: filing always goes through `collector.run.store_item()`; word matching through
  `common.has_word()` / `norm()`; numbers through `parser.excel.to_number()`; DB through `common.db()`.
- Paths via `common.path(key)`; never absolute paths in code; Downloads folder from `settings.yaml -> pickup`.
- Never delete user files: move them (`_done/`, `_lists/`, `Not_matching`). Re-running anything must be safe
  (a tender already in the DB is skipped).
- Streamlit 1.45: use `use_container_width=True` (NOT `width="stretch"`, which crashes on 1.45).
  Pages are functions (`show()`, `board()`) chosen in `dashboard/app.py`; no `st.navigation`.
- Messages and UI text: short, plain, say what to click. Errors say what to do next.
- Lines ≤ 120 chars; f-strings; `pathlib`; no new dependencies without noting them in requirements.txt + HANDOFF.
- Tests: every feature gets a pytest with made-up fixtures in `tests/test_core.py`; tests must monkeypatch
  `common.settings` paths and `common.FILTERS_FILE` into `tmp_path` (the autouse `tmp_root` fixture does the DB
  and Filter board) so they never touch real data or config.
- Git: commit after every working step, clear message saying what changed for the user.

## 7. Rules
- Read HANDOFF.md before changing anything.
- Commit to git after every working step, with a clear message.
- Never commit `config/.env` or anything in `data/`. Never commit or copy ~/Documents/dmm/TENDER247 (reference only).
- Be gentle with Tender247: keep the waits in settings.yaml; never run parallel downloads.
- Never add code that hides automation or gets past Cloudflare/captcha/challenge pages. On a block page, stop.
- Do not re-download a tender already in the database.
- Never pre-fill the user's keywords, buyer groups or other filters; they are his.
- Keep changes small. If a big design change is needed, write it under "Questions for Dhananjay" in HANDOFF.md.
- Only one agent works at a time. Never run Claude Code and Codex on this folder together.

## 8. Before you stop (always — finished, stuck, or out of usage)
Update HANDOFF.md:
1. What you did this session
2. What is half-done (file + function)
3. The exact next step, written as an instruction
4. The command to check it works
5. Open bugs and questions for Dhananjay

Then commit: `git add -A && git commit -m "handoff: <short summary>"`
