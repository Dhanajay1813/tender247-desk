# HANDOFF.md — the baton

Newest entry on top. Every agent adds an entry before stopping.

---

## Current status
- **Overall:** Automatic collector is blocked by Tender247's Cloudflare check, so the tool now works semi-manually: Dhananjay saves pages + ZIPs in normal Chrome, `python -m collector.importer` files them. Not yet tried on a real saved page.
- **Last worked by:** Claude Code
- **Last updated:** 2026-12-04

## Next step (do this first)
1. Dhananjay saves 1-2 real result pages (Ctrl+S -> "Webpage, Complete") + their "Download All Documents" ZIPs
   into `data/import/Drone_UAV/`. Run `python -m collector.importer` then `python -m parser.run`.
   Check buyer/state/value/bidders came through; if a field is empty, fix its xpath in `config/settings.yaml`
   by looking at the saved HTML. Check what name the ZIP gets (for pairing several tenders in one folder).
2. Company data (request): in a saved result page, see what a bidder name links to. Then add a `companies`
   table + `data/companies/<Company>/` folder from saved company pages (same import idea).

## Check it works
```bash
pytest -q                         # 12 tests, all must pass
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
