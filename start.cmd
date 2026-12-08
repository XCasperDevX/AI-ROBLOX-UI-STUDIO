@echo off
rem AI Roblox UI Studio starten (Windows). Erster Start richtet alles ein.
rem Danach im Browser: http://127.0.0.1:5173
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Python-Umgebung wird eingerichtet ...
  python -m venv .venv || (echo Python 3.11+ fehlt: https://www.python.org/downloads/ & pause & exit /b 1)
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt
cd app
if not exist node_modules (
  echo Web-App wird eingerichtet ...
  call npm install --no-audit --no-fund || (echo Node.js 20+ fehlt: https://nodejs.org/ & pause & exit /b 1)
)
start "" http://127.0.0.1:5173
npm run dev
