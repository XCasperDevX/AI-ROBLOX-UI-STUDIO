@AGENTS.md

## Nur für Claude

- Für Roblox-UIs gibt es zusätzlich den Skill `roblox-ui` (`.claude/skills/roblox-ui/SKILL.md`), er führt durch denselben Ablauf.
- Der MCP-Server steht in `.mcp.json`. Beim ersten Start fragt Claude Code, ob er erlaubt ist: zustimmen.
- Live-Heartbeat ohne Python: `node tools/rui-live.mjs --thread "<Titel>" --doc <dok.json> --focus <id> --note "<was>"`, am Ende `--done`.
