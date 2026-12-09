# assets

Grafiken für die Roblox-UIs (Icons, Seltenheits-Symbole, 9-Slice-Rahmen, Hintergründe).

- `manifest.json`: alle Assets mit Stil und Motiv. Einzige Quelle für die Prompts.
- `PROMPTS.md`: dieselben Prompts zum Einfügen in ChatGPT (aus dem Manifest erzeugt).
- `raw/`: Rohbilder (1024 px, aus ChatGPT oder `tools/generate.py`).
- `tools/postprocess.py`: freistellen, zuschneiden, 512/256 px, 9-Slice-Werte in `frames/slices.json`, Glow-Sprite, Übersicht `preview.png`.
- `tools/generate.py`: Bild-Baustein mit austauschbarem Backend: `openai` (offizielle Bild-API, eigener Schlüssel, Kostenlimit, Stilvorlagen aus `raw/`) oder `manual` (ChatGPT von Hand). Einrichtung: [`docs/openai-bilder.md`](../docs/openai-bilder.md).
- `tools/openai_images.py`, `tools/openai_prices.json`: gemeinsamer OpenAI-Baustein (auch für `ref2ui`) und Preissätze.

Verläufe werden nicht als Bild erzeugt, sondern nativ mit UIGradient.
