# Referenz-Bibliothek (roblox-ai)

Echte Roblox-UIs als **Stil-Vorbild** und als **Prüfbilder für ref2ui**. Quelle:
[github.com/isaiahagi/roblox-ai](https://github.com/isaiahagi/roblox-ai) (Code MIT; die Bilder gehören den
jeweiligen Spielen und Autoren).

**Nur Referenz, nichts kopieren.** Stil ablesen (Farbrollen, Kontrast, Dichte, Abstände, Schriftcharakter,
Rahmen, Zustände) und ein eigenes Design bauen. Keine Ausschnitte, Icons, Logos, Figuren, Schriftzüge oder Texte
übernehmen, kein Layout eines fremden Spiels 1:1 nachbauen. Die Bilder werden nie committet und nie in Exporte,
Vorlagen oder Asset-Uploads übernommen.

## Was im Repo liegt und was nicht

| Pfad | Inhalt | im Repo |
|---|---|---|
| `refs/README.md` | diese Anleitung | ja |
| `refs/bench.json` | Auswahl der Prüfbilder: Pfad in roblox-ai, fester Commit, Grösse, SHA-256, Art | ja (keine Bilder) |
| `refs/library/` | lokale Kopie von roblox-ai (Sparse-Klon) | nein, gitignored |
| `refs/scenes/` | Vision-Szenen der Prüfbilder (`<id>.scene.json`) | nein, gitignored |
| `refs/bench-out/` | Läufe, Berichte, Heatmaps, `BENCH.md`, `history.jsonl` | nein, gitignored |

## Holen

```bash
python ai/rui.py refs fetch                       # ui-styles, game-refs, x-refs (~60 MB), fester Commit
python ai/rui.py refs fetch --with thumbnails,logos
python ai/rui.py refs fetch --latest              # neuester Stand statt des festen Commits
python ai/rui.py refs status
```

Braucht nur `git`. Wer roblox-ai schon woanders geklont hat: `RUI_REFS_DIR=<pfad>` setzen.

## 1. Stilquelle für die KI (Design-Intelligenz)

```bash
python ai/rui.py refs search pet shop             # Rangliste; deutsche Wörter gehen auch (inventar, belohnung ...)
python ai/rui.py refs search horror --kind game   # Spiele mit Genre und Kunst-Notiz
python ai/rui.py refs search "daily rewards" --kind post   # Creator-Posts auf X (nur Link + Notiz)
python ai/rui.py refs view <pfad> [<pfad> ...]    # verkleinerte Kopie nach out/refs/ zum Ansehen
python ai/rui.py refs palette <pfad>              # dominante Farben mit Anteil
```

Per MCP: Tool `rui_refs` (`action`: `status`, `fetch`, `search`, `view`, `palette`) im Server `swissui-studio`.
`view` liefert die Bilder direkt an die KI. Jede Antwort enthält die Regel „nur Referenz, nichts kopieren“.

Optional zusätzlich der Original-MCP-Server von roblox-ai (braucht [uv](https://docs.astral.sh/uv/)), z. B. für
Bild-Bögen und die Medien der Creator-Posts: `python ai/rui.py refs fetch --with tools`, dann

```bash
claude mcp add roblox-refs -- uv run --project refs/library/tools roblox-refs-mcp --root refs/library
```

## 2. ref2ui-Benchmark

`refs/bench.json` listet 20 Screens (Shops, Inventare, Belohnungen, Menüs, HUDs; echte Spiele und Community-Entwürfe).

```bash
python ai/rui.py refs bench-list                  # welche Bilder und Szenen lokal da sind
python ai/rui.py refs bench                       # alle Screens mit Szene durch `python -m ref2ui run`
python ai/rui.py refs bench --only community-daily-calendar,gag-seed-shop
python ai/rui.py refs bench --api                 # fehlende Szenen über die Claude-API erzeugen lassen
```

Ablauf je Screen: Szene aus `refs/scenes/<id>.scene.json` (sonst mit `--api` über ref2ui, sonst wird
`refs/bench-out/<id>/vision-prompt.md` geschrieben: eine KI sieht das Bild an, schreibt die Szene nach Schema
dorthin, `python -m ref2ui validate <szene>`, dann erneut `refs bench --only <id>`). ref2ui legt Szenen sonst
in seinen versionierten Cache; der Benchmark verschiebt sie nach `refs/scenes/`, damit nichts aus fremden
Screens ins Repo gelangt.

Ergebnis: `refs/bench-out/BENCH.md` mit Gate, UI-Treue, Gesamtbild-Treue, Geometrie, schwächsten Bereichen,
Heatmap-Link und Veränderung zum letzten Lauf (`history.jsonl`). Exit-Code immer 0; die Zahlen sind ein Mass,
kein Test, der scheitert.
