# React-Luau-Export

Erzeugt aus einem Roblox UI Document (Schema v2) deterministischen React-Luau-Code für [jsdotlua/react](https://github.com/jsdotlua/react-lua) 17 (Wally: `jsdotlua/react`, `jsdotlua/react-roblox`).

```bash
python3 -I export/react-luau/export_react_luau.py schema/examples/shop-ui.json --out out/
#   --packages 'LUAU-AUSDRUCK'  Ort der Pakete (Standard: ReplicatedStorage:WaitForChild("Packages"))
#   --asset-map uris.json       Asset-ID -> rbxassetid nach dem Upload
#   --debug-ids                 rui_id-Attribute für den Geometrie-Vergleich mit Studio
```

Vor dem Export läuft der Validator (Schema, V1–V10, API Registry). Fehler brechen den Export ab.

## Ausgabe

`out/<Name>/` ist ein Rojo-kompatibles ModuleScript:

| Datei | Inhalt |
|---|---|
| `init.luau` | `mount(target, props?, styleParent?)` → Handle mit `update`, `setTheme`, `unmount` |
| `App.luau` | React-Komponente: Instance Tree, lokaler und externer State, Actions, Animationen, Services |
| `Styles.luau` | StyleSheets, Tokens (Attribute), StyleRules, StyleDerive als **native Instances**; `setTheme` tauscht das aktive Theme |
| `Assets.luau` | Asset-ID → URI (leer, solange nicht hochgeladen) |
| `Mock.luau` | Beispieldaten für externe State-Variablen und Signal-Handler, nur für Preview und Tests |
| `Localization.luau` | LocalizationTable, als `RootLocalizationTable` an jeder ScreenGui |
| `Runtime.luau` | Kleine Hilfen (unverändert aus `runtime/` kopiert) |

Im Spiel (LocalScript):

```lua
local ShopUI = require(path.to.ShopUI)
local handle = ShopUI.mount(Players.LocalPlayer.PlayerGui, {
	coins = 1250,
	items = items,
	onPurchaseRequested = function(payload) Remote:FireServer(payload.itemId) end,
})
handle.update({ coins = 900, items = items, onPurchaseRequested = ... })
```

## Abbildung

| Dokument | React Luau |
|---|---|
| Knoten | `e("Klasse", { key = "Name", … }, { kinder… })`. React setzt `Name` aus dem `key`. Kinder sind eine **Liste in Dokument-Reihenfolge**, keine Tabelle mit Namen als Schlüssel: Roblox stapelt Geschwister mit gleichem ZIndex nach der Reihenfolge im Baum, und eine Luau-Tabelle hat keine feste Reihenfolge (Issue #7) |
| direkte Properties | Props, alphabetisch. Nur was im Dokument steht, nie Defaults (direkte Werte schlagen StyleRules) |
| `tags` | `[React.Tag] = "A B"` |
| `styleLink` | Kind `StyleLink` mit `StyleSheet = props.styles.sheets[id]` |
| StyleQuery-Knoten | `e("StyleQuery")` mit Callback-Ref, der `SetConditions` aufruft |
| `$state` | `useState` (lokal) oder Prop (extern, mit Default); `format` → `Runtime.format`, `map` → `if … then … else` |
| `repeat` | `Runtime.list(liste, …)` an seiner Stelle zwischen den festen Kindern (`Runtime.children(…)` hängt die Listen aneinander), Key `<Name>_<key>`, `Name` explizit, `LayoutOrder = index` falls nicht gesetzt (wirkt nur mit `SortOrder = LayoutOrder`, sonst Warnung W7) |
| `events` | `[React.Event.X]`; Action-Ketten laufen in Reihenfolge, `playAnimation` vor weiteren Actions wartet auf das Tween-Ende |
| `fireSignal` | Callback-Prop `on<Signal>(payload)` |
| `setTheme` | `props.styles.setTheme(id)` (tauscht `StyleDerive.StyleSheet`) |
| Animationen | `TweenService` auf Ref; `mount` per `useLayoutEffect`; `reducedMotion` über `GuiService.ReducedMotionEnabled` |
| `services` | `useEffect`, setzt den Wert und stellt beim Aushängen den alten wieder her |

Determinismus: Objekt-Schlüssel werden sortiert, Arrays behalten die Reihenfolge, keine Zeitstempel oder Pfade im Output. Der Kopf enthält einen sha256 des kanonischen Dokuments. `tests/test_react_luau_export.py` prüft den Snapshot in `snapshots/shop-ui/` und dass gemischte Schlüsselreihenfolge byte-gleichen Output ergibt. Die CI baut den Snapshot neu und bricht ab, wenn er nicht eingecheckt ist.

Nicht unterstützt (Export bricht mit Meldung ab): Animationsziele oder `Ref`-Werte innerhalb von `repeat`, `$state` in Animationswerten und Attributen, `setState` auf externe Variablen.

## Studio-Abgleich (nur Testplace, z. B. Place1)

```bash
# 1. React in die Testplace: 11 Skripte install-react-<n>.luau (aus npm, gepinnt in studio/react-lua.lock.json)
python3 -I export/react-luau/studio/bundle_react.py --out out/studio
# 2. Export mit Debug-IDs und Ladeskripte
python3 -I export/react-luau/export_react_luau.py schema/examples/shop-ui.json --out out/debug --debug-ids
python3 -I export/react-luau/studio/make_loader.py out/debug/ShopUI --out out/studio
```

Dann in Studio (Befehlsleiste oder MCP `execute_luau`, Edit-Modus) der Reihe nach: `install-react-1..11.luau` (einmalig), `load-ShopUI.luau`, `mount-ShopUI.luau`. Das Mount-Skript gibt SelectorErrors und Messzeilen im Format von `e2e/fixtures/<lauf>/measure.txt` zurück, zum Vergleich mit dem nativen Importer. `unmount-ShopUI.luau` räumt auf. Im Spiel React über Wally installieren, nicht über diese Skripte.

## Direkt ins Spielprojekt (Rojo)

Ein Spielprojekt wird einmal freigegeben. Danach schreibt der Export ohne Kopieren von Hand in dessen Zielordner.

```
python ai/rui.py project add C:/Pfad/MeinSpiel --export-dir src/client/UI   # legt rui.project.json an
python ai/rui.py export documents/shop.json --into C:/Pfad/MeinSpiel
python ai/rui.py watch C:/Pfad/MeinSpiel                                     # Dokumente aus rui.project.json bei jeder Aenderung
python ai/rui.py remove ShopUI --into C:/Pfad/MeinSpiel                      # erst Dateien, dann leerer Ordner
```

`rui.project.json` (Schema: `schema/rui.project.schema.json`):

| Feld | Bedeutung |
|---|---|
| `exportDir` | Zielordner relativ zum Projekt, jede UI bekommt einen Unterordner |
| `packages` | Luau-Ausdruck fuer den Ordner mit React/ReactRoblox (Standard `ReplicatedStorage.Packages`) |
| `assetMap` | JSON-Datei Asset-ID -> `rbxassetid://...` |
| `debugIds` | `rui_id`-Attribute fuer Messungen |
| `documents` | Dokumente fuer `rui watch` |

Rojo-sicher:
- Jede Datei wird atomar geschrieben (versteckte `.tmp`-Datei, dann umbenennen). Rojo synchronisiert `.tmp` nicht.
- Nur Dateien mit geaendertem Inhalt werden geschrieben. Der Dokument-Hash steht nur noch in `Manifest.luau`, deshalb aendert eine Layout-Aenderung nicht alle Dateien. Ein zweiter Export ohne Aenderung fasst keine Datei an.
- Der Ordner einer UI wird nie als Ganzes geloescht (Rojo 7.7.0 stuerzt ab, wenn ein beobachteter Ordner mit Unterordnern verschwindet). `rui remove` loescht erst die Dateien, dann den leeren Ordner.
- Ziele ausserhalb des Tool-Repos und ausserhalb freigegebener Projekte lehnt das Tool weiter ab. Die Freigaben liegen pro Benutzer ausserhalb des Repos (`%APPDATA%/swissui-studio/projects.json` bzw. `~/.config/swissui-studio/projects.json`).
- Im MCP-Tool: `rui_export` mit `into`.

## Vertrag mit dem Spiel (Contract.luau)

- `signals` im Dokument deklariert jedes Signal mit seinen Feldern. Daraus entstehen `export type <Signal>Payload` und `on<Signal>: ((payload: <Signal>Payload) -> ())?`. Ohne `signals` bleiben die Nutzdaten `{ [string]: any }` (Warnung W11).
- `required: true` an einer externen Variable: im Typ ohne `?`, und `mount`/`update` warnen einmal, wenn der Wert fehlt.
- `init.luau` exportiert `ExternalProps` (Variablen und Signale, ohne `styles`/`localization`) und `ExternalPatch` (alles optional). `mount(target, props: ExternalProps)`, `handle.update(props)` ersetzt alle Werte, `handle.patch(changes)` nur die genannten.
- `Contract.luau` enthaelt Variablen, Signale, Beta-Features und einen Hash, der sich nur aendert, wenn sich der Vertrag aendert (nicht bei Layout).
- Vor dem Schreiben vergleicht der Export den Vertrag mit dem vorhandenen im Zielordner und meldet neue, entfernte, geaenderte und vermutlich umbenannte Variablen und Signale (`contract` in der Antwort, `VERTRAG ...` auf der Befehlszeile). Mit `--fail-on-contract-change` bricht er dann ab, ohne etwas zu schreiben (fuer die CI).
- `python ai/rui.py binding <dok.json> --into <Spielprojekt>` legt einmalig `<Name>Binding.luau` an: alle Variablen und Signale als ausfuellbare Stellen. Eigene Vorlage per `bindingTemplate` in `rui.project.json` (Platzhalter `{{Module}}`, `{{RequirePath}}`, `{{Props}}`, `{{Signals}}`). Eine vorhandene Datei wird nie ueberschrieben.
