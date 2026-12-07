# AI Roblox UI Studio – Regeln für Claude

## Live-Heartbeat: zeigen, woran du gerade arbeitest
Die Web-App (`app/`, http://127.0.0.1:5173) zeigt der Person live, welches Dokument eine KI gerade bearbeitet,
und „Live folgen“ springt genau dorthin. Das funktioniert nur, wenn du einen Heartbeat schreibst:

- Sobald du an einem Roblox UI Document (`.json` mit `"target": "roblox"`) arbeitest, und danach bei jedem
  Speichern, mindestens aber alle 60 Sekunden, solange du daran arbeitest:
  `node tools/rui-live.mjs --thread "<Titel deines Threads>" --doc <pfad/zum/dokument.json> --focus <id des Elements> --note "<was du gerade machst, kurz, Deutsch>"`
- Wechselst du das Dokument, einfach mit dem neuen `--doc` aufrufen. Zwischendateien einer Pipeline
  (z. B. `work/*.json`) nicht melden, nur das Dokument, das die Person sehen soll.
- Am Ende: `node tools/rui-live.mjs --thread "<Titel>" --done`.
- Pipelines (Python) dürfen die Datei direkt schreiben: `<repo>/.rui-live/<thread>.json` mit
  `{"thread", "doc" (absolut oder relativ zum Repo), "focus", "note", "status": "working"|"done", "updatedAt" (ISO)}`,
  erst in eine `.tmp`-Datei, dann umbenennen. `.rui-live/` ist gitignoriert.
- Nach 2 Minuten ohne Heartbeat gilt der Thread als inaktiv.

## Git
- Vor jedem Push fragen. Branches `claude/<thema>`.
