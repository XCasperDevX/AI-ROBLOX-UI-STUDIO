# Studio-Plugin

Verbindet Roblox Studio mit der lokalen Web-App (`app/`, http://127.0.0.1:5173). Roblox UI Documents werden mit einem Klick zu nativen Instances, bleiben live aktuell und Änderungen aus Studio gehen als Patch zurück ins Dokument.

## Installieren

```
python studio-plugin/build.py --install
```

Baut `studio-plugin/build/AIRobloxUIStudio.rbxmx` und kopiert die Datei in den Plugins-Ordner (Windows `%LOCALAPPDATA%\Roblox\Plugins`, macOS `~/Documents/Roblox/Plugins`). Danach Studio neu starten. Ohne `--install` die Datei von Hand dorthin kopieren.

Die Web-App muss laufen (`start.cmd` bzw. `./start.sh`). Beim ersten Kontakt fragt Studio, ob das Plugin `127.0.0.1` erreichen darf: erlauben.

## Bedienung

Toolbar „SwissUI-Studio“ → **RUI** öffnet das Fenster.

| Element | Was passiert |
|---|---|
| Dokumentliste | Alle Dokumente, die die Web-App sieht. `●` = in dieser Place importiert, `✦` = eine KI arbeitet gerade daran |
| **Importieren** | Dokument → ScreenGui(s) in `StarterGui`, StyleSheets (Tokens, Regeln, Derives) in `ReplicatedStorage/<Name>_Styles`. Ein früherer Import desselben Dokuments wird ersetzt. Rückgängig mit Strg+Z |
| **Live-Sync** | Ändert sich das Dokument (KI, Web-App, Editor), baut das Plugin die UI sofort neu auf. Die Auswahl im Explorer bleibt erhalten |
| **KI folgen** | Importiert automatisch das Dokument, an dem eine KI gerade arbeitet (Live-Heartbeat), und wählt das Objekt aus, das sie bearbeitet |
| **Änderungen ins Dokument schreiben** | Vergleicht die UI mit dem Stand direkt nach dem Import und schreibt nur die Unterschiede zurück: geänderte Properties, Namen, neue und gelöschte Objekte, Tokens und StyleRule-Properties. Danach prüft der Validator, das Protokoll zeigt Fehler und Warnungen |
| **Auswahl als neues Dokument speichern** | Ausgewählte ScreenGui(s) oder GuiObjects samt verlinkter StyleSheets als neues Dokument in `documents/` |
| **Entfernen** | Löscht nur, was das Plugin angelegt hat (Attribut `rui_doc`) |

## KI steuert Studio (MCP)

Jede KI mit dem MCP-Server `swissui-studio` hat das Werkzeug `rui_studio` (ohne MCP: `python ai/rui.py studio <aktion>`):

| Aktion | Wirkung |
|---|---|
| `status` | Plugin verbunden? Welche Place, ist sie für KIs freigegeben, was ist importiert? |
| `import` + `path` | Dokument in Studio aufbauen; danach hält Live-Sync es aktuell |
| `measure` | Geometrie, Farben, TextBounds der importierten UI in Studio, je `rui_id` |
| `push` | Änderungen der Person aus Studio als Patch ins Dokument |
| `select` + `target` | Objekt im Explorer auswählen |
| `remove` | Importierte UI entfernen |

Weg: `ai/rui_core.py` legt den Befehl in `.rui-studio/commands/` ab, die Web-App gibt ihn beim nächsten Abfragen (`POST /api/studio/poll`) ans Plugin, das Ergebnis kommt über `POST /api/studio/result` zurück. `import` und `remove` gehen nur in ungespeicherten Places (PlaceId 0) oder wenn die Person im Fenster „KI darf diese Place ändern“ ankreuzt (pro Place gespeichert). So kann keine KI ungefragt ein echtes Spiel umbauen.

Das offizielle Roblox Studio MCP (Screenshots, `execute_luau`, Playtest) bleibt daneben nutzbar: `rui_studio` ist der Weg für Dokumente, das Studio MCP für alles andere.

## Grenzen

- Zurückschreiben geht nur für Dokumente in diesem Repository (`documents/`, `schema/examples/`), nicht für Ordner aus `RUI_WATCH`.
- Wiederholte Knoten (`repeat`) und verschobene Objekte werden nicht zurückgeschrieben; das Protokoll sagt es. Solche Änderungen in der Vorlage im Dokument machen.
- Eine geänderte Property ersetzt eine Bindung (`$token`, `$state`) durch den festen Wert; das Protokoll meldet es. Direkt gesetzte Werte blockieren StyleRules (Validator V8): responsive Werte besser im StyleSheet ändern.
- Actions, Animationen und State bleiben im Dokument, Studio sieht nur die Mock-Daten.
- Abfragen laufen nur, solange das Fenster offen ist oder ein Import live gehalten wird.

## Aufbau

| Datei | Inhalt |
|---|---|
| `src/Plugin.server.luau` | Toolbar, Fenster, Import, Live-Sync, KI folgen |
| `src/Serializer.luau` | Studio → Dokument: Werte kodieren, Snapshot, Diff → Patch-Ops, neues Dokument |
| `src/Http.luau` | Verbindung zur Web-App |
| `build.py` | Baut die `.rbxmx`; bündelt `e2e/studio/importer.luau` (derselbe Importer wie E2E und Instances-Export) und erzeugt das Modul `Registry` aus `api-registry/ui-registry.json` |

Endpunkte der Web-App (`app/server/ruiPlugin.ts`): `GET /api/docs`, `/api/doc`, `/api/live`, `/api/studio/info`; `POST /api/studio/patch?id=` (Ops wie `rui_patch`) und `POST /api/studio/new`. Die POST-Endpunkte verlangen den Header `X-RUI-Client: studio-plugin` und lehnen fremde Browser-Origins ab.

## Lizenz

Das Plugin gehört zu SwissUI-Studio und steht wie das ganze Projekt unter der [MIT-Lizenz](../LICENSE).
