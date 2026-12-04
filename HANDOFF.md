# HANDOFF.md — the baton

Newest entry on top. Every agent adds an entry before stopping.

---

## Current status
- **Overall:** Collector mapped to live Tender247 (Profile Query categories, tenders + results parts, document typing). Never completed a real run: **blocked by Cloudflare bot check** (see Open bugs).
- **Last worked by:** Claude Code
- **Last updated:** 2026-12-04

## Next step (do this first)
1. Get Dhananjay's answer on the Cloudflare login (see Questions). If "log in by hand": change
   `collector/run.py: login()` to open the home page, wait (up to ~5 min) for the URL to contain `/auth/`,
   with a printed message asking the person to pass the check and log in. Do NOT add stealth/anti-bot-evasion tools.
2. Then test: `python -m collector.run --stream results --category Drone_UAV --limit 2`.
3. Company data (new request): on one real result page, find what a bidder name in the
   "Participants Bidders" table links to (company profile?). Then add a `companies` table + folder
   `data/companies/<Company>/` saving that page's data. Not built yet: page never seen.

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
- **Login blocked:** www.tender247.com now shows a Cloudflare "Performing security verification" page to the
  Selenium browser; login form never appears (`login()` fails on `input[name=emailId]`). Seen 2026-12-04.

## Questions for Dhananjay
- Cloudflare check blocks the automatic login. OK to switch to: tool opens Chrome, you pass the check and log in by hand, tool continues?
- Company data: where on Tender247 is it (click a bidder name on a result? a "Company"/"Competitor" menu)? Which fields do you want?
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

### 2026-12-04 — Claude Code
- **Did:** Committed the previous (unrecorded) session's work: live selectors, Profile Query categories, tenders/results parts, `collector/docs.py` (unzip + rename documents by type), dashboard Part/Source/Documents. 11 tests pass. Tried a live run: blocked by Cloudflare.
- **New request from Dhananjay:** for every result, save all bidder company names (already done: Participants Bidders table -> `<..>_Bidders.csv` -> `bids` table, whether or not Akademika bid) AND each company's data from Tender247 into a companies folder.
- **Half-done:** nothing in code.
- **Check:** `pytest -q`

### 2026-12-04 — Claude (claude.ai chat)
- **Did:** Built v0.1: config files, database, collector, parser, dashboard, 6 tests. Tested end-to-end with a made-up tender (parser → dashboard). Fixed price parsing bug ("Rs. 2,50,000").
- **Half-done:** Nothing in code; Tender247 selectors not known yet.
- **Next step:** See "Next step" above.
- **Check:** `pytest -q`
- **Bugs / questions:** See "Questions for Dhananjay".
