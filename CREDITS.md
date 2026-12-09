# Credits und Dank

SwissUI-Studio steht auf den Schultern vieler Menschen, die ihr Wissen und ihre Arbeit teilen. Danke!

Hier steht, was wir von wem verwenden und unter welcher Lizenz. Die vollständigen Lizenztexte liegen jeweils
im genannten Ordner. Wer etwas aus SwissUI-Studio weitergibt, gibt diese Lizenztexte mit.

## Im Repository enthalten

| Was | Von | Lizenz | Lizenztext |
|---|---|---|---|
| Wissensdateien des Skills `roblox-ui-maker` | RoClicks ([roclicks.gg](https://roclicks.gg), [roclicks-skills](https://github.com/zriptic/roclicks-skills)) | MIT | `third_party/roclicks-skills/LICENSE` |
| `vfxtex.py` (Texturen mit numpy zeichnen), daraus unsere Effekte in `assets/fx/` | RoClicks, nach roblox-animation-vfx von TabooHarmony ([Roqer](https://github.com/S4US/Roqer)) | MIT | `third_party/roclicks-skills/roblox-vfx/LICENSE`, `LICENSE-ROQER-SKILLS.txt` |

## Werkzeuge, die SwissUI-Studio aufruft (nicht im Repository)

| Werkzeug | Von | Lizenz | Wofür |
|---|---|---|---|
| [Lune](https://github.com/lune-org/lune) 0.11 | Filip Tibell und Mitwirkende (lune-org) | MPL-2.0 | Baut `.rbxm`/`.rbxmx` aus dem UI Document (`tools/lune/build_rbxm.luau`) und führt die Luau-Tests der React-Luau-Runtime aus (`tests/luau/`). Wird separat installiert (`rokit add lune-org/lune` oder `cargo install lune --locked`), liegt nicht im Repo. |

## Vom Werkzeug geladen (nicht im Repository, jederzeit neu ladbar)

`python assets/tools/open_icons.py fetch` lädt diese Icon-Sets in festen Versionen aus der npm-Registry.
Alle erlauben Nutzung, Änderung und Weitergabe, auch kommerziell und in Open-Source-Projekten, solange der
Lizenzhinweis mitkommt.

| Set | Von | Lizenz | Lizenztext |
|---|---|---|---|
| [Lucide](https://lucide.dev) | Lucide Icons and Contributors | ISC | `third_party/icons/lucide/LICENSE` |
| [Bootstrap Icons](https://icons.getbootstrap.com) | The Bootstrap Authors | MIT | `third_party/icons/bootstrap-icons/LICENSE` |
| [Phosphor Icons](https://phosphoricons.com) | Phosphor Icons (Helena Zhang, Tobias Fried) | MIT | `third_party/icons/phosphor/LICENSE` |
| [Material Symbols](https://fonts.google.com/icons) | Google | Apache 2.0 | `third_party/icons/material-symbols/LICENSE` |

Referenz-Bibliothek, nur lokal auf Wunsch geladen:

| Werk | Urheber | Lizenz | Wie genutzt |
|---|---|---|---|
| [roblox-ai](https://github.com/isaiahagi/roblox-ai) (Referenz-Bibliothek, roblox-refs) | Isaiah Boyd | MIT (Code und Verzeichnis); die enthaltenen Screens, Icons und Thumbnails gehören den jeweiligen Spielen und Autoren | Wird nur auf Wunsch lokal geholt (`python ai/rui.py refs fetch`, `refs/library/`, gitignored). Dient als Stil-Vorbild und als Prüfbild für ref2ui. Nichts davon liegt im Repo oder gelangt in Exporte. |

Empfohlen zum Selbst-Laden (CC0, keine Nennung nötig, wir nennen sie trotzdem gern):
[Kenney](https://kenney.nl) (UI Pack, Game Icons, Blocky Characters) und
[Xelu's Keyboard & Controller Prompts](https://thoseawesomeguys.com/prompts) von Xelu (Those Awesome Guys).
Bei den Controller-Symbolen gelten die Markenrechte der Hersteller weiter.

## Ideen und Tipps (nur Wissen, nichts kopiert)

Diese Menschen haben Gestaltungs-Tipps geteilt, aus denen unsere Prüfregeln W16 bis W20 entstanden sind.
Ihre Bilder sind nicht Teil des Projekts.

- **Uno**: verschachtelte Ecken (innerer Radius = äusserer Radius minus Abstand), gleichmässiges Padding
- **Stuxfian** (Gründer von [UI Resources](https://ui-resources.com)): UIAspectRatioConstraint gezielt statt überall
- **T3C** und **Mamba**: Kontrast und Farbwahl
- **designeducation**: Farbtheorie und Farbharmonien

Danke auch an die Community hinter [UI Resources](https://ui-resources.com) für die Sammlung und an
[RoClicks](https://roclicks.gg) für das offen geteilte Praxiswissen.

## Nicht im Repository: VFX-Texturpack von roclicks.gg

Das Pack mit 1936 Effekt-Texturen (Sprites, Flipbooks, Beams & Trails) hat keine Lizenzangabe. Die Datei- und
Ordnernamen deuten auf eine Sammlung von Werken verschiedener Leute hin. Es bleibt deshalb nur in der lokalen
Sammlung. Unsere Effekte in `assets/fx/` sind selbst gezeichnet (`python assets/tools/ui_fx.py`).

## Eigene Referenz-Sammlung

Was du selbst von Hand in `refs/sammlung/` lädst, bleibt lokal. `python ai/rui.py sammlung credits` schreibt die
Urheber dieser Referenzen in `refs/sammlung/CREDITS.md`.
