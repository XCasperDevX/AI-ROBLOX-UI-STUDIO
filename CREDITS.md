# Credits und Dank

SwissUI-Studio steht auf den Schultern vieler Menschen, die ihr Wissen und ihre Arbeit teilen. Danke!

Hier steht, was wir von wem verwenden und unter welcher Lizenz. Die vollständigen Lizenztexte liegen jeweils
im genannten Ordner. Wer etwas aus SwissUI-Studio weitergibt, gibt diese Lizenztexte mit.

## Im Repository enthalten

| Was | Von | Lizenz | Lizenztext |
|---|---|---|---|
| Wissensdateien des Skills `roblox-ui-maker` | RoClicks ([roclicks.gg](https://roclicks.gg), [roclicks-skills](https://github.com/zriptic/roclicks-skills)) | MIT | `third_party/roclicks-skills/LICENSE` |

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

## Eigene Referenz-Sammlung

Was du selbst von Hand in `refs/sammlung/` lädst, bleibt lokal. `python ai/rui.py sammlung credits` schreibt die
Urheber dieser Referenzen in `refs/sammlung/CREDITS.md`.
