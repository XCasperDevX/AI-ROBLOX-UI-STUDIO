# SwissUI-Studio

KI-gestützte Webplattform, die aus Prompts professionelle, native Roblox-UIs erzeugt, sie im Browser live zeigt, visuell bearbeiten lässt und als native Instances oder React Luau exportiert.

Die Plattform konvertiert keine Webseiten nach Roblox. Sie arbeitet von Anfang an mit der Roblox UI Engine: native Klassen und Properties, StyleSheets, Design-Tokens, Themes, StyleQuery und Layouts nach Roblox-Regeln.

## Architektur

```
Prompt (Text, Bilder, Referenzen)
        │
AI Design Intelligence ── Roblox API Registry (API Dump, Properties, Enums, Feature-Status)
        │
Roblox UI Document (JSON, Single Source of Truth)
        │
  ┌─────┼──────────────┬──────────────────┐
Web-Renderer     React-Luau-Export    Studio-Plugin
(Live-Preview)                         (native Instances)
        │
Native Verification Engine (Geometrie-Diff, Pixel-Diff, Interaktionstests)
```

Das **Roblox UI Document** ist ein eigenes Format dieses Projekts, kein offizielles Roblox-Dateiformat. Alle Exporte werden deterministisch daraus erzeugt.

## Aufbau des Repositorys

| Ordner | Inhalt | Stand |
|---|---|---|
| `schema/` | JSON-Schema des UI Documents (v2), Validator `validate.py`, Beispiele | aktiv |
| `schema/v1/` | Schema v1 mit Beispiel, nur als Archiv | eingefroren |
| `api-registry/` | UI-Registry aus dem Roblox API Dump, kuratierter Feature-Status, Build- und Sync-Skript | aktiv |
| `renderer/` | Browser-Renderer für die Live-Preview (mehrere ScreenGuis über `screens[]`) | aktiv |
| `app/` | Web-App mit Live-Vorschau, Instance-Baum, Properties, Export und Live-Heartbeat | Version 0.1 |
| `tools/` | `rui-live.mjs`: Heartbeat ohne Python | |
| `e2e/` | Vergleich Browser gegen Roblox Studio, Schrift-Kalibrierung | teilweise |
| `ref2ui/` | Reference-to-UI: baut eine Roblox-UI aus einem Bild nach (CLI und MCP-Tool) | Prototyp |
| `refs/` | Referenz-Bibliothek roblox-ai: Stil-Vorbilder für die KI (`rui_refs`) und Prüfbilder für den ref2ui-Benchmark; Bilder nur lokal (`refs/README.md`) | neu |
| `docs/e2e-reports/` | Berichte der bisherigen E2E-Läufe | |
| `studio-plugin/` | Roblox-Studio-Plugin: Dokumente importieren, Live-Sync, KI folgen, Änderungen zurück ins Dokument | Version 0.1 |
| `export/react-luau/` | Deterministischer React-Luau-Export (jsdotlua/react 17), Snapshot, Studio-Ladeskripte | aktiv |
| `ai/` | Schnittstelle für jede KI: MCP-Server, Befehlszeile, fester Ablauf (`GUIDE.md`), Vorschaubilder | aktiv |
| `documents/` | Von KIs erzeugte UI-Dokumente | |
| `tests/` | pytest-Tests für Schema, Validator und Registry | |
| `.github/workflows/` | CI und täglicher API-Dump-Sync | |


## Mit deiner KI

Das Studio hat keine fest eingebaute KI: Claude, ChatGPT/Codex, Cursor, Copilot, Gemini und andere bauen die UIs über denselben MCP-Server (`ai/rui_mcp.py`) oder die Befehlszeile (`python ai/rui.py`). Anleitung und Server sind für die gängigen KIs im Repo schon eingetragen (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.mcp.json`, `.cursor/`, `.vscode/`, `.gemini/`, `.codex/`). Einrichtung pro KI: [`ai/README.md`](ai/README.md).

## Auf einem neuen Rechner (ein Satz an deine KI)

Gib deiner KI (Claude Code, Codex, Cursor, Copilot, Gemini …) diesen Satz:

> Klone https://github.com/roswiss/SwissUI-Studio, lies AGENTS.md und richte das Projekt nach dem Abschnitt „Auf einem neuen Rechner“ im README ein.

Was die KI dann tut (oder du selbst):

1. Voraussetzungen: Git, Python 3.11+, Node.js 20+. Optional Roblox Studio mit Studio-MCP für Vergleiche (nur in einer leeren Test-Place).
2. `start.cmd` (Windows, Doppelklick) bzw. `./start.sh` (macOS/Linux) ausführen. Beim ersten Start legt das Skript `.venv` an, installiert `requirements.txt` und die Web-App (`app/`), danach öffnet sich http://127.0.0.1:5173.
3. Prüfen: `python -m pytest` (alle grün) und `python ai/rui.py help`.
4. Die KI-Anbindung (MCP-Server `swissui-studio` und `ref2ui`) ist in `.mcp.json` und den KI-Ordnern schon eingetragen; beim ersten Start der KI zustimmen. Details pro KI: [`ai/README.md`](ai/README.md).
5. **Bilder (Icons, Rahmen, Hintergründe):** Die KI zeigt dir zuerst Vergleichsbilder (unten) und fragt dann, wie du Bilder erzeugen willst (drei Wege):
   - **Selbst mit ChatGPT** (gratis im Rahmen deines ChatGPT-Abos): du fügst die Prompts aus `assets/PROMPTS.md` in ChatGPT ein und speicherst die Bilder als `assets/raw/<id>.png`. Einrichten: `python assets/tools/generate.py --set-backend manual`.
   - **OpenAI-API** (automatisch, kostet pro Bild, eigenes API-Guthaben nötig, ChatGPT Plus zählt nicht): `python assets/tools/generate.py --set-backend openai`, dann `--set-key` und den Schlüssel selbst im Terminal einfügen. Schritt für Schritt: [`docs/openai-bilder.md`](docs/openai-bilder.md).
   - **Lokaler Bildgenerator** (gratis, aber selbst zu installieren): läuft auf deinem eigenen PC, braucht eine Grafikkarte mit genug Speicher und Einrichtungszeit. Das Projekt liefert die Anbindung, die Installation machst du selbst nach [`image-server/README.md`](image-server/README.md). Danach `python assets/tools/generate.py --set-backend local`.

So sehen die drei Bild-Wege etwa aus (Beispiele, gleiche Motive):

| Selbst mit ChatGPT | OpenAI-API | Lokaler Bildgenerator |
|---|---|---|
| ![ChatGPT](docs/images/bild-optionen/chatgpt.png) | ![OpenAI-API](docs/images/bild-optionen/openai-api.png) | ![Lokal](docs/images/bild-optionen/lokal.png) |

Weitere Klone oder Arbeitsordner beobachtet die Web-App mit `RUI_WATCH="<ordner1>;<ordner2>"` vor dem Start.

## Schnellstart

Python 3.11 oder neuer.

```bash
pip install -r requirements.txt

# Dokument prüfen (nutzt automatisch api-registry/ui-registry.json)
python3 -I schema/validate.py schema/examples/shop-ui.json

# Alle Tests
python3 -m pytest
```

Optional [Lune](https://lune-org.github.io/docs) (MPL-2.0, `rokit add lune-org/lune` oder `cargo install lune --locked`):

```bash
# Modelldatei für Roblox Studio (Insert from File) oder Rojo
python ai/rui.py export schema/examples/shop-ui.json --format rbxm     # oder rbxmx
# Luau-Tests der React-Luau-Runtime
lune run tests/luau/runtime.spec.luau
```

Die `.rbxm` enthält die ScreenGui(s) und den Ordner `<Name>_Styles` (StyleSheets mit Regeln, Tokens, Themes). Listen sind mit den Mock-Daten gefüllt. Was Lune nicht speichern kann (Übergänge von StyleRules, Enum-Bedingungen von StyleQuery, Beta-Klassen wie ParticleEmitter2D), steht als Warnung im Exportbericht. Ohne Lune werden diese Tests übersprungen; die CI (Job „Luau (Lune)“) führt sie immer aus.

### Validator-Regeln

| Regel | Prüft |
|---|---|
| V1 | IDs eindeutig |
| V2 | Klasse existiert und ist erstellbar, Property existiert, ist schreibbar, Werttyp passt |
| V3 | Enum und Enum-Wert existieren |
| V4 / V4b | Selector-Syntax, GuiStates, bekannte Klassen; jeder `@Name` hat einen StyleQuery-Knoten |
| V5 | Nicht-Release-Features sind in `features[]` deklariert |
| V6 | Verweise lösbar (Sheets, Assets, Actions, Animationen, State, Themes) |
| V7 | Keypoints 0..1 aufsteigend |
| V8 | Kein Konflikt zwischen direkt gesetzten Werten oder Tweens und StyleRules |
| V9 | Tokens in jedem Theme auflösbar, alle Themes mit gleichem Token-Satz |
| V11 | Vertrag: `fireSignal` nennt ein in `signals` deklariertes Signal, Nutzdaten passen zu den Feldern; `required` nur an externen Variablen |
| V12 | Design-Datei (`imports`) vorhanden und gültig, keine StyleSheet-id doppelt, `themes` nur an einer Stelle |
| V13 | Komponenten: bekannt, Variante bekannt, Eingaben bekannt und richtig typisiert, Pflicht-Eingaben vorhanden; Definitionen nur mit deklarierten Eingaben |
| V14 | `repeat.virtual` nur in einem ScrollingFrame (direkt oder in einem Frame darin) mit UIGridLayout oder vertikalem UIListLayout, auf einer State-Variable, nicht in einer anderen Liste |
| V16 | Effekte (`effects[]`): Ziel vorhanden und nicht in einer Liste, `press` nur auf Knöpfen, `slideIn` mit fester Position; `countUp` nur auf Zahl-Variablen des States, nicht zusammen mit `map` |
| V17 | Gamepad: `gamepad.start` vorhanden, auswählbar, nicht in einer Liste; `$keyHint` nur auf Text, Bild oder Visible mit gültigem `Enum.KeyCode` |
| W1–W13 | Warnungen: Regel ohne Treffer, StyleQuery-Kopplung, Textkontrast (WCAG), UIScale-Ursprung, Sperrzonen, Overlay-Reihenfolge, SortOrder Name bei wiederholten oder gleichnamigen Geschwistern, StyleSheet nicht verlinkt (W8), gleiche LayoutOrder (W9), deckendes Geschwister mit gleichem ZIndex ohne Layout (W10), Signale ohne `signals`-Deklaration (W11), fester Wert statt vorhandenem Token (W12), Instanz-Budget über 1500 pro UI oder 25 pro Listeneintrag (W13; `validate` und der Exportbericht nennen die Zahlen unter `instances`) |

Wichtigste Designregel: Ein direkt gesetzter Property-Wert gewinnt in Roblox immer gegen StyleRules, Tweens setzen ebenfalls direkt. Themebare und responsive Werte gehören deshalb in Regeln, Animationen laufen über `UIScale` oder `CanvasGroup`.

## Juice: Effekte, Töne, Haptik, Zähler (Ausbaustufe 11)

Gutes Spielgefühl ohne handgeschriebene Animationen:

```json
"effects": [
  { "effect": "press", "target": "buy-btn" },
  { "effect": "pop", "target": "shop-container", "trigger": "mount" },
  { "effect": "shine", "target": "buy-btn" },
  { "effect": "shake", "target": "coin-balance", "trigger": "manual", "id": "coins-shake" }
]
```

- Effekte: `press` (Knopf gibt beim Drücken nach), `pop` (aus kleiner Grösse federnd), `pulse`, `shake`, `slideIn`, `fadeIn`, `shine` (Glanzstreifen). Sie werden beim Prüfen, in der Vorschau und beim Export zu gewöhnlichen `animations` (mit UIScale bzw. Glanz-Frame als Hilfsknoten); Exporter und Renderer brauchen nichts Neues. `reducedMotion` gilt wie bei Animationen.
- Zahlen zählen hoch: `"Text": { "$state": "coins", "format": "{value} Coins", "countUp": 0.6 }`. Ganze Zahlen bleiben ganz, bei reduzierter Bewegung sofort.
- Actions `playSound` (`sound` = Asset der Art `sound` oder Name aus dem Ton-Satz, `volume`) und `haptic` (`strength` light/medium/heavy, `duration`; Gamepad-Vibration, wo unterstützt).
- Ton-Satz in der Design-Datei: `"sounds": { "click": "rbxassetid://…", "purchase": "rbxassetid://…" }`. Knopf-Komponenten bekommen den Klick-Ton automatisch, `playSound` mit `"sound": "purchase"` wird zum Asset `sound-purchase`.
- W23: eine Action-Kette wartet länger als 400 ms auf eine Animation, bevor die nächste Action läuft (Eingabe wirkt träge).
- Runtime 1.2.0 (seit 1.3.0 auch Eingabegerät): `playSound`, `haptic`, `countUp`, `useCountUp`.

## Gamepad, Fernseher und Barrierefreiheit (Ausbaustufe 12)

- W24 Knopf mit dem Steuerkreuz nicht erreichbar (Näherung der Roblox-Auswahl, feste `NextSelection*` gehen vor), W25 Touch-Ziel unter 44 px auf `phone`, W26 Text unter 24 px auf dem Fernseher, W27 Text oder Knopf im Fernseher-Rand (5 %).
- `"gamepad": { "start": "buy-btn" }`: der Navigator wählt das Element beim Öffnen aus und stellt beim Schliessen die vorige Auswahl wieder her.
- Tasten-Hinweise: `{ "$keyHint": { "gamepad": "ButtonA", "keyboard": "Return" } }` auf `Image`, `Text` oder `Visible`, folgt dem zuletzt benutzten Gerät (Runtime 1.3.0: `inputKind`, `useInputKind`, `keyHint`).
- Vorschau: Gerät `tv` (Gamepad), `--pseudo` (Texte 40 % länger), `--text-scale 1.3`, `--vision deuteranopia`. Abgeschnittene Texte stehen im Log.
- Prüfliste und Details: [`docs/barrierefreiheit.md`](docs/barrierefreiheit.md).

## Reference-to-UI (`ref2ui/`)

Baut eine Game-UI aus einem Screenshot als UI Document (Schema v2) nach und misst die Treue per Pixel-Diff.
Der Ablauf ist fest im Code, damit jede Claude-Instanz dasselbe Ergebnis liefert (siehe `CLAUDE.md` und
`.claude/skills/image-to-roblox-ui/`):

normalisieren → Vision-Szene (gecacht pro Bild-Hash) → Messung → Komponenten-Bibliothek → Render-Diff-Schleife
→ gebackene Glows → Bild-Slots → Score + Heatmap → Prüfliste → Qualitäts-Gate.

```
pip install numpy opencv-python pillow
python -m ref2ui run bild.png --out ref2ui-out/bild      # Exit 0 = Gate bestanden
python -m ref2ui prompt bild.png                         # Vision-Prompts ohne API ausgeben
```

Als MCP-Tool `image_to_roblox_ui` ist es in `.mcp.json` eingetragen. Gate: UI-Treue ≥ 0,90 und Geometrie-Median ≤ 2 px.
Bildbereiche fremder Screenshots werden nie übernommen, sondern als markierte Slots mit eigenen Ersatzbildern ausgegeben.
Benötigt Node mit Playwright und Chrome für den Browser-Renderer.

## API Registry

`api-registry/ui-registry.json` enthält alle UI-relevanten Klassen, Properties und Enums der aktuellen Roblox-Version. Quelle ist der Full API Dump aus [MaximumADHD/Roblox-Client-Tracker](https://github.com/MaximumADHD/Roblox-Client-Tracker).

Der Dump kennt keinen Release- oder Beta-Status. Diesen pflegt `api-registry/feature-status.json` von Hand, mit Quelle und Vertrauensstufe. Beta- und Early-Access-Features (z. B. ParticleEmitter2D, AnimationPlayer) gelten nie automatisch als produktionsreif und müssen im Dokument unter `features[]` stehen.

```bash
# Prüfen, ob es eine neue Roblox-Version gibt, und Registry neu bauen
python3 -I api-registry/sync.py [--force] [--summary sync.md]
```

Der Workflow **API-Dump-Sync** macht das täglich automatisch. Bei einer neuen Version öffnet er einen Pull Request mit den Unterschieden (neue oder entfernte Klassen, Properties, Enum-Werte) und dem Testergebnis. Vor dem Merge prüfen, ob neue Features in `feature-status.json` eingetragen werden müssen.

Damit der Workflow Pull Requests öffnen darf, muss unter *Settings → Actions → General → Workflow permissions* die Option „Allow GitHub Actions to create and approve pull requests" aktiv sein. Pull Requests, die mit dem `GITHUB_TOKEN` erstellt werden, starten die CI nicht von selbst; die Tests laufen deshalb schon im Sync-Workflow.

## Performance (Ausbaustufe 6)

- Jeder Listeneintrag (`repeat`) wird im React-Export eine eigene Komponente mit `React.memo`. Sie bekommt nur die Werte, die sie liest; ändert sich etwas anderes (z. B. `coins`), rendert React keinen Eintrag neu. Mit `--debug-ids` zählt `Runtime.renders` die Neuberechnungen.
- `"repeat": { ..., "virtual": true, "overscan": 2 }` baut nur die sichtbaren Einträge plus Rand. Zellgrösse, Spalten und Abstände misst die Runtime am echten Layout (inkl. StyleRules), die Scrollfläche wird berechnet. Der Validator zählt virtuelle Listen mit höchstens 30 Einträgen (W13). Die Browser-Vorschau zeigt weiterhin alle Einträge.
- Messlauf in Studio: `e2e/studio/perf-react.luau` misst Aufbauzeit, Zeit pro Änderung, Instanzzahl und Neuberechnungen, auch mit 1000 Einträgen und beim Scrollen. Ergebnis als `e2e/fixtures/perf/<Modul>.json` speichern, der Exportbericht zeigt es unter `performance`.
- Verzögertes Einhängen (erst beim ersten Öffnen aufbauen) kommt mit dem Navigator aus Stufe 10.

## Export als reines Luau (Ausbaustufe 7)

`python ai/rui.py export <dok> --format luau` erzeugt einen ModuleScript-Baum ohne Pakete: kein React, kein Wally. Die Schnittstelle ist dieselbe wie beim React-Export (`mount`, `update`, `patch`, `setTheme`, `unmount`, `preload`), ebenso `Contract.luau`, `Styles.luau`, `Assets.luau` und `Mock.luau`. Ein Spiel kann das Ziel wechseln, ohne seine Anbindung zu ändern.

- `App.luau` beschreibt den Baum als Daten; `Mount.luau` baut ihn mit `Instance.new`. Jeder gebundene Wert kennt die Variablen, von denen er abhängt: Bei `patch` werden nur diese Properties neu gesetzt. Listen werden per `key` abgeglichen (Instanzen bleiben, `LayoutOrder` folgt der Datenfolge).
- Komponenten der Design-Datei werden eingesetzt, ihre StyleSheets landen in `Styles.luau`; ein `_Design`-Modul ist nicht nötig. Virtuelle Listen gibt es nur im React-Export (der Luau-Export baut alle Einträge und warnt).
- Verhaltenstest ohne Studio: `lune run tests/luau/luau_export.spec.luau <export-ordner>` (Shop: Aufbau, patch, Listen-Abgleich, Klicks, Signal, unmount). In Studio gelten dieselben Skripte wie für den React-Weg (`e2e/studio/behavior-react.luau`, `perf-react.luau`, `measure-doc.luau`).
- Modelldatei für UIs ohne Verhalten: `--format rbxmx` (siehe oben, braucht Lune).

## Bildschirm-Fluss, Navigator und Toasts (Ausbaustufe 10)

Eine Fluss-Datei pro Spiel (`ui.flow.json`, in `rui.project.json` unter `flow`, Schema `schema/rui.flow.schema.json`) nennt jede UI mit ihrer Art und die Übergänge:

```json
{
  "uis": {
    "HUD": { "document": "ui/hud.json", "kind": "hud" },
    "ShopUI": { "document": "ui/shop.json", "kind": "page" },
    "ConfirmDialog": { "document": "ui/confirm.json", "kind": "modal" }
  },
  "transitions": [
    { "from": "HUD", "signal": "OpenShop", "open": "ShopUI" },
    { "from": "ShopUI", "signal": "PurchaseRequested", "open": "ConfirmDialog" },
    { "from": "ConfirmDialog", "signal": "Cancel", "close": true }
  ],
  "toasts": { "max": 3, "duration": 3 }
}
```

- `python ai/rui.py flow check <projekt>`: V15 (Dokument fehlt, Name passt nicht, unbekannte UI oder unbekanntes Signal), W22 (UI von nirgends erreichbar).
- `python ai/rui.py flow export <projekt>` (und jeder `export --into`) schreibt `<exportDir>/_Navigator`: `Navigator.start(player.PlayerGui, { ShopUI = { coins = 10 } })`, dann `open`, `close`, `back`, `replace`, `toast(text, "success")`. UIs werden erst beim ersten Öffnen eingehängt. `DisplayOrder` vergibt der Navigator je Art; unter einem Modal sperrt eine unsichtbare Fläche die Klicks. Zurück (Gamepad B, Escape, Backspace) schliesst die oberste UI und ist nur gebunden, solange etwas offen ist. Toasts: Warteschlange, höchstens `max` sichtbar, Arten info/success/error.
- Web-App: Knopf „Fluss“ zeigt die Karte (UIs als Knoten, Signale als Pfeile) und lässt den Weg durchklicken; die Vorschau zeigt jeweils die oberste UI.
- Tests ohne Studio: `lune run tests/luau/navigator.spec.luau` (HUD → Shop → Dialog → zurück, Sperre, fünf Toasts).
- `rui.project.json` kann mit `"format": "luau"` das Exportziel für `--into` und `watch` festlegen.

## Status

Stand Dezember 2026, Roblox 0.749.0.7491426. Schema v2 ist in Studio gegen die native Darstellung getestet (StyleQuery, GuiState, Theme-Wechsel). Der React-Luau-Export nutzt jsdotlua/react 17.

## Lizenz

SwissUI-Studio ist Open Source und gratis, unter der [MIT-Lizenz](LICENSE). Du darfst es nutzen, ändern, weitergeben und in eigene Projekte einbauen, auch kommerziell, solange der Lizenzhinweis mitkommt. UIs und Exporte, die du damit erzeugst, gehören dir.

Fremde Teile (Wissensdateien, Icon-Sets, Referenz-Bibliotheken) haben eigene Lizenzen. Sie stehen in [`CREDITS.md`](CREDITS.md), die Lizenztexte unter `third_party/`. Wer SwissUI-Studio weitergibt, gibt diese Hinweise mit.

## Vorschau-Matrix und visueller Diff

- `python ai/rui.py matrix <dok>`: Geräte × Themes × Sprachen (`normal`, `pseudo` = +40 % Text mit Akzenten) × Datenlagen (`leer`, `normal`, `extrem`) auf einer Seite (`out/matrix/<name>/matrix.png`). Eigene Datenlagen pro Variable unter `scenarios`, sonst erzeugt das Tool sie.
- `python ai/rui.py diff <alt> [<neu>]`: alt | neu | markierte Unterschiede pro Gerät und Theme, dazu die Liste geänderter Knoten, Properties, Tokens und Regeln. Ohne `<neu>` gegen den letzten Git-Stand.
- CI (Job „Vorschau-Diff“): Ändert ein PR den Renderer, werden alle Beispiele mit altem und neuem Renderer im selben Browser gerendert. Weicht ein Bild ab, schlägt der Job fehl, ausser der PR trägt das Label `visuelle-aenderung`. Für geänderte Dokumente hängt er Diff-Seiten als Artefakt `vorschau-diff` an.
- Runtime als Wally-Paket: siehe `export/react-luau/runtime/README.md`.

## Bilder: erzeugen, hochladen, Moderation

- `python ai/rui.py assets status <dok> --into <projekt>`: welche Bilder fehlen, welche hochgeladen sind, Moderationsstand.
- `python ai/rui.py assets generate <dok>`: ohne `--yes` nur Plan mit Kostenschätzung; mit `--yes` erzeugt das eingestellte Backend (`assets/tools/generate.py --set-backend`) die Bilder. Stil kommt aus `meta.imageStyle`. Danach: transparente Ränder beschneiden, max. 1024 px, Vorschlag für `SliceCenter`.
- `python ai/rui.py assets upload <dok> --into <projekt>`: lädt über die Open Cloud Assets API hoch (Open-Cloud-Schlüssel `ROBLOX_API_KEY` mit asset:read/asset:write und `ROBLOX_CREATOR_USER_ID` oder `ROBLOX_CREATOR_GROUP_ID` in `.env.local`, die Person trägt sie selbst ein). Jede Datei nur einmal (sha256), die IDs stehen in `rui.assets.lock.json` im Projekt, das Dokument bleibt unverändert.
- `python ai/rui.py assets moderation --into <projekt>`: Moderationsstand nachfragen. Abgelehnte oder noch nicht freigegebene Bilder ergeben beim Export die Warnung W21.
- Beim Export ohne URI: im Spiel leer, in Studio ein Platzhalterbild. `Ui.preload()` lädt alle Bilder vorab.

## Design-Datei eines Spiels (gemeinsame Tokens und Themes)

Farben, Schriften, Abstände und Themes eines Spiels stehen in einer Datei `design/<spiel>.design.json` (Schema `schema/rui.design.schema.json`, im Spielprojekt unter `design` in `rui.project.json` eingetragen). Ein UI-Dokument bindet sie mit `"imports": ["../design/<spiel>.design.json"]` ein; deren StyleSheets und `themes` sind dann wie eigene nutzbar. Dokumente ohne `imports` funktionieren unverändert.

- `python ai/rui.py design extract <dok> --into <projekt>` (oder `--design <pfad>`): zieht Token-, Theme- und Library-StyleSheets, `themes` und `meta.imageStyle` in die Design-Datei und ersetzt sie im Dokument durch `imports`. Gibt es die Datei schon, wird sie ergänzt; widersprüchliche Werte werden gemeldet, nicht überschrieben.
- `python ai/rui.py design show <dok|design>`: welche Tokens und Themes es gibt.
- Export: daneben entsteht das Modul `_Design`, das die gemeinsamen StyleSheets genau einmal baut. `Design.setTheme(id)` (oder `handle.setTheme` jeder UI) schaltet alle eingehängten UIs um.
- W12 schlägt ein Token vor, wenn ein fester Wert (Farbe, Schrift, UDim) genau einem Token entspricht.
- **Komponenten** (`components` in der Design-Datei): typisierte Eingaben, Varianten (Tags), ein Teilbaum. Ein Knoten benutzt sie mit `"component": {"name", "variant", "props"}`. Vorschau und Validator setzen sie ein (Fehler V13), der React-Export erzeugt je Komponente ein Modul in `_Design` (`Design.Components.<Name>`), die UIs rufen es auf.
- `python ai/rui.py design gallery <design|dok>`: jede Komponente in jeder Variante und jedem Theme als Bild (`out/gallery/<name>/galerie.png`).

## Regel-Prüfungen P1–P7 (Zufallskäufe, Dark Patterns, Region)

`python ai/rui.py validate <dok> --policy [--into <projekt>]` (MCP: `rui_validate` mit `policy: true`) prüft zusätzlich bekannte Muster gegen Roblox-Regeln und gegen unfaire Gestaltung. Elemente bekommen dafür eine Rolle (`role`): `purchase`, `randomPurchase`, `odds`, `close`, `timer`, `externalLink`, `tradeConfirm`, `privateInput`.

| Regel | Prüft |
|---|---|
| P1 | Zufallskauf: Chancen-Anzeige (`role: odds`, Prozent oder Knopf „Info“/„Details“) und Ausblenden über eine externe Variable mit `policy: ArePaidRandomItemsRestricted` |
| P2 | Kauf-Element zeigt Preis und erkennbare Währung (Symbol oder Kennung) |
| P3 | Schliessen-Knopf auf jedem Touch-Testbildschirm mindestens 44 px und bedienbar |
| P4 | Countdown (`role: timer`) an eine externe Variable gebunden |
| P5 | Web-Adressen und Hinweise auf andere Plattformen, `role: externalLink` |
| P6 | Handel: beide Seiten als Liste, Bestätigung an einen Spiel-Zustand gebunden, Variable mit `policy: IsPaidItemTradingAllowed` |
| P7 | TextBox: Inhalt serverseitig filtern (steht im Vertrag unter `filterText`), ausser `role: privateInput` |

Jeder Fund nennt Regel, Element und Vorschlag. Eine Regel lässt sich pro Spielprojekt mit Begründung abschalten (`rui.project.json` → `policy.disable`); der Bericht zeigt die Abschaltung und wie viele Funde sie verdeckt. Jede Regel nennt Quelle und Datum des letzten Abgleichs (`POLICY_RULES` in `schema/validate.py`). Das sind Hinweise, keine Rechtsprüfung.

## Stilrichtungen, Genre-Vorlagen und Vergleichssatz (Ausbaustufe 13)

- 7 Stilrichtungen als Design-Dateien in `ai/styles/` (cartoon-simulator, anime-rpg, scifi-clean, horror, fantasy-medieval, minimal-competitive, comic-action). Alle haben dieselben Token-Namen und dieselbe Klassen-Bibliothek (`.Panel`, `.Card`, `.ButtonPrimary`, `.Title`, `.Number`, `.SafeArea` …), darum passt jede Vorlage zu jedem Stil. Vorschau je Stil: `docs/images/styles/<stil>.png`.
- 4 Genre-Vorlagen in `ai/templates/` (shop, hud, daily-reward, settings) mit Kurzbrief, Signalen, Gamepad-Start, Effekten und Touch-/Gamepad-Regeln; alle ohne Fehler und Warnungen.
- Anlegen: `python ai/rui.py new Shop --template shop --style horror` (MCP `rui_new` mit `style`), Liste: `python ai/rui.py styles`.
- Erzeugt werden beide Ordner aus `tools/build_styles.py` und `tools/build_templates.py` (nicht von Hand ändern; CI prüft mit `--check`, Vorschaubilder mit `build_styles.py --previews`).
- Vergleichssatz: 20 feste Aufgaben in `ai/benchmark/tasks.json` (`python ai/rui.py benchmark tasks`). Eine KI löst sie in einen Ordner (`<id>.json`), `python ai/rui.py benchmark score <ordner> [--compare <anderer>]` misst Gültigkeit, Warnungen, Brief, Signale und Selbstkritik und schreibt `report.md`; Noten der Person aus `scores.json` (1–5) kommen dazu.

## Selbstkritik und Kurzbrief

- `python ai/rui.py critique <dok>` (MCP `rui_critique`) rechnet nach, was sich berechnen lässt: verschiedene Schriftgrössen (mehr als 4) und Farben (mehr als 8), Werte ausserhalb des 4-px-Rasters, Geschwister-Kanten, die um 1 bis 3 px versetzt sind, Dichte pro Gerät und Grösse der wichtigsten Aktion im Verhältnis zu den anderen Knöpfen. Dazu kommt eine feste Prüfliste für das, was nur am Bild zu beurteilen ist.
- `brief` im Dokument (Zweck, wichtigste Aktion, eingehende Daten, Signale, Geräte) entsteht vor dem Layout. Der Validator prüft, dass die Aktion existiert und Eingaben und Signale im Vertrag stehen.
