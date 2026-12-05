# AGENTS.md — Tender247 Dealer Tool (Akademika)

Read this file first, then read HANDOFF.md. Both Claude Code and Codex work on this project, one at a time.

## What this tool does
1. Logs into Tender247 with Akademika's account.
2. Keywords, buyer groups, states, portals etc. are the user's own, set on the app's Filter board (`config/filters.yaml`). Never pre-fill them.
3. Downloads each tender's Excel files and documents.
4. Files them into `data/tenders/<Category>/<Year>/<Tender ID>/`.
5. Reads the Excels and pulls the needed fields (bidder, price, rank, winner, buyer, state, date) into one SQLite database: `data/tenders.db`.
6. Shows everything in a Streamlit dashboard with a manual **Refresh** button, filters, and a dealer view (dealer/partner, competitor, occasional).

## Project layout
```
config/        settings.yaml (Tender247 URLs + page selectors), filters.yaml (written by the app), categories.yaml,
               dealer_rules.yaml, field_map.yaml (Excel header names), .env (login – never commit)
common.py      shared paths, config loading, SQLite schema
collector/     login + search + download (Selenium)
parser/        reads downloaded Excels into the database
dashboard/     Streamlit app (app.py)
data/          downloads + tenders.db (never commit)
tests/         sample Excels + tests
```

## How to run
```bash
pip install -r requirements.txt --break-system-packages
python -m collector.run --login  # once: log in by hand, saved in data/chrome_profile
python -m collector.run        # slow download (stops by itself on a block page; wait hours then)
python -m collector.importer   # or: file pages/ZIPs saved by hand into data/import/<Category>/
python -m parser.run           # read Excels into the database
streamlit run dashboard/app.py # open the dashboard
pytest                         # run tests
```

## Rules
- Read HANDOFF.md before changing anything.
- Commit to git after every working step, with a clear message.
- Never commit `config/.env` or anything in `data/`.
- Be gentle with Tender247: keep the waits in settings.yaml; never run parallel downloads.
- Never add code that hides automation or gets past Cloudflare/captcha/challenge pages. On a block page, stop.
- Do not re-download a tender already in the database.
- Keep changes small. If a big design change is needed, write it under "Questions for Dhananjay" in HANDOFF.md instead of doing it.
- Only one agent works at a time. Never run Claude Code and Codex on this folder together.

## Before you stop (always — finished, stuck, or out of usage)
Update HANDOFF.md:
1. What you did this session
2. What is half-done (file + function)
3. The exact next step, written as an instruction
4. The command to check it works
5. Open bugs and questions for Dhananjay

Then commit: `git add -A && git commit -m "handoff: <short summary>"`
