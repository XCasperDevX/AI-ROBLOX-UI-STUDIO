@AGENTS.md

## Nur für Claude

- Für Roblox-UIs gibt es zusätzlich den Skill `roblox-ui` (`.claude/skills/roblox-ui/SKILL.md`), er führt durch denselben Ablauf.
- Der MCP-Server steht in `.mcp.json`. Beim ersten Start fragt Claude Code, ob er erlaubt ist: zustimmen.
- Live-Heartbeat ohne Python: `node tools/rui-live.mjs --thread "<Titel>" --doc <dok.json> --focus <id> --note "<was>"`, am Ende `--done`.

## Roblox-UI aus einem Bild nachbauen (ref2ui, geht bei Bild-Vorlagen vor)
Wenn jemand ein Bild (Screenshot, Mockup, Referenz) gibt und eine Roblox-UI daraus will, gilt genau ein Weg:
das Werkzeug `image_to_roblox_ui` (zweiter MCP-Server `ref2ui` in `.mcp.json`) bzw. `python -m ref2ui run <bild>`.
Der Skill `.claude/skills/image-to-roblox-ui/SKILL.md` beschreibt den Ablauf und ist verbindlich.

- Kein eigenes Nachbauen von Hand, kein freies Schreiben von UI-JSON, keine anderen Reihenfolgen.
  Alle Zahlen (Kanten, Farben, Verläufe, Transparenz, Radien, Konturen, Schriftgrösse) misst das Werkzeug.
- Ergebnis nur ausgeben, wenn das Qualitäts-Gate bestanden ist (Exit-Code 0 bzw. `gate_passed: true`).
  Sonst: Befunde aus `report.md` nennen, Szene korrigieren (nur die Szene, nie Messwerte) und erneut laufen lassen.
- Immer die Treue je Bereich aus `report.md` nennen, ehrlich, mit Heatmap.
- Gleiche Eingabe = gleiche Ausgabe: die Vision-Szene ist pro Bild-Hash gecacht (`ref2ui/cache/`).
  Nur mit ausdrücklichem Wunsch `--refresh-vision`.

## Grafik, Rechte, Bilder
- Fremde Screenshots: nichts aus dem Bild übernehmen (keine Ausschnitte, kein Vektorisieren fremder Icons,
  keine Figuren oder Logos). Bild-Slots bekommen eigene Ersatzbilder im gleichen Stil. `--own-assets` nur,
  wenn die Person sagt, dass die Grafik ihr gehört. Geschützte Figuren/Marken (`protected`) nie.
- Bildgeneratoren nur über offizielle APIs (`ref2ui/assets_io.py`), nie Webseiten von KI-Diensten fernsteuern.
- Skills: `roblox-ui-baked-effects` (Glow, Schatten, Unschärfe), `roblox-ui-image-slots` (Icons, Hintergründe,
  Generatoren, Upload), `roblox-figure-render` (Figuren als Roblox-Avatar).

## Roblox Studio
- Nur in der Testplace "Place1" (Baseplate, ungespeichert) arbeiten. Die echte Place ATROAS
  (placeId 114536723317594) nie verändern.
- Import: `e2e/studio/importer.luau`, Figuren: `ref2ui/studio/figure.luau`.
