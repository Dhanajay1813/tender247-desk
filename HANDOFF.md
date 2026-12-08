# HANDOFF.md — the baton

Newest entry on top. Every agent adds an entry before stopping.

---

## Current status
- **Overall:** "Tender247 Desk" desktop app works end to end on made-up pages (33 tests). Database still has
  0 tenders: NOTHING REAL HAS BEEN FILED YET. Target: in daily use by the weekend of 2026-12-12. Dhananjay browses
  Tender247 in his own Chrome and saves pages with Ctrl+S; the app reads list pages (Watch + pop-up per page),
  shortlists by his Filter board, picks up saved tender pages from ~/Downloads, filters, sorts into folders, reads
  bidders, shows the Dashboard. Not yet tried on a REAL saved list page or result page.
- **Live collector** (`collector/run.py`): stops at Tender247's security check (exit 3), last tried 2026-12-05.
- **Last worked by:** Claude Code
- **Last updated:** 2026-12-08 (session 4)

## Online version (updated 2026-12-08)
- Live at https://tender247-desk-w3zjucqmjxal8vpxtwk6v9.streamlit.app (private; invite viewers under Share).
- `dashboard/online.py` = read-only Today + Analytics + Dashboard for Streamlit Community Cloud (main file path
  `dashboard/online.py`). Visitor uploads **Tender247_online.zip** (PC app: Today → ⬇ File for the online app =
  tenders.db backup + filters.yaml) or a bare tenders.db; used per visit, never stored. `common.use_uploaded()` points
  db()/filters() at the upload per visit (threading.local); `common.online()` hides 👍/👎, suggestions, folders.
  Code is in a PRIVATE GitHub repo (Dhanajay1813/tender247-desk); `data/`, `config/.env`, `config/filters.yaml` are
  git-ignored and must stay out of it.
- Windows-ready bits: Watch lock (msvcrt on Windows), auto-file chain without `sh`, Open the folders via os.startfile.
  Draft portable launchers in `app/portable/` (Start-Tender247-Desk.bat, start-tender247-desk.sh,
  requirements-app.txt), not yet packaged/tested on a real Windows PC.

## Next step (do this first)
000. (2026-12-08, session 4) BIG FEATURE PUSH DONE, NEEDS THE FIRST REAL RUN. Plan agreed with Dhananjay: in daily
   use by the weekend. Do in order, with him at Chrome:
   a. He restarts the app (Desktop icon), turns on **Watch Downloads** (sidebar), installs T247 Run (Start here
      → Once), opens Results and presses Start for 1-2 pages. Check "Bidders by state" + Dashboard tabs.
   b. Fix what the real run shows (empty fields, missed cards). Then a bigger catch-up run.
   c. One real Active Tenders list page (Ctrl+S) → check Today shows closing date / value / state.
   d. One real result page + Download All ZIP → check auto-filing (sidebar "📁 Filed …") and GeM PDF bidders.
   e. Ask him for: competitor names (Filter board → My competitors), dealer-candidate numbers
      (dealer_rules.yaml → candidates), whether Tender247 plan has Excel export/API.
00. (2026-12-07, session 3) T247 RUN EXTENSION BUILT, NOT YET RUN BY DHANANJAY. `extension/` (MV3, unpacked):
   Start/Stop panel on https://www.tender247.com/auth/result*. For each card matching Filter board keywords it
   clicks LIST OF BIDDERS, copies the table (full names from profile slug), Close; saves
   `T247_run_<time>_p<N>.json` per page to Downloads; scrolls to load next 20 (list is infinite scroll, 20/load).
   Steady pace from settings.yaml -> runner (5 s gap, 120 s rest every 5 pages, 25 pages max), stops on
   collector.stop_signals. Dhananjay asked for randomised "human-like" timing: REFUSED (hides automation,
   AGENTS.md rule 7). Bookmarklets are blocked by Tender247's CSP (nonce script-src) -> extension instead.
   `collector/runfile.py`: write_config() -> extension/runner_config.json (git-ignored; written on Collect page
   load + Filter board Save); process_new() (Watch) -> shortlist + store_item(results, auto_category, by_state)
   + parse_tender; bidders_by_state() -> Collect "Bidders by state" table + CSV download.
   Reading code checked live (read-only) on his Awarded list: 40/40 cards, bidder table of R12940416 OK.
   NEXT: he installs it (chrome://extensions -> Developer mode -> Load unpacked -> ~/tender247-tool/extension),
   reloads the Results tab, sends his FULL keyword list (Filter board still has only 4), presses Start.
   Watch the first page's JSON + "Bidders by state". Goal he stated: bidder names by state (state of the
   tender) with tender name, only for relevant results.
0. (2026-12-07, session 2) LIVE MODE WORKS. Claude reads Tender247 tabs that Dhananjay puts in Claude's Chrome
   tab group (right-click tab -> Add tab to group). Claude only READS: never clicks, pages or navigates Tender247.
   "save" = Claude runs `collector/grab_list.js` (javascript tool) on the open list tab: it writes a small
   `T247_list_<time>.html` into ~/Downloads that `listpage.read_list()` reads unchanged (tested on a real Today
   page: 6/6 cards, card text holds T247 ID, bid value, EMD, closing date, title, buyer - city, state, portal).
   Plan agreed with Dhananjay: a Claude session runs once a day with the daily user (zero knowledge);
   heavy one-time catch-up first, then small daily runs. Start a Monitor live feed (Downloads, DB counts,
   app.log errors) at session start; re-arm every 30 min while he is active.
   NEXT: he clicks Active Tenders (not Today), searches "raspberry pi" (Relevant Word), turns on Watch
   (Collect page), says "save" per page. Check shortlist + board matches. Then same for Results -> Total Results.
   The test file ~/Downloads/T247_list_20261207T060119.html (Today, 6 cards) is waiting for Watch.
   Ideas agreed but NOT built: "Copy my keywords" button (paste into Tender247 Profile Query once);
   "Open Tender247" opens Active Tenders, not Today; a 3-step picture guide on Start here for the daily user;
   file live TENDERS straight from list cards (card text has enough fields). Ask him whether Tender247
   has an Export/Excel button on lists (not answered yet).
   Older notes: his Filter board keywords: raspberry pi 5, DSO, multimeter, digital multimeter. He asked for
   keyword highlight in the shortlist (not built) and Analytics -> Result list + "List of Bidders" (not mapped).
1. With Dhananjay: open the app (Desktop icon "Tender247 Desk"), fill the Filter board, turn on Watch, save ONE
   real Profile Query list page (Ctrl+S). Check `collector/listpage.read_list()` finds every card and that the card
   text holds buyer/state/value. Fix card detection if not (test with that page; do not commit it, it is in data/).
2. Save ONE real result page (Ctrl+S) -> Collect step 5. Check buyer/state/value/bidders in "Just filed"; fix any
   empty field's xpath in `config/settings.yaml -> streams.<part>.fields`.
3. Requested by Dhananjay, not built yet:
   a. "Open next" button in the shortlist (opens the next to-open tender in his Chrome via st.link_button) and
      auto-filing while Watch is on (call pickup(AUTO) + importer + parser inside `collect._watch()` when a
      saved tender page appears) so step 5's button is no longer needed.
   b. If list cards hold enough data: file live TENDERS straight from list pages (no opening each).
4. Company data: Company Profile reader is BUILT (see 2026-12-07 log). Next: Dhananjay files his 2 saved pages
   (Collect -> Step 6 -> "Read saved company pages") and checks "Companies on file". Company Profile has NO
   contact data (address/GST/phone/website); Dhananjay wants that from Google by company name. Built: a Google
   "Search" link per company (opens in his Chrome). Dhananjay wants ONLY phone number + address (no GST).
   Built: Phone/Address columns he types into in Step 6 (`company_contacts` table). Do NOT scrape google.com.
5. Read bidders from result documents too: GeM FinancialResult / Participants / Contract PDFs, NIC
   ResultSummary HTML. Test on ~/Documents/dmm/TENDER247 (read-only reference, never commit).

## Check it works
```bash
pytest -q                         # 21 tests, all must pass
app/tender247-desk.sh             # opens the app; check all 4 pages load
```

## What exists
| Part | File | State |
|---|---|---|
| App shell + pages | `dashboard/app.py`, `guide.py`, `filters.py`, `collect.py` | Done, tested headless (AppTest) |
| Filter board | `config/filters.yaml` via `common.filters()` | Done; empty until Dhananjay fills it |
| List-page reader | `collector/listpage.py` | Done on made-up page; real layout unchecked |
| Pickup + auto-sort | `collector/pickup.py`, `importer.auto_category()` | Done + tested |
| Importer / store | `collector/importer.py`, `run.store_item()` | Done + tested |
| Documents + OCR | `collector/docs.py`, `config/doc_types.yaml` | Done, tuned on ~360 real files |
| Parser | `parser/excel.py`, `parser/run.py` | Done + tested |
| Dealer view | `dashboard/dealers.py` | Done; thresholds in dealer_rules.yaml are placeholders |
| Live collector | `collector/run.py` | Selectors mapped; stops at the site's security check |

## Half-done work
- None in code.

## Open bugs
- Installed Streamlit is 1.45: `width="stretch"` crashes; use `use_container_width=True`.

## Questions for Dhananjay
- Dealer rules (`config/dealer_rules.yaml`): numbers are placeholders.
- Does the Tender247 plan include Excel export of lists, or API / automated access? (would make collection hands-free)

## Decisions made
- 2026-12-07: Bidder phone/address stay manual (typed in Step 6). No Google Places / search API: the main
  tender tracker matters more. Don't push automating contacts.
- 2026-12-05: Dhananjay's own words only (no pre-filled keywords/buyers); Filter board; auto-sort by buyer group/state.
- 2026-12-05: Documents ZIP optional; Ctrl+S page alone is enough.
- 2026-12-04: Semi-manual collection (save pages by hand); Tender247 API judged too expensive at the time.
- SQLite in `data/tenders.db`; Streamlit app; a tender already in the DB is never fetched again.
- Winner = rank 1, or a status containing win / winner / awarded / successful / L1 / selected.

---

## Session log

### 2026-12-08 (late night) — Claude Code — accuracy push (approved by Dhananjay)
- Matching: common.found_words() = specific keywords alone + broad keywords (filters.yaml weak_keywords) only with a
  lab word (lab_words, default LAB_WORDS_DEFAULT); common.left_out_reason() = leave-out word | spare part/chip
  (PARTS_RE) | abroad (ABROAD_RE). Used by filters._common, insights, collect, runfile, reports AND extension
  (content.js 0.1.2, gets weak_keywords/lab_words/parts_re/abroad_re via runner_config.json). Reload extension!
- His filters.yaml changed: 17 broad words moved to weak_keywords; +14 leave-outs (welding, SCADA, video
  conferencing, interactive panel, furniture, beaker, flask, boiling point, geiger, as a service, web camera,
  headphones, earphones, malware). Backup of before: scratchpad filters.before_accuracy.yaml (not durable).
  Live matches 56 -> 35 (all removals checked by hand = junk); results shown 34 -> 26 (8 hidden, all junk).
- live_matches dedupes the same tender (corrigendum) -> "Copies" column; Qty read from cards.
- Today: "Useful?" 👍/👎 column (table feedback), accuracy %, suggested leave-out words (one click). Filter board:
  Safety check (would the change hide 👍 tenders?). Results missing bidders box (runfile.INCOMPLETE_SQL).
- Incomplete results (<=1 bidder, not AOC) are left out of done_ids/seen_ids so T247 Run reopens them;
  runfile._update_result adds the fuller bidder list. parser.run uses GeM PDFs when sheets give <=1 row and sets
  source GeM. Result cards carry no portal -> source stays Unknown otherwise.
- Analytics: win rate only from 3+ bids (insights.win_rate), "based on N" note, outlier warning, KPI "Typical result
  value" (median) instead of total.

### 2026-12-08 (night) — Claude Code — folder Excels + Analytics page
- Competitors saved (11, his "all of them"): Vi Microsystems, Nvis, Digitoad, VVDN, Techlab, Fugen Tech, Kalpana
  Scientific, Excel Technologies, J-Tech, GM Electronics, Scientech. Dealer candidates now 4.
- collector/reports.py: <State>_Summary.xlsx in every Buyer group/State folder (results, bidders, companies, live
  tenders), <Group>_Summary.xlsx, Tender247_All.xlsx (+ competitors, dealer candidates, by state). Live-only states
  get a folder too. Watch rebuilds in the background; also after auto-filing. Today page: open folders / update /
  download buttons.
- dashboard/analytics.py: new "Analytics" page. Speed fix: buyer_type() got groups passed once (was re-reading
  filters.yaml per card, 3.7 s for 1,147 cards) in analytics, today, collect, reports.
- Daily-routine test (Results Start should stop quickly) NOT done: Tender247 Results showed 0 everywhere in the
  evening (maybe year box 2026 / site maintenance). Do it tomorrow morning.

### 2026-12-08 (evening) — Claude Code — first REAL results catch-up
- Results list (Total Results 3.31 K) read to ~3,160 with T247 Run; stopped there at Dhananjay's wish and
  marked covered by hand (data/.results_caught_up) -> daily runs stop after 3 already-read pages.
- 37 results filed (34 pass the board), 109 bidder rows, 83 companies. Many results are "Financial (Refer To
  Docs.)" = no bidder table on Tender247: bidders only in the documents ZIP (GeM PDF reader handles it).
- The Tender247 tab reloaded by itself twice with ~2,000-3,000 results loaded (likely Chrome Memory Saver / low RAM).
  Asked him to keep tender247.com always active. Run recovers by skipping read pages (known_page_gap 1 s).
- Rests were removed for the test at his request, then PUT BACK (120 s / 5 pages, 300 s / 25 pages).
- Fixes today: MSME buyer group split at its comma ("Micro" matched "Micro Controller") -> group words now ';';
  runfile._passes safety net; names %2F decoded; empty bidder list -> winner from card; state from title;
  extension checks buyer words on the buyer name (reload extension once to pick this up).
- NEXT: Dashboard check with him (Dealer candidates, Prices, Bidders by state); his competitor names; daily
  routine test tomorrow (Active Tenders scroll+save, Results Start -> should stop quickly).

### 2026-12-08 (later) — Claude Code — first REAL live-tender run
- Active Tenders = infinite scroll, no pages (20 per load). Dhananjay's Active list = 1.15 K; all 1,147 read
  (he asked Claude to scroll it: steady 5 s per load via javascript_tool, stops on security check; none seen).
  grab_list.js saves everything loaded at once. 66 match (education buyers only).
- Filter board changed at his request: Education buyer group + "only my buyer groups" ON; many leave-out words
  (embedded parts, dam, CNC, manpower outsourcing, ISBN, journal, security audit, speaker, projector, medical...).
  He wants ONLY Akademika-relevant, education-buyer tenders (memory: tender247-relevance-strict).
- Fixed: cards cut at 1000 chars lost the state (common.clip keeps head+tail); T247 Run crash on first match
  (`matched` counter hid the matcher function); extension now also needs a buyer-group word (buyer_words);
  two app windows raced on the same file (Watch now takes a lock, data/.watch.lock).
- NEXT: Results with T247 Run (not yet run). 14 live cards still have no state: check their text.

### 2026-12-08 — Claude Code — feature push for weekend rollout
- Dhananjay asked for everything useful except an automatic backup (PC can't handle it yet).
- GeM result PDFs → bidders (`parser/gem_pdf.py`): checked on all 53 real GeM result PDFs in the reference
  folder (not committed): names, prices, ranks, statuses read. Used only when a tender has no bid sheet.
- Today page; Watch moved to the sidebar (fixes app.log filling with "fragment does not exist" every 3 s when
  leaving Collect with Watch on) and now auto-files saved tender pages in the background (Step 5 = backup).
  A ZIP that arrives after its page was filed is NOT attached (left in Downloads): wait is 60 s.
- Shortlist highlighted view; Dashboard tabs Dealer candidates / Prices / Competitors / Akademika; one Excel
  download; Bidders by state download is now real .xlsx. Start here rewritten as a 3-step daily routine.
- Not done: picture screenshots in the guide (needs real screens); automatic backup (declined by him).

### 2026-12-07 — Claude Code — T247 Run extension + bidders by state
- Mapped Results list: 20 cards per load (scroll = next page), LIST OF BIDDERS = role=dialog table
  COMPANY NAME/TECHNICAL/FINANCIAL/AOC/RATES/RANK + Close button; card title sometimes "short... full".
- Built extension/ + collector/runfile.py + Collect section + test (24 tests pass).

### 2026-12-07 — Claude Code — live reading via Claude in Chrome
- Claude in Chrome connected; Dhananjay moved his Tender247 Tenders + Results tabs into Claude's tab group.
  Both were on "Today" (6 tenders / 0 results) = why searches looked empty.
- Explained: app keywords filter SAVED pages locally; they do not search Tender247. Declined again: Claude
  clicking/paging Tender247 in his account (automation; site blocks robots, charges for automated access).
- Built `collector/grab_list.js`: Claude saves the open list page into Downloads on "save" (no Ctrl+S).
  23 tests still pass (no Python changed).

### 2026-12-07 — Claude Code — Company Profile reader
- **Learned:** company data = Analytics -> Company Profile -> search company (right side). It holds bid
  analytics only (no address/GST/contact). Akademika appears as "akademika lab solutions" (set in dealer_rules.yaml).
- **Did:** `collector/company.py` reads saved Company Profile pages (URL `/auth/analytics/company-profile`,
  `settings.yaml -> company_profile`): name, 6 summary boxes (count + ₹), state table, top departments, ownership,
  results list (id -> `R<id>`, stage, dates, winner, place, buyer, contract/estimated value). New tables
  `companies`, `company_states`, `company_results`; pages moved to `data/companies/<Company>/<date-time>/`.
  `company_key()` matches 'M/S X Pvt Ltd' with 'x private limited'. `to_look_up()` = bidders + winners not on file,
  Akademika left out. Watch files company pages too; Collect Step 6 shows Bidders to look up / Companies on file
  with Google links. Checked on Dhananjay's 2 real pages (anshuman tech, akademika): all fields read. Page shows only
  5 results until "View More" is clicked; the app warns.
- Contact data: Dhananjay needs only phone + address. Step 6 tables have editable Phone/Address + "Save phone and
  address" (`company.save_contact()` / `contacts()`, table `company_contacts`, keyed by company_key, so it works for
  bidders not yet looked up too). 23 tests.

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
