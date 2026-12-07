# E2E: CoreGui-Sperrzonen und ScreenInsets (Play-Modus)

Stand: 7. Dezember 2026, Place1, Play-Modus (Client). Script `e2e/studio/measure-coregui.luau`, Daten `e2e/fixtures/studio-coregui/`, Vergleich `node e2e/compare-coregui.js` → `e2e/out/diff-coregui/`. Geräte: Desktop 844×390, iPhone 6 Plus, iPhone 16 Pro (Notch), iPad 10.

## Gemessen (Bildschirmkoordinaten im sicheren Viewport)
| Was | Wert |
|---|---|
| `GuiService:GetGuiInset()` | 0, 58 auf allen Geräten (Desktop, Phone, Tablet) |
| `GuiService.TopbarInset` | x 164 bis Breite, y 0–58 (frei für eigene Topbar-Elemente) |
| ScreenInsets `None` | ganzer physischer Bildschirm, beim iPhone 16 Pro inkl. Notch (−62 … 812) |
| ScreenInsets `DeviceSafeInsets` | sicherer Viewport (iPhone 16 Pro: 750 statt 874 breit), inkl. Topbar-Streifen |
| ScreenInsets `CoreUISafeInsets` (Default jeder ScreenGui) | unter der Topbar: y 58 bis unten |
| ScreenInsets `TopbarSafeInsets` | x 164 bis rechts, y 0–58 |
| Roblox-Menü | 16, 12, 44×44 (rund) |
| Chat/Unibar | 68, 12, 96×44 |
| Lebensleiste | Breite−141, 12, 125×44 (nur bei Schaden sichtbar) |
| Chatfenster | 8, 62, Breite min(0,4·W, 475), Höhe 0,25·(H−58) |
| Thumbstick-Bereich (Touch) | x 0 … 0,4·W, y 58+(H−58)/3 bis unten (Rahmen ragt 100 px über den Rand) |
| Sprung-Button (Touch) | klein (min(W,H) ≤ 500): 70 px, bei W−95 / H−90; sonst 120 px, bei W−170 / H−210 |

Abweichungen zum Vorschlag aus dem Chat: Topbar-Buttons beginnen bei y 12, aber Menü und Chat sind 44 px gross wie angegeben; rechts gibt es ohne Mitspieler keine dauerhafte Unibar, nur die Lebensleiste bei Schaden. Jump ist auf kleinen Phones 70 px, nicht 120. Der Thumbstick-Bereich ist kein 140-px-Kreis, sondern das ganze untere linke Feld (dynamischer Thumbstick).

## Renderer
Neu: `play=1` (Play-Vorschau), `notch=<px je Seite>`, `zones=1` (Overlay). Die ScreenGui wird nach ihren ScreenInsets platziert (Default CoreUISafeInsets), Zonen werden als schlichte Platzhalter gezeichnet (keine Roblox-Texturen). Buttons, TextBoxen und ImageButtons, deren sichtbarer Teil in einer Sperrzone liegt, kommen ins Log.

## Vergleich Browser ↔ Studio
| Gerät | ScreenInsets | Zonen | Shop-Objekte |
|---|---|---|---|
| Desktop 844×390 | 4/4 gleich | 4/4 | 15/15 |
| iPhone 6 Plus | 4/4 | 6/6 | – |
| iPhone 16 Pro (Notch 62) | 4/4 | 6/6 | 15/15 |
| iPad 10 | 4/4 | 6/6 | 15/15 |

## Befund für das Shop-Beispiel
Im Spiel liegt der Shop wegen CoreUISafeInsets 58 px tiefer und kleiner als im Edit-Modus. Auf Touch-Geräten liegt „Kaufen“ unter Thumbstick-Bereich und Sprung-Button (in Studio sichtbar), auf dem iPad auch eine Karte im Chatfenster-Bereich.
