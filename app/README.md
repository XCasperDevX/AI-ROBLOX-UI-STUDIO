# app: AI Roblox UI Studio (Web-App, Version 0.1)

Editor im Stil von Lovable/v0 für Roblox-UIs. Die Vorschau ist kein HTML-Nachbau: sie zeichnet das Roblox UI Document mit dem Renderer aus `renderer/`, der gegen Roblox Studio vermessen ist.

```bash
cd app
npm install
npm run dev            # http://127.0.0.1:5173
# weitere Ordner beobachten (z. B. alle Repo-Klone eines Arbeitsordners), mit ";" getrennt:
RUI_WATCH="C:/pfad/zum/arbeitsordner" npm run dev
```

Für den Export braucht der Dev-Server Python mit `requirements.txt` (`PYTHON=...` wählt den Interpreter).

## Aufbau

| Bereich | Inhalt |
|---|---|
| links | Chat mit Prompt-Feld (KI-Anbindung folgt) und Aktivitätsliste: jede geänderte Dokumentdatei erscheint hier |
| Mitte | Live-Vorschau; Geräte Desktop 1920×1080, Tablet 1024×768, Phone 844×390, Touch 736×414 (die E2E-Szenarien); Theme aus `themes.available`; **Spielansicht** (58 px Topbar, ScreenInsets) und **CoreGui-Zonen** (Menü, Chat, Touch-Steuerung); Hover und Press wie in Roblox; Hinweise des Renderers unten |
| rechts | Instance-Baum (Klick wählt aus und hebt in der Vorschau hervor, Klick in der Vorschau wählt im Baum) und Properties: berechnete Position/Grösse plus die im Dokument gesetzten Werte |
| Export | React Luau (`export/react-luau`, als ZIP) und Instances (Luau-Script mit `e2e/studio/importer.luau` und eingebettetem Dokument, in Studio einmal ausführen) |

## Live-Neuladen

`server/ruiPlugin.ts` (Vite-Plugin) sucht in `schema/examples`, `documents/` und den `RUI_WATCH`-Ordnern nach Dokumenten (`.json` mit `"target": "roblox"` und `schemaVersion`; `node_modules`, `out`, `fixtures`, `snapshots` usw. werden übersprungen) und beobachtet sie mit `fs.watch`. Jede Änderung geht als HMR-Ereignis `rui:docs` an den Browser:

- das geöffnete Dokument wird neu geladen, die Vorschau blinkt grün;
- eine halb geschriebene Datei (ungültiges JSON) lässt die letzte gute Fassung stehen und zeigt einen Hinweis.

### Welche KI arbeitet woran (Heartbeat)

Dateiänderungen allein sagen nicht, welches Dokument „das echte“ ist (Pipelines speichern viele Zwischendateien). Darum meldet jede KI per Heartbeat, woran sie arbeitet: `node tools/rui-live.mjs --thread "<Name>" --doc <dokument> --focus <element-id> --note "<Text>"` schreibt `<repo>/.rui-live/<thread>.json` (Regel in `CLAUDE.md`). Die App zeigt oben „KI arbeitet: <Thread> · <Dokument>“, markiert das Dokument in der Auswahl mit „● LIVE“, schreibt die Notiz in den Chat und springt mit **Live folgen** zum Dokument und markiert das Element. Ohne Heartbeat seit 2 Minuten (oder nach `--done`) steht dort „Keine KI arbeitet gerade“. Endpunkt: `/api/live`.

Änderungen an `renderer/renderer.js` oder der Kalibrierung laden die Seite neu.

Endpunkte des Dev-Servers: `/api/docs`, `/api/doc?id=`, `/api/export/react-luau?id=`, `/api/export/instances?id=` (nur bekannte Dokumente), `/rui/renderer.js`, `/rui/render-cal.js`, `/rui/font-metrics.js`.

## Noch nicht drin

KI-Generierung aus dem Prompt, Bearbeiten von Properties, Assets (Bilder bleiben leer wie in Studio ohne Upload), ParticleEmitter2D und ViewportFrame in der Vorschau, Studio-Plugin.
