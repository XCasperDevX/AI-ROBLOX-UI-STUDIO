# AGENTS.md – Regeln für jede KI in diesem Repository

Gilt für Claude, ChatGPT/Codex, Cursor, GitHub Copilot, Gemini, Windsurf und alle anderen Agenten.

## Roblox-UIs bauen

Wenn die Person eine Roblox-UI will (Menü, Shop, Inventar, HUD, Popup, „mach mir ein UI für …“, ein Bild nachbauen), arbeite **immer** über die Werkzeuge in `ai/` und nach dem festen Ablauf in [`ai/GUIDE.md`](ai/GUIDE.md). Lies die Anleitung zuerst ganz.

- **Mit MCP** (Server `swissui-studio`, in diesem Repo schon eingetragen): Tools `rui_guide`, `rui_documents`, `rui_new`, `rui_patch`, `rui_write`, `rui_validate`, `rui_render`, `rui_lookup`, `rui_export`, `rui_live`, `rui_studio` (Roblox Studio über das Studio-Plugin: importieren, messen, Änderungen zurückholen).
- **Ohne MCP**: dieselben Befehle im Terminal, `python ai/rui.py <befehl>` (Hilfe: `python ai/rui.py help`).

Kurzfassung des Ablaufs: Anleitung lesen → Dokument in `documents/` anlegen → live melden → bauen → prüfen bis 0 Fehler → Vorschau `desktop` und `phone` rendern und selbst kritisch ansehen → verbessern → Export nur auf Wunsch → fertig melden.

Nie: HTML/CSS oder handgeschriebenes Luau als UI, erfundene Properties (nachschlagen mit `rui_lookup`), Beta-Features ohne `features[]`, Änderungen an `schema/examples/` (das sind Referenzen). Roblox Studio nur in einer leeren Test-Place, nie im Spiel der Person.

## Stil-Vorbilder (Referenz-Bibliothek)

Für Stil-Ideen darfst du echte Roblox-UIs aus der Bibliothek roblox-ai durchsuchen: MCP `rui_refs` (`search`, `view`, `palette`) oder `python ai/rui.py refs search <wörter>` (Anleitung: [`refs/README.md`](refs/README.md)). **Nur Referenz, nichts kopieren:** Stil ablesen und ein eigenes Design bauen; keine Ausschnitte, Icons, Logos, Figuren, Texte, kein 1:1-Layout eines fremden Spiels. Die Bilder nie committen und nie in Dokumente, Assets oder Exporte übernehmen. `python ai/rui.py refs bench` misst ref2ui an diesen Screens (Ergebnisse bleiben lokal).

## Live zusehen

Die Web-App (`app/`, http://127.0.0.1:5173) zeigt der Person, welches Dokument eine KI gerade bearbeitet. Dafür meldest du dich mit `rui_live` (oder `python ai/rui.py live <dok> --thread "<deine KI>: <Aufgabe>" --focus <id> --note "<was du machst>"`): beim Start, nach jeder Änderung, mindestens alle 60 Sekunden, und am Ende mit `done`. `rui_new`, `rui_write` und `rui_patch` melden automatisch. Pipelines dürfen `.rui-live/<thread>.json` direkt schreiben (Format in `ai/rui_core.py`, Funktion `live`).

## Einrichtung auf einem neuen Rechner: Bilder

Beim Einrichten (README, „Auf einem neuen Rechner“) fragst du die Person **einmal**, wie Bilder erzeugt werden sollen, und erklärst die drei Wege kurz:

**Zeig dabei zuerst die Vergleichsbilder** aus `docs/images/bild-optionen/` (`chatgpt.png`, `openai-api.png`, `lokal.png`, falls vorhanden `vergleich.png`), damit die Person sieht, wie das Ergebnis je Weg etwa aussieht. Zeig sie so, dass die Person sie wirklich sieht: als Bild im Chat, wenn deine Oberfläche das kann, sonst mit Pfad und der Bitte, sie zu öffnen. Sag dazu, dass es Beispiele sind und das Ergebnis je nach Prompt und Modell abweicht. Fehlt ein Bild, sag das, statt eines zu erfinden.

1. **Selbst mit ChatGPT**: gratis im Rahmen ihres Abos, Handarbeit. Prompts stehen in `assets/PROMPTS.md`, Bilder kommen nach `assets/raw/<id>.png`. Einrichten: `python assets/tools/generate.py --set-backend manual`.
2. **OpenAI-API**: automatisch, kostet pro Bild (grob 0.03 bis 0.10 USD pro Icon), braucht API-Guthaben auf platform.openai.com (ChatGPT Plus enthält keins). Einrichten: `python assets/tools/generate.py --set-backend openai`, dann die Person durch [`docs/openai-bilder.md`](docs/openai-bilder.md) führen. Den Schlüssel trägt die Person **selbst** mit `python assets/tools/generate.py --set-key` im Terminal ein.

3. **Lokaler Bildgenerator**: gratis pro Bild, aber die Person muss ihn **selbst auf ihrem PC installieren** (Grafikkarte mit genug Speicher, Einrichtungszeit, Qualität je nach Modell schwächer als die API). Das Projekt liefert nur die Anbindung. Sag das deutlich, bevor die Person diesen Weg wählt. Anforderungen und Installation: [`image-server/README.md`](image-server/README.md) (Windows: `image-server/install.ps1`). Danach: `python assets/tools/generate.py --set-backend local`.

Den Schlüssel nie im Chat erfragen, nie ausgeben, nie in Dateien ausser `.env.local` schreiben, nie committen. Die ChatGPT-Webseite nie fernsteuern (Nutzungsbedingungen von OpenAI). Vor dem ersten bezahlten Lauf `--dry-run` zeigen; das Kostenlimit (`--max-usd`, Standard 2 USD) nur mit Zustimmung der Person erhöhen.

## Entwicklung am Tool selbst

- Sprache: Die Person schreibt Deutsch (Schweizer Schreibweise, „ss“). Antworten, Notizen und Texte in der UI auf Deutsch.
- Tests: `python -m pytest`. Dokument prüfen: `python ai/rui.py validate <dok>`.
- Git: Branches `claude/<thema>` (andere KIs: `<ki>/<thema>`), Arbeit per Pull Request, nie direkt auf `main`. Vor jedem Push fragen.
- Aufbau des Repos: siehe `README.md`.
