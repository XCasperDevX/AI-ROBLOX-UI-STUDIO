# AGENTS.md – Regeln für jede KI in diesem Repository

Gilt für Claude, ChatGPT/Codex, Cursor, GitHub Copilot, Gemini, Windsurf und alle anderen Agenten.

## Roblox-UIs bauen

Wenn die Person eine Roblox-UI will (Menü, Shop, Inventar, HUD, Popup, „mach mir ein UI für …“, ein Bild nachbauen), arbeite **immer** über die Werkzeuge in `ai/` und nach dem festen Ablauf in [`ai/GUIDE.md`](ai/GUIDE.md). Lies die Anleitung zuerst ganz.

- **Mit MCP** (Server `roblox-ui-studio`, in diesem Repo schon eingetragen): Tools `rui_guide`, `rui_documents`, `rui_new`, `rui_patch`, `rui_write`, `rui_validate`, `rui_render`, `rui_lookup`, `rui_export`, `rui_live`, `rui_studio` (Roblox Studio über das Studio-Plugin: importieren, messen, Änderungen zurückholen).
- **Ohne MCP**: dieselben Befehle im Terminal, `python ai/rui.py <befehl>` (Hilfe: `python ai/rui.py help`).

Kurzfassung des Ablaufs: Anleitung lesen → Dokument in `documents/` anlegen → live melden → bauen → prüfen bis 0 Fehler → Vorschau `desktop` und `phone` rendern und selbst kritisch ansehen → verbessern → Export nur auf Wunsch → fertig melden.

Nie: HTML/CSS oder handgeschriebenes Luau als UI, erfundene Properties (nachschlagen mit `rui_lookup`), Beta-Features ohne `features[]`, Änderungen an `schema/examples/` (das sind Referenzen). Roblox Studio nur in einer leeren Test-Place, nie im Spiel der Person.

## Live zusehen

Die Web-App (`app/`, http://127.0.0.1:5173) zeigt der Person, welches Dokument eine KI gerade bearbeitet. Dafür meldest du dich mit `rui_live` (oder `python ai/rui.py live <dok> --thread "<deine KI>: <Aufgabe>" --focus <id> --note "<was du machst>"`): beim Start, nach jeder Änderung, mindestens alle 60 Sekunden, und am Ende mit `done`. `rui_new`, `rui_write` und `rui_patch` melden automatisch. Pipelines dürfen `.rui-live/<thread>.json` direkt schreiben (Format in `ai/rui_core.py`, Funktion `live`).

## Entwicklung am Tool selbst

- Sprache: Die Person schreibt Deutsch (Schweizer Schreibweise, „ss“). Antworten, Notizen und Texte in der UI auf Deutsch.
- Tests: `python -m pytest`. Dokument prüfen: `python ai/rui.py validate <dok>`.
- Git: Branches `claude/<thema>` (andere KIs: `<ki>/<thema>`), Arbeit per Pull Request, nie direkt auf `main`. Vor jedem Push fragen.
- Aufbau des Repos: siehe `README.md`.
