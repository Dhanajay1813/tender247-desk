# HANDOFF.md — the baton

Newest entry on top. Every agent adds an entry before stopping.

---

## Current status
- **Overall:** v0.1 built and tested with made-up files. Not yet run against real Tender247.
- **Last worked by:** Claude (claude.ai chat)
- **Last updated:** 2026-12-04

## Next step (do this first)
1. Fill `config/settings.yaml` → `login_url`, `search_url` and every `selectors:` value marked TODO,
   by inspecting the real Tender247 pages (logged in, in Chrome DevTools).
2. Copy `config/.env.example` to `config/.env` and add the Tender247 login.
3. Add 1 keyword to `config/keywords.txt` and test: `python -m collector.run --keyword "<keyword>"`.
4. Open a downloaded Excel in `data/tenders/...`, compare its column headers with
   `config/field_map.yaml`, add any missing header names, then `python -m parser.run --all`.

## Check it works
```bash
pytest -q                         # 6 tests, all must pass
python -m collector.run           # prints "Setup needed: ..." until step 1-3 are done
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
- None known. Collector has never run against Tender247, so expect selector/timing fixes.

## Questions for Dhananjay
- Sample Excels from 2–3 tenders (to confirm `config/field_map.yaml`)
- Keyword list
- Category names to keep + words for each (`config/categories.yaml`)
- Dealer rules (`config/dealer_rules.yaml`: numbers there are placeholders, not agreed)
- How Akademika appears in bidder lists (`our_company_names`)
- Does our Tender247 plan include Excel export or an API?

## Decisions made
- SQLite database in `data/tenders.db`
- Streamlit dashboard with manual Refresh (no auto-refresh)
- 3–5 second random wait between tenders; one browser, no parallel downloads
- A tender already in the database is never downloaded again
- Winner = rank 1, or a status containing win / winner / awarded / successful / L1 / selected

---

## Session log

### 2026-12-04 — Claude (claude.ai chat)
- **Did:** Built v0.1: config files, database, collector, parser, dashboard, 6 tests. Tested end-to-end with a made-up tender (parser → dashboard). Fixed price parsing bug ("Rs. 2,50,000").
- **Half-done:** Nothing in code; Tender247 selectors not known yet.
- **Next step:** See "Next step" above.
- **Check:** `pytest -q`
- **Bugs / questions:** See "Questions for Dhananjay".
