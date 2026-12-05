# HANDOFF.md — the baton

Newest entry on top. Every agent adds an entry before stopping.

---

## Current status
- **Overall:** v0.2 merged (2026-12-04): saved manual login (`--login`), slow pacing (10–15 s), run cap, STOP on any block page.
  Tender247's Cloudflare check blocked every Selenium-opened Chrome today (even with a person at it), probably
  raised by the many quick test runs. **Wait several hours before trying again.** Fallback: `collector.importer`.
- **Last worked by:** Claude Code
- **Last updated:** 2026-12-05

## Next step (do this first)
0. (2026-12-05) Use the **Tender247 Desk** desktop app: save 2 real result pages + ZIPs in Chrome, press
   "Pick up, file and read", fix any empty field's xpath in `config/settings.yaml`. Do NOT retry `collector.run`
   (blocked again 2026-12-05).
1. After a few hours' break (not before), Dhananjay runs `python -m collector.run --login`, logs in by hand,
   presses Enter. If Chrome only shows "Performing security verification" and spins: close it, stop, and use the
   semi-manual import instead (see `collector/importer.py` docstring). Never add workarounds.
2. If login works: `python -m collector.run --stream results --category Drone_UAV --limit 2`, then `python -m parser.run`;
   check bidders/buyer/state in the dashboard; fix any empty field's xpath in `config/settings.yaml`.
3. Company data (request): see what a bidder name on a result page links to; then add a `companies` table +
   `data/companies/<Company>/`.
4. (No Tender247 needed) Read bidders out of the result documents, not only the result page: GeM
   `FinancialResult` PDFs ("List of Sellers Qualified Financially": seller, total price, rank), `Participants`
   PDFs (all sellers who bid), `Contract` (winner + order value), NIC `ResultSummary` HTML. Test on
   ~/Documents/dmm/TENDER247 (Dhananjay's reference folder of real downloads; read-only, never commit it).

## Check it works
```bash
pytest -q                         # 21 tests, all must pass
python -m collector.importer      # files whatever is in data/import/<Category>/
streamlit run dashboard/app.py    # opens the dashboard
```

## What exists
| Part | File | State |
|---|---|---|
| Config | `config/*.yaml`, `keywords.txt` | Structure done; Tender247 selectors, keywords, categories words, dealer rules = TODO |
| Database | `common.py` | Done: tables `tenders`, `bids`, `documents` in `data/tenders.db` |
| Collector | `collector/run.py` | Logic done (login → search → open tender → download → file into `data/tenders/<Category>/<Year>/<ID>/`). Untested on real site: needs selectors |
| Parser | `parser/excel.py`, `parser/run.py` | Done + tested: finds header row anywhere in first 30 rows, reads bidder/price/rank/status, marks winner (rank 1 or status words) |
| Dashboard | `dashboard/app.py`, `dealers.py` | Done + tested: Refresh button, filters, Dealer view / Tenders / Bids tabs, CSV downloads |

## Half-done work
- None in code. All gaps are config values marked TODO.

## Open bugs
- **Login blocked:** www.tender247.com shows a Cloudflare "Performing security verification" page to the
  Selenium browser and never lets it through: not after 60 s, not in a fresh window, and not even when a person
  is at the window (it just spins). `login()` now waits for a person (commit 7fb9307), but that does not help.
  Getting round the check (stealth drivers, hiding automation) is NOT an option: it evades the site's bot protection.

## Questions for Dhananjay
- Company data: where on Tender247 is it (click a bidder name on a result? a "Company"/"Competitor" menu)? Which fields do you want?
- Sample Excels from 2–3 tenders (to confirm `config/field_map.yaml`)
- Keyword list
- Category names to keep + words for each (`config/categories.yaml`)
- Dealer rules (`config/dealer_rules.yaml`: numbers there are placeholders, not agreed)
- How Akademika appears in bidder lists (`our_company_names`)
- Does our Tender247 plan include Excel export or an API?

## Decisions made
- 2026-12-04: Semi-manual collection (save pages by hand + importer); Tender247 API too expensive; no bot-check workarounds
- SQLite database in `data/tenders.db`
- Streamlit dashboard with manual Refresh (no auto-refresh)
- 3–5 second random wait between tenders; one browser, no parallel downloads
- A tender already in the database is never downloaded again
- Winner = rank 1, or a status containing win / winner / awarded / successful / L1 / selected

---

## Session log

### 2026-12-05 — Claude Code — Desk: Filter board, auto-sort, first-time guide
- Collect step 1 = pick Profile Query in Chrome (no keyword typing; board filters locally); link pasting moved to an optional expander.
- **Did:** App pages: Start here (`dashboard/guide.py`), Filter board (`dashboard/filters.py`), Collect, Dashboard.
  Dhananjay asked that the tool add NO keywords itself: removed `config/keywords.txt` and `config/buyer_types.yaml`.
  Everything (keywords, leave-out words, buyer groups + their words, states, portals, part, value, closing dates) is
  his, saved by the app in `config/filters.yaml` (`common.filters()`; empty = no limit). Buyer group =
  `common.buyer_type()` from his groups. Shortlist now keeps every card read; the board decides what shows.
  "Pick up, filter and sort" (no category to choose): import folder `_auto` -> `importer.auto_category()` sorts into
  `data/tenders/<Buyer group>/<State>/<Results|Tenders>/<Year>/<Source>_<ID>` ("Unsorted" if no group fits;
  `Not_matching` if it fails the board: kept, hidden on the Dashboard). 21 tests.

### 2026-12-05 — Claude Code — Tender247 Desk (desktop app)
- **Did:** Built the desktop app Dhananjay asked for. Desktop icon "Tender247 Desk" (`app/tender247-desk.sh`,
  `app/tender247-desk.desktop`, copied to ~/Desktop and ~/.local/share/applications) starts Streamlit on
  localhost:8517 and opens it as a Chrome app window. New **Collect** page (`dashboard/collect.py`): edit keywords,
  open Tender247 Results/Tenders in his own Chrome, paste a link to open it, then **Pick up, file and read**:
  `collector/pickup.py` moves pages (Ctrl+S) + `Tender_<id>.zip` saved in ~/Downloads (last 12 h, `settings.yaml -> pickup`)
  into `data/import/<Category>/<id>/` with a `_keyword.txt`, then runs importer + parser and shows what was filed.
  The tool itself never opens or downloads from Tender247. Dashboard: `width="stretch"` -> `use_container_width=True`
  (installed Streamlit is 1.45, which crashed on it). 17 tests.
- Documents ZIP is optional (Dhananjay does not want all docs): Ctrl+S page alone is filed with bidders.
- Target buyers: `config/buyer_types.yaml` + `common.buyer_type()`; Dashboard "Target buyers only" (on by default), Collect warns on non-targets.
- Page-by-page: Collect -> "Watch for saved pages" (st.fragment every 3 s) reads search LIST pages saved with Ctrl+S
  (`collector/listpage.py`), keeps target-buyer cards in the new `shortlist` table (card = biggest block holding one
  tender link; buyer type from the whole card text), moves the page to data/import/_lists/, and notifies
  ("Page N done... go to the next page") via notify-send + toast. Dhananjay changes pages himself; the tool never
  pages through Tender247. Only tested on a made-up list page.
- **Next:** check on a REAL saved list page that cards and buyer names are read; then Dhananjay saves 2 real result pages (Ctrl+S); check buyer/state/value/bidders in "Just filed"; fix empty xpaths.

### 2026-12-05 — Claude Code — live retry blocked again
- **Did:** Saved buyer-focus keywords in `config/keywords.txt` (University, Skill Development, ITI, Industrial Training
  Institute, Army, Military College). Ran `python -m collector.run --stream results --category Drone_UAV --keyword University --limit 2`:
  STOPPED at once on the Cloudflare page (`/auth/tender`, exit 3). Nothing downloaded. Did not retry.
- **Declined again:** driving Dhananjay's own logged-in Chrome (same reason as 2026-12-04).
- **Next:** semi-manual import (`collector.importer`) with result pages saved by hand for the buyer types above.

### 2026-12-04 — Claude Code — document types + OCR
- **Did:** Tuned `config/doc_types.yaml` on ~360 real files in ~/Documents/dmm/TENDER247: unknown "Other" 310 -> 11.
  New types: Contract, ResultSummary, FinancialResult, Participants, BidDetails, Syllabus. `ignore_text` strips
  signature stamps / eOffice headers. Scanned pages (no real text) are OCR'd with Tesseract (PyMuPDF), and scanned
  PDFs get a searchable `<file>.ocr.txt` (`documents.ocr_text`). 16 tests.
- **Decided:** the 11 "Other" are scanned Marathi letters; Dhananjay says such documents are rare (mostly English),
  so no Hindi/Marathi OCR packs. English OCR only.

### 2026-12-04 — Claude Code — merged v0.2
- **Did:** Merged v0.2 (from claude.ai chat, built on v0.1) into the live-mapped code: kept Profile Query categories,
  results/bidders, document renaming, importer; took v0.2's `--login`, `stop_signals` + `Blocked` (exit 3), slower waits,
  `max_tenders_per_run`, AGENTS rule. Did NOT take v0.2's queue/searches tables (current collector dedupes by DB instead).
  Declined: attaching the robot to a normally opened Chrome to get past Cloudflare (Tender247 charges for automated access).
- **Check:** `pytest -q` (13 tests)

### 2026-12-04 — Claude Code
- **Did:** Committed the previous (unrecorded) session's work: live selectors, Profile Query categories, tenders/results parts, `collector/docs.py` (unzip + rename documents by type), dashboard Part/Source/Documents. 11 tests pass. Tried a live run: blocked by Cloudflare.
- **New request from Dhananjay:** for every result, save all bidder company names (already done: Participants Bidders table -> `<..>_Bidders.csv` -> `bids` table, whether or not Akademika bid) AND each company's data from Tender247 into a companies folder.
- **Then:** Cloudflare blocked the robot browser completely (even with a person passing the check). Dhananjay chose
  semi-manual (API too expensive). Built `collector/importer.py` (reads saved pages with the same xpaths,
  pairs ZIPs, files via shared `store_item()` in `collector/run.py`). Dashboard Refresh now runs importer + parser.
- **Half-done:** nothing; importer only tested on a made-up page.
- **Check:** `pytest -q` (12 tests)

### 2026-12-04 — Claude (claude.ai chat)
- **Did:** Built v0.1: config files, database, collector, parser, dashboard, 6 tests. Tested end-to-end with a made-up tender (parser → dashboard). Fixed price parsing bug ("Rs. 2,50,000").
- **Half-done:** Nothing in code; Tender247 selectors not known yet.
- **Next step:** See "Next step" above.
- **Check:** `pytest -q`
- **Bugs / questions:** See "Questions for Dhananjay".
