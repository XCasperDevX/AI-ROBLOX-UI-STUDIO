# ai: Roblox-UIs mit der eigenen KI bauen

Das Studio hat keine eigene, fest eingebaute KI. Jede KI kann es bedienen: Claude, ChatGPT/Codex, Cursor, GitHub Copilot, Gemini, Windsurf und alle anderen, die MCP oder ein Terminal können. Alle bekommen dieselben Werkzeuge und denselben festen Ablauf, damit man nicht herumprompten muss.

| Datei | Zweck |
|---|---|
| `GUIDE.md` | Der feste Ablauf und die Designregeln. Jede KI liest ihn zuerst (`rui_guide`). |
| `rui_mcp.py` | MCP-Server (stdio und HTTP), ohne Zusatzpakete |
| `rui.py` | Gleiche Funktionen als Befehlszeile, für KIs ohne MCP |
| `rui_core.py` | Gemeinsamer Kern: Dokumente, Prüfen, Patch, Vorschaubild, Registry, Export, Live-Meldung |
| `render.js` | Vorschaubild mit dem Browser-Renderer (`renderer/`) |
| `templates/` | Startvorlagen (`blank`) |

## Werkzeuge

| MCP-Tool | Befehlszeile | macht |
|---|---|---|
| `rui_guide` | `python ai/rui.py guide` | Ablauf und Regeln |
| `rui_documents` | `docs` | Dokumente, Beispiele, Vorlagen |
| `rui_read` | `read <dok>` | Dokument lesen |
| `rui_new` | `new <Name> [--template blank]` | neues Dokument in `documents/` |
| `rui_write` | `write <dok> [datei\|-]` | ganzes Dokument schreiben + prüfen |
| `rui_patch` | `patch <dok> '<ops>'` | gezielte Änderungen per id + prüfen |
| `rui_validate` | `validate <dok>` | Schema, Roblox API, Designregeln |
| `rui_render` | `render <dok> --devices desktop,phone [--theme ..] [--play] [--zones]` | PNG wie in Roblox, MCP gibt das Bild direkt an die KI |
| `rui_lookup` | `lookup <Klasse\|Enum> [--filter ..]` | Roblox API Registry |
| `rui_export` | `export <dok> --format react-luau\|instances` | nach `out/export/` |
| `rui_live` | `live <dok> --thread ".." [--focus id] [--note ..]` / `--done` | Web-App zeigt live, woran die KI arbeitet |
| | `prompt` | Komplett-Prompt für Chat-KIs ohne Dateizugriff |

Alle Pfade sind relativ zum Repository und müssen darin liegen.

## Einmal einrichten (auf dem Rechner mit dem Repo)

```bash
pip install -r requirements.txt          # Python 3.10+
cd e2e && npm install && cd ..           # nur für Vorschaubilder: Node 18+, plus Chrome oder Edge
python ai/rui.py validate schema/examples/shop-ui.json   # Test
```

Unter macOS/Linux heisst Python oft `python3`: dann in den Konfigurationsdateien unten `python` durch `python3` ersetzen.

## Pro KI

Das Repository öffnen genügt bei den meisten: Anleitung und MCP-Server sind schon eingetragen.

| KI | Anleitung liest sie aus | MCP-Server eingetragen in | Was du tun musst |
|---|---|---|---|
| **Claude Code** | `CLAUDE.md` (bindet `AGENTS.md` ein), Skill `.claude/skills/roblox-ui` | `.mcp.json` | Im Repo `claude` starten, Server einmal erlauben |
| **Claude Desktop / claude.ai** | – | eigene Datei | In *Einstellungen → Entwickler → Konfiguration bearbeiten* (`claude_desktop_config.json`) eintragen, siehe unten |
| **Cursor** | `AGENTS.md`, `.cursor/rules/roblox-ui.mdc` | `.cursor/mcp.json` | Repo öffnen, unter *Settings → MCP* den Server einschalten |
| **GitHub Copilot (VS Code)** | `AGENTS.md`, `.github/copilot-instructions.md` | `.vscode/mcp.json` | Repo öffnen, im Chat den Agent-Modus wählen, Server starten |
| **Gemini CLI** | `GEMINI.md` (bindet `AGENTS.md` ein) | `.gemini/settings.json` | Im Repo `gemini` starten |
| **Codex (CLI / IDE)** | `AGENTS.md` | `.codex/config.toml` | Projekt als vertrauenswürdig markieren; sonst Block in `~/.codex/config.toml` kopieren |
| **ChatGPT (App/Web)** | MCP-Anweisungen des Servers | Connector | Entwicklermodus + HTTP-Server, siehe unten. Ohne das: `prompt` |
| **Windsurf, JetBrains, andere** | `AGENTS.md` | in deren MCP-Einstellung | stdio-Server: `python <repo>/ai/rui_mcp.py` |
| **Jede Chat-KI ohne Tools** | `python ai/rui.py prompt` | – | Prompt einfügen, Antwort als `documents/<name>.json` speichern, Fehler von `validate` zurückgeben |

### Claude Desktop (und alle Apps mit globaler MCP-Datei)

```json
{
  "mcpServers": {
    "roblox-ui-studio": {
      "command": "python",
      "args": ["C:\\Users\\<du>\\...\\AI-ROBLOX-UI-STUDIO\\ai\\rui_mcp.py"]
    }
  }
}
```

### ChatGPT

ChatGPT erreicht nur MCP-Server mit HTTPS-Adresse im Internet, keine lokalen Programme. So geht es trotzdem:

1. Server mit geheimem Pfad starten: `python ai/rui_mcp.py --http 8765` (zeigt die Adresse mit Token; festen Token mit `RUI_MCP_TOKEN=...`).
2. Tunnel öffnen, z. B. `cloudflared tunnel --url http://127.0.0.1:8765`.
3. In ChatGPT unter *Einstellungen → Apps & Connectors → Erweitert* den **Entwicklermodus** einschalten, Connector anlegen mit `https://<tunnel-adresse>/mcp/<token>`, ohne Anmeldung.
4. Den Token wie ein Passwort behandeln: wer ihn hat, kann Dokumente im Repo schreiben. Tunnel nach der Arbeit schliessen.

Codex (die Programmier-KI von OpenAI) braucht das nicht, sie nutzt den lokalen Server direkt.

## Live zusehen

Läuft die Web-App (`app/`, http://127.0.0.1:5173), zeigt sie oben „KI arbeitet: …“, sobald eine KI `rui_live` meldet. **Live folgen** springt zum Dokument und markiert das Element. `rui_new`, `rui_write` und `rui_patch` melden automatisch; als Name nimmt der MCP-Server die KI (z. B. „Cursor“, „Claude Code“). Die Meldung liegt in `.rui-live/<name>.json`, im gleichen Format wie `tools/rui-live.mjs`.

## Grenzen

- Die Vorschau zeigt Bilder ohne hochgeladene Asset-ID leer (wie Studio). ParticleEmitter2D und ViewportFrame zeichnet sie noch nicht.
- Dokumente mit `screens[]` (mehrere ScreenGuis) brauchen den neueren Renderer aus der Web-App; im älteren Stand rendert nur `root`.
