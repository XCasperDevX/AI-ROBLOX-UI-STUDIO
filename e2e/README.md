# E2E: Browser-Renderer gegen Roblox Studio

Vergleicht die Browser-Preview mit der nativen Darstellung in Roblox Studio.

| Teil | Zielort | Stand |
|---|---|---|
| Studio-Importer (`importer.luau`) | `e2e/studio/` | folgt vom Rechner |
| Browser-Screenshots (`shoot-web.js`) | `e2e/` | folgt vom Rechner |
| Vergleich (`compare.js`) | `e2e/` | folgt vom Rechner |
| Schrift-Kalibrierung (`render-cal.js`, Messskript) | `e2e/calibration/` | folgt vom Rechner |
| Gemessene Schriftmetriken | `e2e/calibration/font-metrics.json` | übernommen |
| Berichte | `docs/e2e-reports/` | übernommen |

Ablauf: Dokument in Studio importieren (leere Place, nie ein produktives Spiel), Geometrie (`AbsolutePosition`/`AbsoluteSize`) und Screenshots messen, Browser-Renderer mit denselben Grössen rendern, dann Geometrie-Diff (Toleranz 0,5 px), TextBounds-Diff (1 px) und Pixel-Diff mit Textmaske. Ausgaben landen in `e2e/out/` und werden nicht eingecheckt.
