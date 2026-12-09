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
