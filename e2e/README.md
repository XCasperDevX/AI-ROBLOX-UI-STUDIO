# E2E: Browser-Renderer gegen Roblox Studio

Vergleicht die Browser-Preview (`renderer/`) mit der nativen Darstellung in Roblox Studio. Studio-Messungen laufen nur in einer leeren Testplace, nie in einem produktiven Spiel.

| Datei | Zweck |
|---|---|
| `scenarios.js` | Szenarien: 1920×1080, 1280×720, 1024×768, 844×390, Touch (736×414), helles Theme, Kaufen gedrückt |
| `prepare.js` | Erzeugt `renderer/doc.js` und `renderer/font-metrics.js` (nicht eingecheckt) |
| `shoot-web.js` | Rendert ein Dokument headless, PNG + Layout-JSON nach `out/web/` |
| `compare.js` | Geometrie (±0,5 px), Farben, TextBounds (±1 px) gegen `fixtures/studio-react-pr3/`; mit Studio-Screenshots (`<szenario>.jpg`) zusätzlich Pixel-Diff mit Textmaske. Ausgabe `out/diff/` |
| `compare-coregui.js` | Play-Vorschau mit ScreenInsets und CoreGui-Sperrzonen gegen Studio-Play-Messung (`fixtures/studio-coregui/`) |
| `inkcheck.py` | Strichstärke und Glyphhöhe pro Textfeld (Pillow) |
| `studio/importer.luau` | Dokument → native Instances (StyleSheet, StyleRule, StyleDerive, StyleLink, StyleQuery, Tokens als Attribute) |
| `studio/measure-run.luau` | Misst alle Szenarien im Edit-Modus im Format von `measure.txt` |
| `studio/behavior-react.luau` | Verhaltenstest des React-Exports (#9 Schritt 7): mount mit Mock-Daten, `patch` ändert die Anzeige, umsortierte Liste folgt der Datenfolge, Zähler für `on<Signal>` |
| `studio/measure-coregui.luau` | Misst im Play-Modus GetGuiInset, ScreenInsets, Topbar, Chatfenster, Touch-Steuerung und das UI |
| `calibration/font-metrics.json` | In Studio gemessene Schriftmetriken (Montserrat ExtraBold, GothamSSm Medium) |
| `calibration/measure-fonts.luau` | Messskript dazu; neue Fonts brauchen einen Lauf |
| `calibration/render-cal.js` | Darstellungs-Kalibrierung je Font (Glyphgrösse, Gewicht, Grundlinie) |
| `fixtures/studio-react-pr3/` | Studio-Messung des React-Luau-Exports von `schema/examples/shop-ui.json` (Schema v2.0.2 mit `screens[]`), nur Geometrie/Farben/Text |
| `fixtures/studio-v2b/` | Ältere Referenz mit Screenshots (Dokument mit `root`, Stand v2.1 vor dem Scrim) |
| `fixtures/studio-coregui/` | CoreGui-Zonen im Play-Modus |

Berichte liegen in `docs/e2e-reports/`.

## Ausführen
```
cd e2e
npm i
CHROME_PATH="C:/Program Files/Google/Chrome/Application/chrome.exe" npm test
```
Szenario-Sets (`scenarios.js`): Standard ist `shop`; `RUI_SET=inventory` nimmt `schema/examples/inventory-ui.json`, die Fixtures `fixtures/studio-inventory` und schreibt nach `out/web-inventory` / `out/diff-inventory`.

Ohne `CHROME_PATH` nutzt playwright-core ein von Playwright installiertes Chromium. Einzeln: `node shoot-web.js <dokument> <ausgabe>`, `node compare.js <web> <studio-fixtures> <diff>`, `node compare-coregui.js <dokument> <studio-fixtures> <ausgabe>`.

## Studio-Seite
1. Leere Place öffnen. `studio/importer.luau` als ModuleScript `ServerStorage.RUI.Importer`.
2. `Importer.import(HttpService:JSONDecode(json), StarterGui, ReplicatedStorage)`.
3. Device Simulator: Custom Devices `RUI_<w>x<h>` (Form Desktop); für Touch ein eingebautes Phone (z. B. „iPhone 6 Plus“), das setzt `PreferredInput = Touch`.
4. `studio/measure-run.luau` (Shop) bzw. `studio/measure-doc.luau` (beliebiges Dokument, GUI-Name und Szenarien oben im Script) ausführen und als `fixtures/<lauf>/measure.txt` speichern, pro Szenario einen Screenshot `<szenario>.jpg` in Viewport-Grösse.
5. Für CoreGui: Gerät wählen, Play starten, `studio/measure-coregui.luau` im Client ausführen.

## Sichtbarkeit und React-Weg (Issue #9)
- Jede Messung hat eine 13. Spalte `top`: die `rui_id` des obersten Objekts am Mittelpunkt des Elements. Studio fragt `GetGuiObjectsAtPosition` (StarterGui bzw. PlayerGui), der Browser `elementsFromPoint`. `compare.js` meldet Unterschiede als `oben`; so fällt ein Fehler wie #7 (Backdrop über dem Inhalt) auf. Ältere Fixtures ohne Spalte werden ohne diese Prüfung verglichen.
- React-Weg messen: `python ai/rui.py export <dok> --debug-ids` (setzt `rui_id`), Modul nach Studio, `mount(StarterGui, Mock)`, dann `studio/measure-doc.luau` mit dem GUI-Namen. Fixtures heissen `studio-react-<beispiel>` neben `studio-react-pr3`.
- Noch in Studio zu prüfen: dass `GetGuiObjectsAtPosition` im Edit-Modus auf StarterGui antwortet und das oberste Objekt zuerst liefert.

## Wichtige Erkenntnisse
- Explizit gesetzte Instance-Properties schlagen StyleRules immer: responsive Werte nur in Regeln.
- Unaufgelöste `@Query`-Selektoren scheitern in Studio still (kein SelectorError).
- StyleQuery misst die AbsoluteSize des Parents; unter der ScreenGui also den Bildschirm (im Spiel ohne Topbar).
- UIScale skaliert um den AnchorPoint; TextBounds werden mitskaliert und abgerundet.
- Jede ScreenGui hat standardmässig `ScreenInsets = CoreUISafeInsets`: im Spiel beginnt sie 58 px tiefer als im Edit-Modus.
- `UIGridLayout`/`UIListLayout` haben bei `Instance.new` `SortOrder = Name`. Gleich benannte Geschwister (z. B. per `repeat`) stehen dann in keiner festen Reihenfolge: im React-Export waren Pet und Sword vertauscht. Der Renderer meldet solche Gleichstände.
- `GuiService.TouchControlsEnabled = false` schaltet `TouchGui` samt Thumbstick und Sprung-Button ab (im Play-Modus geprüft); der Renderer lässt dann die Touch-Zonen weg.
- Wiederholte Knoten mit gleicher LayoutOrder sortiert Roblox nicht stabil (beobachtet: umgekehrt). Importer und Renderer setzen deshalb `LayoutOrder = Index` für repeat-Kopien; der Validator warnt (W9) bei gleichen LayoutOrders unter sortierten Layouts.
- UIGradient: Farben werden in Gamma-2-Raum interpoliert (c = √(lerp(a², b²))), Transparenz linear; Radial = Kreis mit Radius (B+H)/4 um die Mitte. UIGradient auf einem TextButton blendet auch dessen Text aus, darum Hintergrund und Beschriftung trennen.
