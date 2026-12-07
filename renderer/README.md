# renderer: Browser-Preview nach Roblox-Regeln (Prototyp)

`renderer.js` baut aus einem Roblox-UI-Dokument einen Baum, wendet StyleSheets an (Tokens über StyleDerive, Selektoren mit Tags, `>`/`>>`, `@Query`, `:Hover`/`:Press`, Pseudo-Instances `::UICorner`/`::UIPadding`/`::UIScale`), rechnet das Layout selbst (UDim2, AnchorPoint, UIPadding, UIListLayout, UIGridLayout, UISizeConstraint, AutomaticSize, ScrollingFrame, UIScale) und zeichnet mit absolut positionierten DIVs.

Dokumente mit `screens[]` (Schema v2.0.2) werden pro ScreenGui gerechnet: eigener `styleLink`, eigene `ScreenInsets` und StyleQueries; gezeichnet nach `DisplayOrder`, `Enabled` (auch per `$state`) blendet eine ScreenGui aus. Ältere Dokumente mit `root` laufen unverändert. Von `services` wird nur `GuiService.TouchControlsEnabled` ausgewertet (Touch-Zonen der Play-Vorschau). StyleQuery und Layout laufen im Wechsel, höchstens 3 Runden.

- Schriftmetriken und Darstellungs-Kalibrierung kommen aus `e2e/calibration/` (`font-metrics.json`, `render-cal.js`); damit entsprechen die Textbreiten den Roblox-TextBounds.
- `index.html`: lädt `doc.js` und `font-metrics.js` (beide von `e2e/prepare.js` erzeugt) und rendert. URL-Parameter: `w`, `h`, `inset`, `metrics=0`, `theme=<stylesheet-id>`, `input=Touch`, `press=<id,...>`, `play=1` (Play-Vorschau: ScreenGui nach ScreenInsets, Topbar 58 px), `notch=<px>`, `zones=1` (CoreGui-Sperrzonen als Platzhalter).
- `window.__rui` liefert das Layout-JSON (gleiche Felder wie die Studio-Messung, plus `screen` je Element) und `screens` (id, Name, DisplayOrder, ScreenInsets, Enabled, StyleLink).
