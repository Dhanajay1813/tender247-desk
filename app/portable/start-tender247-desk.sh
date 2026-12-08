#!/usr/bin/env bash
# Linux / Mac: run this to start Tender247 Desk. The first start installs what it needs (about 5 minutes).
cd "$(dirname "$0")" || exit 1
PORT=8517
if [ ! -x .venv/bin/python ]; then
  echo "First start: installing, please wait about 5 minutes..."
  python3 -m venv .venv || { echo "Install Python 3 first (e.g. sudo apt install python3-venv)"; exit 1; }
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements-app.txt || { rm -rf .venv; echo "Install failed: check the internet and try again"; exit 1; }
fi
mkdir -p data
(fuser -k "$PORT/tcp" || lsof -ti tcp:$PORT | xargs -r kill) >/dev/null 2>&1; sleep 1
nohup .venv/bin/python -m streamlit run dashboard/app.py --server.port $PORT --server.address localhost --server.headless true \
      --browser.gatherUsageStats false > data/app.log 2>&1 &
for _ in $(seq 1 60); do curl -s -o /dev/null "http://localhost:$PORT" && break; sleep 0.5; done
for c in google-chrome google-chrome-stable chromium "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
  command -v "$c" >/dev/null 2>&1 || [ -x "$c" ] && exec "$c" --app="http://localhost:$PORT" >/dev/null 2>&1
done
xdg-open "http://localhost:$PORT" 2>/dev/null || open "http://localhost:$PORT"
