# Roblox-UI-Lektionen aus der Praxis

Kurzfassung der Regeln, die für SwissUI-Studio-Dokumente gelten. Quelle: `roblox-ui-maker` aus
[roclicks-skills](https://github.com/zriptic/roclicks-skills) (MIT, © 2026 RoClicks, roclicks.gg),
Originaltexte unverändert unter `third_party/roclicks-skills/`. Übernommen am 2026-12-09.

Nicht übernommen: deren Ablauf „erst HTML, dann nach Roblox“. Bei uns gilt weiter `ai/GUIDE.md`
(Dokument statt HTML/CSS). Gemessene Engine-Fakten prüft der Validator als **W14** und **W15**.

## Engine-Fakten (gemessen, Stand Ende 2026)

- **ResetOnSpawn = false** auf jeder ScreenGui, sonst baut Roblox die UI bei jedem Respawn neu (W14).
- **ScrollingFrame mit AutomaticCanvasSize**: Kinder und Grid-Zellen ohne Scale auf der Scroll-Achse
  (Scale rechnet gegen die Canvas, Zeilen fallen zusammen oder wachsen ins Unendliche). Quer zur Achse ist
  Scale in Ordnung (W15).
- **UIStroke skaliert mit einem UIScale darüber** (ältere Doku sagt etwas anderes). Dicke in Design-Einheiten setzen,
  nicht mit dem Faktor multiplizieren.
- **TextSize ≈ Zeilenhöhe**: CSS-Schriftgrösse × 1.215, ganzzahlig, höchstens 100. Passt der Text? `TextBounds`, nicht
  die Label-Grösse.
- **ZIndex ordnet nur Geschwister** (ZIndexBehavior Sibling). Ein geklontes Element bleibt bei ZIndex 1 und landet
  hinter der Panel-Grafik; Global nicht verwenden.
- **CanvasGroup** zeigt nichts, wenn sie vor dem Laden ihrer Bilder rendert: Bilder vorher laden.
- **Alle Kinder löschen** löscht auch UIScale, UIListLayout und UICorner: UI*-Klassen beim Leeren auslassen.
- **BillboardGui** schneidet auf ihre Size zu, auch ohne ClipsDescendants; Knöpfe darauf bekommen unter einer
  Vollbild-ScreenGui keine Klicks.
- **Roblox-Topbar** (`GuiService.TopbarInset`) behält ihre Grösse, während ein UIScale die eigene UI verkleinert;
  der Wert ändert sich nach dem Start und auf Phones. Ecken-Gruppen zur Laufzeit darunter schieben.
- **Bilder**: Roblox nimmt nur PNG, JPG, BMP, TGA. Viele „.png“ aus dem Netz sind WebP: echten Typ prüfen.
  Ein Decal-Id zeigt in ImageLabel nichts, es braucht die Image-Id.
- **Escape gehört dem Roblox-Menü**: Schliessen auch über `GuiService.MenuOpened`; alle Schliess-Wege (X, Esc,
  Gamepad B, Hintergrund) lösen dieselbe Aktion aus.

## Gestaltung

- **„KI-Look“** = flache beige Rechtecke, eine Schrift, keine Tiefe, keine Bewegung. Dagegen: Themen-Palette,
  Display-Schrift, Panels mit Schatten und Kante, „3D“-Knöpfe (dunkle Lippe unter farbiger Fläche, Fläche sinkt beim
  Drücken), Zähler, die hochzählen.
- **Stil kommt aus einer Referenz**: Palette, Panel-Form, Konturdicke, Textur, Schrift, Knöpfe, Dichte erst als Tokens
  festhalten, dann Screens bauen. Eine Stil-Referenz ist etwas anderes als eine Layout-Referenz.
- **Gleiche Elemente, gleiche Behandlung**: eine Knopf-Komponente, nur die Farbe variiert. Ein Toast-Stil, ein
  Bestätigungs-Dialog, ein Schliessen-Knopf, ein Zahlenformat für das ganze Spiel.
- **Verschachtelte Rundungen**: innerer Radius = äusserer Radius − Abstand.
- **Konturen fast schwarz** und kräftig (Titel ~3 px sichtbar, Fliesstext 1.5–2.5 px). Eine Kontur in
  Hintergrundfarbe verschwindet.
- **Dunkle Themes** mit Fast-Schwarz (#121212, #0B1215, #101720), nicht #000.
- **9-Slice**: Verläufe nur in den festen Rändern, die gestreckte Mitte einfarbig.
- **Ein UIAspectRatioConstraint pro Abschnitt** (oberster Frame), nicht auf jedem Kind.
- **Gesperrt/zu teuer**: grauer Knopf, Preis bleibt weiss und lesbar; Tippen sagt, wie viel fehlt.

## HUD und Mobile

- **HUD ruhig halten**: Hauptwährung, ein Ziel, Leben/Energie, Hotbar, 4–5 Kernknöpfe. Rest in Menüs.
- **Badges** nur aus Daten und nur für etwas, das man tun kann; keine festen „!“.
- **Tippziele** ≥ 48 Bildschirm-px (bei 1920×1080-Design ~124 px), Hauptknopf 150–190. Thumbstick, Sprung und Topbar
  freihalten.
- **Phone-Mindestgrössen** (1920×1080-Design, Phone ~0.36×): Fliesstext ≥ 26, Titel ≥ 40.
- **Über hellen 3D-Welten** reichen 80 % Deckkraft nicht: grosse Panels 90 %+.
- **Jede PC-Aktion auch für Touch**; Tasten-Hinweise ausblenden, wenn `TouchEnabled and not KeyboardEnabled`.
- **Gamepad**: Panels als SelectionGroup, beim Öffnen ersten Knopf auswählen, B schliesst.

## Texte und Zahlen

- Fehlermeldungen nennen das Hindernis und den Ausweg („Brauchst 3 Weizen“, nicht „Nicht genug Ressourcen“).
- Nie rohe Ids, „?“, „nil“ oder leere Platzhalter anzeigen. Mock-Werte beim ersten Zeichnen ersetzen oder ausblenden.
- Ein Zahlenformatierer für alles. Abkürzen ohne Aufrunden in die nächste Stufe (999 600 → „999.6K“, nicht „1K“).
  Testwerte: 0, 999, 1000, 1234, 99999, 100000, 250000, 999600, 1e6, −2500.
- Robux-Preise mit dem Robux-Zeichen (`utf8.char(0xE002)`), ohne Leerschlag zur Zahl, nie „R$“.
- Toasts ≤ ~40 Zeichen, ein Verb; gleiche Toasts zusammenfassen, höchstens ~4 gleichzeitig.
- Null-Belohnungen ausblenden („+0“). Belohnungen nie automatisch einlösen, immer über einen sichtbaren Knopf.

## Listen und Eingabe

- **Listen an Ort und Stelle aktualisieren**, nicht neu aufbauen (neu aufbauen frisst Taps, Activated braucht
  Drücken und Loslassen auf derselben Instanz).
- Feste Zeilenzahl im Mock verschluckt Daten: Listen müssen wachsen oder scrollen.
- Solange ein Panel offen ist, keine Klicks in die Welt; der Abdunkel-Hintergrund ist Active.

## Tipps aus der Community (ui-resources.com/tips)

Eigene Formulierung der Tipps, keine Bilder übernommen. Danke an Uno, Stuxfian, T3C, Mamba und designeducation.
Der Validator prüft sie als W16 bis W20, W3 prüft den Kontrast schon länger.

- **Verschachtelte Ecken** (Uno): innerer UICorner-Radius = äusserer Radius − Abstand dazwischen. Gleicher Radius
  innen und aussen ergibt einen ungleichen Spalt an der Ecke (W16).
- **Gleiches Padding** (Uno): links und rechts gleich, am besten auf allen Seiten gleich (W17).
- **UIAspectRatioConstraint sparsam** (Stuxfian): eine pro Abschnitt auf dem obersten Frame, damit Grössen auf
  allen Geräten stimmen, dazu Text, der skalieren muss. Nicht unter einem Vorfahren mit eigener Constraint, nicht
  überall: unübersichtlich und kostet Leistung (W18).
- **Kontrast und Farbanzahl** (T3C, Mamba): Text muss sich klar vom Hintergrund abheben (W3, WCAG 4.5:1, grosse
  Schrift 3:1). Wenige Farben, nur das Wichtigste sticht heraus. Kein gesättigter Farbton auf seinem Nachbarn
  (Rot auf Orange, Grün auf Gelb) (W19).
- **Weiches Schwarz** statt #000000 für dunkle Flächen, z. B. #121212, #191919, #1D1F21, #0B1215, #101720,
  #222428 (W20). Scrims dürfen schwarz sein.
- **Farbharmonie** (designeducation): komplementär (gegenüber auf dem Farbkreis, für Kontrast, z. B. Hauptaktion),
  analog (Nachbarn, ruhig und harmonisch), triadisch (drei gleich verteilte Töne, lebendig, sparsam einsetzen),
  monochrom (ein Ton in Helligkeitsstufen, gut für Flächen). Warme Farben wirken energisch, kalte beruhigend.
  Tokens so wählen: eine Grundfarbe, eine Akzentfarbe nach einer Harmonie, der Rest neutral.
