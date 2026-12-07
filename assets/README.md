# assets

Grafiken für die Roblox-UIs (Icons, Seltenheits-Symbole, 9-Slice-Rahmen, Hintergründe).

- `manifest.json`: alle Assets mit Stil und Motiv. Einzige Quelle für die Prompts.
- `PROMPTS.md`: dieselben Prompts zum Einfügen in ChatGPT (aus dem Manifest erzeugt).
- `raw/`: Rohbilder (1024 px, aus ChatGPT oder `tools/generate.py`).
- `tools/postprocess.py`: freistellen, zuschneiden, 512/256 px, 9-Slice-Werte in `frames/slices.json`, Glow-Sprite, Übersicht `preview.png`.
- `tools/generate.py`: optionale Erzeugung über die OpenAI-Bild-API (für die automatische Pipeline).

Verläufe werden nicht als Bild erzeugt, sondern nativ mit UIGradient.
