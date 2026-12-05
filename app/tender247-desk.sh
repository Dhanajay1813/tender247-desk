#!/usr/bin/env bash
# Starts the Tender247 Desk app and opens it as its own window in your normal Google Chrome
# (so links from the app open in Chrome tabs where you are already logged in).
cd "$(dirname "$0")/.." || exit 1
PORT=8517
PY="$HOME/anaconda3/bin/python"
if ! curl -s -o /dev/null "http://localhost:$PORT"; then
  nohup "$PY" -m streamlit run dashboard/app.py --server.port $PORT --server.address localhost --server.headless true \
        --browser.gatherUsageStats false > data/app.log 2>&1 &
  for _ in $(seq 1 40); do curl -s -o /dev/null "http://localhost:$PORT" && break; sleep 0.5; done
fi
exec google-chrome --app="http://localhost:$PORT" >/dev/null 2>&1
