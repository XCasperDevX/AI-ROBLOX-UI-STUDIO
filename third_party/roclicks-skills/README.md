# roclicks-skills (Drittanbieter, MIT)

Quelle: https://github.com/zriptic/roclicks-skills, Commit `a8b66c1bb9cad59cc7c188a0688e80a0637a9f55`
(abgerufen 2026-12-09). Lizenz: MIT, © 2026 RoClicks (roclicks.gg), siehe `LICENSE`.

Übernommen sind nur die Wissensdateien des Skills `roblox-ui-maker` (unverändert). Skripte, Stil-CSS und der
HTML-zuerst-Ablauf sind bewusst **nicht** übernommen: SwissUI-Studio baut UIs als Roblox UI Document
(siehe `ai/GUIDE.md`).

Was davon bei uns gilt, steht auf Deutsch in `ai/knowledge/roblox-ui-lektionen.md`. Die gemessenen
Engine-Fallen prüft der Validator als W14 (ResetOnSpawn) und W15 (Scale in ScrollingFrame mit
AutomaticCanvasSize).

Hinweis: `UI_RESOURCES.md` des Originals ist nicht übernommen. Es empfiehlt automatisches Laden von
ui-resources.com; deren Nutzungsbedingungen verbieten das ohne Erlaubnis des Betreibers.

Zusätzlich übernommen (2026-12-09, gleicher Commit): `roblox-vfx/scripts/vfxtex.py` unverändert, mit
`roblox-vfx/LICENSE` (MIT, RoClicks) und `roblox-vfx/LICENSE-ROQER-SKILLS.txt` (MIT, TabooHarmony).
Genutzt von `assets/tools/ui_fx.py`, das unsere eigenen UI-Effekte in `assets/fx/` zeichnet.
