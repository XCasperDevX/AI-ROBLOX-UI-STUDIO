# E2E: Inventar-UI im Galaxy-Stil (Stil-Referenz, eigene Inhalte)

Stand: 7. Dezember 2026, Studio 0.749, Place1 (Baseplate, ungespeichert), Edit-Modus.
Dokument `schema/examples/inventory-ui.json` (Schema v2), Validator: OK, 0 Warnungen.
Ablauf: `RUI_SET=inventory node shoot-web.js && RUI_SET=inventory node compare.js`, Studio-Daten `e2e/fixtures/studio-inventory/` (gemessen mit `e2e/studio/measure-doc.luau`).

Ein Screenshot eines anderen Spiels diente nur als Stilreferenz (Layout, Farbwirkung). Namen, Figuren, Bilder und Assets sind eigene Platzhalter.

## Aufbau
- Links Detailspalte: Name mit Favorit- und Schloss-Symbol (aus Frames gebaut), Seltenheit mit Verlaufstext, Preis, Level und XP-Balken, Werte-Liste (repeat), Aktionsknöpfe (repeat).
- Mitte: `ViewportFrame` als Platz für das 3D-Modell, mit Sockel-Glow und Silhouette als Platzhalter.
- Rechts: Filterknopf, Suchfeld (`TextBox` mit Platzhalter), grosses „X“, Kartenraster (`UIGridLayout` + `UIAspectRatioConstraint`) mit Seltenheitsfarben (Common, Rare, Epic, Legendary, Secret), Level-Pille, Ausgerüstet-Haken, Tooltip, Kapazität.
- Hintergrund: Verlauf, radialer Glow, Sterne, Lichtstreifen, `ParticleEmitter2D` (Beta, als solche deklariert).
- Styling komplett nativ: Tokens (Farben, Seltenheits-Verläufe als ColorSequence, Abstände, Radien, Fonts), Theme „galaxy“, ~120 StyleRules, GuiState `:Hover`/`:Press` mit `::UIScale`, dynamische Tags aus den Daten (`Selected`, `Equipped`, `Peek`, `Empty`).
- Responsive über StyleQuery: `@Compact` (Breite < 1200: Showcase aus, Tooltip aus), `@Short` (Höhe < 800: kleinere Schrift und Abstände), `@Touch` (Tooltip aus, grössere Ziele).
- CoreGui: `ScreenInsets = DeviceSafeInsets`, Inhalt 58 px unter der Topbar. Erweiterung `rui.coregui` erzeugt beim Import ein LocalScript, das Chat, Spielerliste, Rucksack, Lebensleiste und die Touch-Steuerung ausblendet, solange das Menü offen ist; die Vorschau lässt die entsprechenden Sperrzonen weg.

## Ergebnis Browser ↔ Studio
| Szenario | aktive Queries | Geometrie > 0,5 px | TextBounds > 1 px | Fläche abweichend | Text abweichend |
|---|---|---|---|---|---|
| 1920×1080 | – | 24 | 3 | 0,57 % | 9,2 % |
| 1280×720 | Short | 11 | 2 | 0,91 % | 11,3 % |
| 1024×768 | Compact, Short | 11 | 2 | 1,12 % | 8,5 % |
| 844×390 | Compact, Short | 11 | 2 | 2,69 % | 10,8 % |
| 736×414 Touch (iPhone 6 Plus) | Compact, Short, Touch | 11 | 2 | 3,43 % | 12,8 % |

Alle Geometrie-Abweichungen sind 1 px (eine 2 px) und folgen aus Textbreiten mit FredokaOne: das Metrikmodell trifft einzelne Wörter um 1–2 px daneben, und mit `AutomaticSize` verschieben sich die Nachbarn in der Zeile um diesen Pixel. Die Shop-Referenz (Montserrat, GothamSSm) bleibt bei 0 Abweichungen.
Die Text-Prozente sind höher als beim Shop, weil hier fast jeder Text eine dicke Kontur (UIStroke) hat und FredokaOne im Browser durch „Fredoka“ ersetzt wird; die Kantenpixel unterscheiden sich, Lage und Grösse stimmen.

![1920×1080](img/inventory-1920x1080.jpg)
![1280×720](img/inventory-1280x720.jpg)
![736×414 Touch](img/inventory-736x414-touch.jpg)

## Gemessen und eingebaut
- UIGradient: Farben interpolieren in Gamma-2 (c = √(lerp(a², b²))), Transparenz linear; Radial ist ein Kreis mit Radius (B+H)/4 um die Mitte; der Verlauf multipliziert `BackgroundColor3`.
- UIGradient auf einem `TextButton` blendet auch dessen Text aus. Aktionsknöpfe haben deshalb einen eigenen Hintergrund-Frame.
- Gleiche LayoutOrder unter einem Layout sortiert Roblox nicht stabil (Werte und Aktionen standen umgekehrt). Importer und Renderer setzen `LayoutOrder = Index` für repeat-Kopien, neue Validator-Regel W6.
- Neue Validator-Regel W5: StyleSheet mit Regeln, das nirgends verlinkt ist (die erste Version war deshalb ungestylt).
- W3 (Kontrast) misst Text mit Kontur gegen die Konturfarbe.
- FredokaOne in `font-metrics.json` nachgemessen (`measure-fonts.luau` mit `ONLY`-Filter).
- Renderer: ViewportFrame, TextBox-Platzhalter, UIShadow (als box-shadow), Rotation, AutomaticSize für Text und Frames, Textverläufe (background-clip), Text-Kontur mit runden Ecken, Ausrichtung in Listen, dynamische Tags, `rui.coregui`.
- Bugfix im Importer: die Wurzel bekam ein Zeilenende als id-Suffix, dadurch war die erste Geometrie-Messung unlesbar und meldete fälschlich 0 Abweichungen.

## Was ohne Asset-Pipeline fehlt
- Porträts und Icons der Karten, Münze, Rucksack und Partikeltextur sind Formen aus Frames oder leer. Ein Asset-Upload (Open Cloud) mit `rbxassetid` fehlt noch.
- Das 3D-Modell im `ViewportFrame` fehlt: die Vorschau zeigt nur den Platz, Studio ebenso. Dafür braucht es Modell-Assets und eine Kamera-Konfiguration im Dokument.
- `ParticleEmitter2D` ist angelegt, aber ohne Textur unsichtbar; der Browser zeichnet es gar nicht.
- Berechnete Bindungen fehlen im Schema: die Breite des XP-Balkens ist fest gesetzt statt aus `xp / xpMax` berechnet.
- Tooltip-Position folgt nicht der Maus, sie ist pro Karte fest.
- Verlaufstext im Browser ist eine Annäherung (Roblox legt den Verlauf über die TextBounds, der Browser über das Element).
- UIShadow-Unschärfe ist nicht gegen Studio kalibriert.
- FredokaOne wird im Browser durch Google „Fredoka“ ersetzt (Glyphen leicht anders); 1–2 px Restfehler im Metrikmodell.
- Hover und Press wurden nur im Edit-Modus über Regeln geprüft; ein Play-Test der CoreGui-Erweiterung steht noch aus.
