# Roblox-UIs bauen mit SwissUI-Studio – Anleitung für jede KI

Du baust **native Roblox-UIs**, keine Webseiten. Du schreibst dafür ein **Roblox UI Document**: JSON mit echten Roblox-Klassen und -Properties, StyleSheets, Tokens, State, Actions und Animationen. Daraus macht das Tool die Browser-Vorschau, native Instances für Roblox Studio und React Luau. Schreibe nie HTML, CSS oder Luau von Hand für die UI.

## Fester Ablauf (immer gleich, nicht abkürzen)

| Schritt | MCP-Tool | ohne MCP (Terminal, im Repo) |
|---|---|---|
| 1. Diese Anleitung lesen | `rui_guide` | `python ai/rui.py guide` |
| 2. Vorhandenes ansehen | `rui_documents`, `rui_read` | `python ai/rui.py docs` |
| 2b. Hat das Spiel eine Design-Datei (`design/*.design.json`, `imports` in anderen Dokumenten)? Dann zuerst lesen und **nur deren Tokens und Themes** benutzen; neues Dokument mit `"imports": [...]` anlegen. Gibt es dort `components` (Knopf, Währungsanzeige, Item-Karte …), **diese benutzen** statt den Teilbaum neu zu bauen: Knoten mit `"component": {"name": "PrimaryButton", "variant": "danger", "props": {...}}`. Neue Tokens oder eine neue Komponente nur als eigener, benannter Schritt in der Design-Datei, danach `rui_design gallery` ansehen | `rui_design` `show` | `python ai/rui.py design show <dok\|design>` |
| 2c. Hat das Spiel eine Fluss-Datei (`ui.flow.json`)? Neue UIs dort eintragen (Art `hud`, `page`, `modal`, `toast`) und Öffnen/Schliessen über Signale beschreiben (`"transitions": [{"from": "HUD", "signal": "OpenShop", "open": "ShopUI"}]`), nicht im Spielcode. Danach prüfen | `rui_flow` `check` | `python ai/rui.py flow check <Spielprojekt>` |
| 2c. Kurzbrief ins Dokument schreiben, bevor das Layout entsteht: `brief` mit `purpose`, `primaryAction` (id), `inputs` (externe Variablen), `signals`, `devices`. Der Validator prüft ihn gegen Variablen und Signale | | |
| 3. Anlegen (oder bestehendes Dokument nehmen). Gibt es keine Design-Datei, von einer **Genre-Vorlage** (`shop`, `hud`, `daily-reward`, `settings`) mit einer **Stilrichtung** starten statt von `blank`; Stile auflisten mit `rui styles` | `rui_new` (`template`, `style`) | `python ai/rui.py new <Name> --template shop --style anime-rpg` |
| 4. Live melden, damit die Person zusieht | `rui_live` (macht `rui_new/write/patch` automatisch) | `python ai/rui.py live <dok> --thread "<deine KI>: <Aufgabe>" --note "..."` |
| 5. Bauen: kleine Änderungen per id, grosse als ganzes Dokument | `rui_patch` / `rui_write` | `python ai/rui.py patch <dok> '<ops>'` oder Datei direkt bearbeiten |
| 6. Prüfen, bis **0 Fehler** | Antwort von `rui_patch/write`, sonst `rui_validate` | `python ai/rui.py validate <dok>` |
| 7. Ansehen: mindestens `desktop` und `phone`, bei Themes auch das zweite Theme | `rui_render` | `python ai/rui.py render <dok> --devices desktop,phone` (PNG unter `out/render/`) |
| 8. Selbstkritik: erst rechnen lassen, dann die Prüfliste am Bild durchgehen (jeden Punkt in einem Satz begründen), Mängel beheben, zurück zu 5. Höchstens drei Runden | `rui_critique` | `python ai/rui.py critique <dok>` |
| 8b. Vor dem Fertigmelden alle Lagen ansehen: leere und extreme Daten, Pseudo-Sprache (+40 % Text), alle Themes | `rui_matrix` | `python ai/rui.py matrix <dok>` (Seite unter `out/matrix/`) |
| 8c. Bei Änderungen an einem bestehenden Dokument: was hat sich sichtbar geändert? | `rui_diff` | `python ai/rui.py diff <dok>` (gegen den letzten Git-Stand) |
| 8d. Bilder: erzeugen (zeigt ohne `--yes` nur Plan und Kosten), zu Roblox hochladen, Moderation prüfen | `rui_assets` (`status`, `generate`, `upload`, `moderation`) | `python ai/rui.py assets status <dok> --into <projekt>`, `assets generate <dok>`, `assets upload <dok> --into <projekt>` |
| 8e. Bei Kauf, Zufallskauf, Handel, Countdown, Schliessen oder Texteingabe: `role` setzen und die Regel-Hinweise P1–P7 beheben | `rui_validate` mit `policy: true` | `python ai/rui.py validate <dok> --policy` |
| 9. Export nur, wenn die Person es will | `rui_export` | `python ai/rui.py export <dok> --format instances` |
| 9b. In Roblox Studio prüfen (wenn das Studio-Plugin verbunden ist) | `rui_studio` `status`, dann `import`, `measure` | `python ai/rui.py studio status`, `studio import <dok>`, `studio measure` |
| 10. Fertig melden | `rui_live` mit `done: true` | `python ai/rui.py live --thread "..." --done` |

- Neue Dokumente gehören nach `documents/<name>.json`. Beispiele unter `schema/examples/` nicht ändern, sondern als Vorlage nehmen.
- Unsicher, ob es eine Property oder einen Enum-Wert gibt? `rui_lookup` / `python ai/rui.py lookup UIListLayout`. Nichts erfinden.
- Die Web-App (http://127.0.0.1:5173, falls sie läuft) lädt jede Änderung sofort neu. Melde dich mit `rui_live` spätestens alle 60 s, sonst gilt deine Arbeit als beendet.
- Roblox Studio: Instances-Export nur in einer leeren Test-Place ausführen, nie in einem echten Spiel der Person, ausser sie sagt es ausdrücklich.
- Studio-Plugin (`studio-plugin/`): `rui_studio import` baut das Dokument in Studio auf, Live-Sync hält es danach bei jeder Änderung aktuell. `measure` liefert echte Studio-Werte (AbsolutePosition/Size, TextBounds) je `rui_id`. Hat die Person in Studio etwas verschoben oder umgefärbt, holt `rui_studio push` das als Patch ins Dokument. Import/Entfernen gehen nur in ungespeicherten Places oder in Places, die die Person im Plugin freigegeben hat; meldet das Plugin „nicht freigegeben“, die Person fragen, nicht umgehen.

## Wissen und Referenzen

- **Praxis-Lektionen** (Engine-Fallen, Gestaltung, HUD/Mobile, Texte, Zahlen): `ai/knowledge/roblox-ui-lektionen.md`.
  Vor grösseren UIs lesen. Die gemessenen Fallen meldet der Validator als W14 und W15.
- **Farben wählen**: eine Grundfarbe, eine Akzentfarbe nach einer Harmonie (komplementär für die Hauptaktion,
  analog für ruhige Flächen, triadisch sparsam), Rest neutral; dunkle Flächen in weichem Schwarz (#121212, #191919).
  Gestaltungs-Tipps prüft der Validator als W16 (verschachtelte Ecken), W17 (Padding), W18 (UIAspectRatioConstraint),
  W19 (Farbanzahl), W20 (reines Schwarz).
- **Icons**: zuerst die offenen Sets (Lucide, Bootstrap, Phosphor, Material Symbols, Lizenzen in `CREDITS.md`):
  `python ai/rui.py icons search <wort>`, dann `icons png <set>/<stil>/<name> --size 256 --color #RRGGBB`.
  Ein Set pro UI, nicht mischen. Nie Icons aus Flaticon/Freepik oder Community-Packs ins Repo.
- **Gamepad und Fernseher** (Ausbaustufe 12): `gamepad.start` auf die Hauptaktion setzen, Tasten-Hinweise mit
  `$keyHint`, W24 bis W27 beachten. Vor dem Fertigmelden einmal `tv` und `--pseudo` rendern, abgeschnittene Texte
  beheben. Prüfliste: `docs/barrierefreiheit.md`.
- **Spielgefühl** (Ausbaustufe 11): statt eigener Animationen `effects[]` nutzen (`press` auf Hauptknöpfen,
  `pop` beim Öffnen, `shine` auf Kaufen-Knopf, `shake` bei Fehlern), Zahlen mit `countUp`, Töne mit `playSound`
  (Ton-Satz `sounds` der Design-Datei). Animationen vor weiteren Actions kürzer als 400 ms halten (W23).
- **Effekte** (Glow, Sonnenstrahlen, Funkeln, Ring, Speedlines, Halbton, Schimmer): eigene Texturen in `assets/fx/`
  (weiss auf transparent, mit ImageColor3 einfärben). Neue zeichnet `python assets/tools/ui_fx.py`.
- **Lokale Referenz-Sammlung** der Person (`refs/sammlung/`, nur Referenz): `python ai/rui.py sammlung list
  [--kategorie effekte] [--tag sunburst]`, Testbilder mit `sammlung testbild <id>`. Nichts daraus in Dokumente,
  Assets oder Exporte übernehmen (ausser `nutzung: frei`). Anleitung: `docs/referenz-sammlung.md`.

## Aufbau des Dokuments

```text
{ "schemaVersion": 2, "target": "roblox",
  "meta": { "name", "description", "designViewport" },
  "features": [ ... Beta-Features, siehe unten ... ],
  "themes": { "default": "theme-dark", "available": ["theme-dark", "theme-light"] },
  "stylesheets": [ tokens, theme-dark, theme-light, design ],
  "state": { "variables": { ... } }, "actions": [ ... ], "animations": [ ... ],
  "assets": [ ... ], "services": { ... },
  "screens": [ ScreenGui, ... ] }        // oder "root": ein ScreenGui
```

**Knoten:** `{ "id", "className", "name", "tags": [..], "properties": {..}, "children": [..], "events": { "Activated": ["action-id"] }, "repeat": { "$state": "items", "as": "item" } }`. Lange Listen in einem ScrollingFrame: `"virtual": true` im `repeat` (baut nur Sichtbares). `id` ist eindeutig (kebab-case), `name` ist der Roblox-Name.

**Werte:** Zahlen, Strings und Booleans direkt. Alles andere mit `$type`:
`{"$type":"UDim2","value":[xScale,xOffset,yScale,yOffset]}`, `UDim [scale,offset]`, `Vector2 [x,y]`, `Color3 "#RRGGBB"`, `{"$type":"Enum","enum":"FillDirection","value":"Vertical"}`, `{"$type":"Font","family":"rbxasset://fonts/families/GothamSSm.json","weight":"Bold"}`, `{"$type":"Content","asset":"<asset-id>"}`, `{"$type":"LocalizedString","key":"shop.title","source":"Shop"}`, `ColorSequence`, `NumberSequence`, `TweenInfo`.

**StyleSheets:** `role` ist `tokens` (Grundwerte), `theme` (semantische Tokens wie `Surface`, `TextPrimary`, die auf Grundtokens zeigen), `design` (Regeln). Das Design-Sheet erbt mit `"derives": [{"stylesheet":"tokens"}, {"activeTheme": true}]`, ScreenGuis verweisen mit `"styleLink": "design"`.
Regeln: `{ "id", "selector", "properties", "rules": [verschachtelt], "priority" }`. Selektoren: `.Tag`, `Klasse`, `Klasse.Tag`, `#Name`, `A > B` (Kind), `A >> B` (Nachfahre), `:Hover`, `:Press`, `::UICorner` / `::UIPadding` / `::UIStroke` / `::UIScale` (Pseudo-Instances), `@QueryName` (StyleQuery). Ein Leerzeichen allein als Kombinator ist verboten.

**State und Aktionen:** Variablen mit `type`, `default`, `source` (`local`/`external`, externe mit `mock`). Auf Knoten `{"$state":"coins","format":"{value} Coins"}` oder mit `map`. Actions: `setState`, `toggleState`, `playAnimation`, `setTheme`, `fireSignal` (für Spiel-Code, z. B. `PurchaseRequested`).

**Vertrag mit dem Spiel:** Jedes Signal im Abschnitt `signals` deklarieren, mit den Feldern seiner Nutzdaten: `"signals": {"PurchaseRequested": {"fields": {"itemId": "string"}}}` (Typen wie bei `itemShape`). Die `payload` jeder `fireSignal`-Aktion muss genau diese Felder haben (V11). Externe Variablen, ohne die die UI keinen Sinn ergibt, bekommen `"required": true`. Fehlt `signals`, warnt der Validator (W11).

## Regeln, die der Validator erzwingt (sonst Fehler)

1. **Direkter Wert schlägt Regel.** Ein Property, das direkt auf dem Knoten steht (oder von einem Tween gesetzt wird), schaltet jede StyleRule für dieses Property ab. Themebare und responsive Werte (Farben, Schriften, Grössen, die sich je nach Gerät ändern) gehören **nur in Regeln** (V8).
2. **`$token` nur in StyleRules und Sheet-Tokens**, nie auf Knoten. **`$state` nur auf Knoten.**
3. Jedes `@Name` im Selektor braucht einen eigenen `StyleQuery`-Knoten mit diesem Namen und `conditions` (`MinSize`, `MaxSize`, `AspectRatioRange`, `PreferredInput`, ...). Eine Grössen-Query für den Bildschirm direkt unter die ScreenGui hängen, nie an ein Element, dessen Grösse andere Query-Regeln setzen.
4. Alle Themes haben denselben Token-Satz, jedes Token löst sich in jedem Theme auf (V9).
5. Klassen, Properties und Enum-Werte müssen in der Roblox API Registry existieren und schreibbar sein (V2, V3).
6. **CoreGui-Sperrzonen (V10):** Interaktive UI darf nicht unter Roblox-Topbar, Chat, Thumbstick oder Sprungknopf liegen. Interaktive ScreenGuis: `ScreenInsets = CoreUISafeInsets`. Vollflächige Abdunklung: eigene ScreenGui mit `ScreenInsets = None` und tieferem `DisplayOrder`. Vollbild-Menüs schalten auf Touch die Steuerung aus, solange sie offen sind: `"services": {"GuiService": {"TouchControlsEnabled": {"$state":"menuOpen","map":{"cases":[{"when":true,"value":false}],"default":true}}}}` und die ScreenGui mit `"Enabled": {"$state":"menuOpen"}`.
7. **Beta-Features** (z. B. `particle-emitter-2d`, `animated-images`) nur mit Eintrag in `features[]` (id aus `api-registry/feature-status.json`, mit `status`). Sie gelten nie als produktionsreif; sag das der Person.

Warnungen (W1–W10) auch beheben: Regel ohne Treffer, Textkontrast unter WCAG pro Theme, UIScale ohne AnchorPoint 0.5, `SortOrder Name` bei wiederholten Elementen (immer `LayoutOrder` nehmen), W10: ein deckender Hintergrund ohne eigenen ZIndex über Geschwistern (per Regel `ZIndex = 0` geben).

## Gutes Game-UI-Design (das prüft kein Validator, aber die Person)

- **Kein generisches KI-Design.** Frag nach oder leite aus dem Prompt ab: Genre, Stimmung, Zielgruppe. Ein Simulator-Shop sieht anders aus als ein Horror-Menü. Wähle eine eigene Farbpalette mit einer klaren Akzentfarbe, nicht immer Indigo.
- **Stil-Vorbilder:** Vor einem neuen Design 2 bis 4 passende echte Roblox-UIs ansehen (`rui_refs` `search`, dann `view`/`palette`; ohne MCP `python ai/rui.py refs search <wörter>`). Nur Referenz, nichts kopieren: Farbrollen, Dichte, Abstände und Schriftcharakter ablesen und daraus eigene Tokens und ein eigenes Layout machen. Nie Bilder, Icons, Logos, Figuren oder Texte daraus übernehmen. Fehlt die Bibliothek, die Person `python ai/rui.py refs fetch` ausführen lassen.
- **Klare Hierarchie:** ein Haupt-Call-to-Action pro Ansicht, gross und kontrastreich; Nebenaktionen zurückhaltend. Zahlen (Preise, Währung) gut lesbar und mit Icon.
- **Abstände und Radien aus Tokens** (4/8/12/16/24/32), keine Zufallswerte. Schriften aus Tokens, höchstens zwei Familien.
- **Responsiv:** Layout mit `UIListLayout`/`UIGridLayout`/`UIFlexItem`, `AutomaticSize`, `UISizeConstraint` und Scale-Werten. Touch-Ziele mindestens 44 px, auf `phone` (844×390) ist die Höhe knapp: dort per `@Touch`/`@Compact`-Regeln verdichten.
- **Zustände:** Hover und Press über `:Hover`/`:Press`-Regeln, Press-Effekt am besten über `::UIScale` (Wrapper-Frame mit AnchorPoint 0.5, nicht direkt im Layout).
- **Animationen** nur auf `UIScale.Scale`, `CanvasGroup.GroupTransparency` oder `Position`, nie auf Properties, die Regeln steuern. Immer `reducedMotion` angeben.
- **Bilder:** Ohne hochgeladene Asset-ID bleiben Bilder leer (wie in Studio). Assets im Dokument mit `source.prompt` beschreiben, damit sie später erzeugt werden können; die Vorschau zeigt dann Platzhalter.
- Texte in der Sprache der Person, lokalisierbare Texte als `LocalizedString`.

## `rui_patch`: Operationen

```json
[
  {"op": "set",    "id": "title",       "property": "Text", "value": "Inventar"},
  {"op": "set",    "id": "theme-dark",  "field": "tokens", "property": "Surface", "value": {"$token": "Slate800"}},
  {"op": "set",    "id": "rule-heading","property": "TextSize", "value": 40},
  {"op": "unset",  "id": "panel",       "property": "Size"},
  {"op": "add",    "parent": "panel",   "node": {"id": "subtitle", "className": "TextLabel", "name": "Subtitle", "properties": {"LayoutOrder": 2}}},
  {"op": "add",    "parent": "design",  "node": {"id": "rule-sub", "selector": "TextLabel.Sub", "properties": {"TextSize": 18}}},
  {"op": "remove", "id": "old-node"},
  {"op": "json",   "pointer": "/themes/default", "value": "theme-light"}
]
```

`id` findet Knoten, StyleSheets, Regeln, Assets, Actions und Animationen. Schlägt eine Operation fehl, wird nichts gespeichert.

## Was du der Person am Ende sagst

Kurz: was gebaut wurde, Pfad des Dokuments, ob es 0 Fehler hat, welche Beta-Features drin sind, und wie sie es nach Roblox bringt (`rui_export` → `instances` für Studio, `rbxm` als Modelldatei (braucht Lune), `react-luau` für Code).

## Komponenten aus der Design-Datei

- Definition (nur in der Design-Datei, unter `components`): `inputs` (typisiert: string, number, boolean, Content, Color3, event), `variants` (zusätzliche Tags am Wurzelknoten, gestylt über Regeln in einem Library-StyleSheet), `root` (Teilbaum wie im Dokument, Werte als `{"$input": "label"}`, eine number-Eingabe auch als einzelne Zahl in UDim/UDim2, z. B. `"Size": {"$type": "UDim2", "value": [{"$input": "value"}, 0, 1, 0]}`, Events als `"Activated": [{"$input": "onActivated"}]`).
- Eine Komponente darf andere Komponenten enthalten (z. B. Karte mit Balken): Knoten mit `component` in `root` (nie die Wurzel, nie im Kreis), Eingaben reicht man mit `{"$input": "barValue"}` weiter. Eine Color3-Eingabe darf als Farbe eines ColorSequence-Stützpunkts stehen.
- Verwendung im Dokument: `className` wie die Wurzel der Komponente, `name`, Position/Grösse unter `properties`, keine eigenen `children` oder `events`. Event-Eingaben bekommen eine Liste von Action-ids.
- Validator (V13): unbekannte Komponente, unbekannte Variante, unbekannte oder falsch typisierte Eingaben, fehlende Pflicht-Eingaben sind Fehler.
- Vorschau und Validator setzen die Komponente ein, der React-Export ruft sie aus `_Design` auf (eine Definition, dieselbe Instanzstruktur in jeder UI).
