#!/usr/bin/env bash
# AI Roblox UI Studio starten (macOS/Linux). Erster Start richtet alles ein.
# Danach im Browser: http://127.0.0.1:5173
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
cd app
[ -d node_modules ] || npm install --no-audit --no-fund
(sleep 2; (command -v open >/dev/null && open http://127.0.0.1:5173) || (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:5173) || true) &
npm run dev
