---
name: image-to-roblox-ui
description: Baut eine Roblox-UI aus einem Bild (Screenshot, Mockup, Referenz) so exakt wie möglich nach – immer mit dem Werkzeug image_to_roblox_ui bzw. `python -m ref2ui run`, fester Ablauf, Diff-Schleife und Qualitäts-Gate. Verwenden, sobald jemand ein Bild gibt und eine Roblox-UI, ein UI-Dokument, eine Kopie, einen Nachbau oder „genau so“ möchte.
---

# Bild → Roblox-UI (verbindlicher Ablauf)

Du baust nie von Hand nach. Der Ablauf steckt im Code (`ref2ui/pipeline.py`), Schwellen in `ref2ui/config.py`.
Deine Aufgabe: Werkzeug aufrufen, Gate prüfen, ehrlich berichten.

## Schritte (immer in dieser Reihenfolge)
1. **Rechte klären (eine Frage, nur wenn unklar):** Gehört die Grafik im Bild der Person? Nur dann `own_assets: true`.
   Fremde Spiele/Screenshots: Standard `false`. Bekannte Figuren, Logos, Marken nie übernehmen.
2. **Werkzeug aufrufen:** MCP `image_to_roblox_ui {image, out?, own_assets?, thread?}` oder
   `python -m ref2ui run <bild> --out <ordner> [--own-assets] --thread "<Titel deines Threads>"`.
   Die Pipeline schreibt dabei selbst den Live-Heartbeat (`.rui-live/`) für die Web-App mit `<out>/ui.json`
   als Dokument, damit die Person live folgen kann.
3. **Kein Cache und keine Claude-API?** (Meldung „Keine Szene im Cache“): `python -m ref2ui prompt <bild>` ausgeben,
   die drei Durchgänge selbst ausführen (Bild ansehen, Szene nach Schema schreiben), Datei speichern,
   Nutzt die UI mehrere Schriftarten (Serifen-Titel, kursive Reiter, kleine Zahlen), jedem Text eine `font_role` geben;
   das Font-Matching wählt dann je Rolle eine Schrift (nach Glyphform, nicht nach Pixelfehler).
   **Linien-Analyse zuerst:** `python -m ref2ui lines <bild> --out <ordner>` erzeugt `overview.png` und vergrösserte
   Kacheln (`tile-x…-y….png`) mit Koordinatenraster (25/50 px, gelb beschriftet), dunkle Linien rot `d0…`,
   helle blau `l0…`, dazu `lines.json`. Kacheln ansehen, bevor du die Szene schreibst: Zierlinien, Trennstriche,
   Rahmen und gemalte Kanten bekommen `"line": "l5"` (oder eine Liste für unterbrochene Linien) statt geschätzter
   Lage; die Box gibt dann nur die sichtbare Länge vor. Der Critic meldet gerade Linien ohne Baustein.
   `python -m ref2ui validate <szene>` und dann `run … --vision <szene>`. Boxen nur grob (±10 px) –
   alles Genaue misst das Werkzeug. Danach liegt die Szene im Cache: gleiche Eingabe = gleiche Ausgabe.
4. **Gate prüfen:** Exit-Code 0 / `gate_passed: true` = fertig.
   Nicht bestanden → `report.md` lesen. Nur die **Szene** korrigieren (fehlender Baustein, falscher Text,
   falsche Gruppe, Slot-Art, Störfläche vergessen) und erneut laufen lassen. Nie Messwerte, Farben oder
   Positionen im Dokument von Hand ändern. Höchstens 3 Korrektur-Läufe; danach ehrlich berichten.
5. **Berichten:** Treue je Bereich aus `report.md` (Tabelle), Heatmap/Vergleich (`compare.png`) zeigen,
   Platzhalter-Slots nennen (`assets/slots.json`) und welche Skills sie füllen:
   `roblox-ui-image-slots` (Icons, Hintergrund, Generator, Upload), `roblox-figure-render` (Figuren/Porträts),
   `roblox-ui-baked-effects` (Glows, Schatten, Unschärfe).
6. **Studio-Gegenprobe (wenn Studio verbunden):** nur in Place1. `ui.json` mit `e2e/studio/importer.luau`
   importieren, Screenshot in Designgrösse, gegen `preview.png` vergleichen (`e2e/compare.js`-Methode).

## Was das Werkzeug tut (zur Erklärung, nicht nachbauen)
normalize (Breite 1920) → vision (3 Durchgänge, Cache pro SHA-256) → lines (Hesse-Rinnen/-Grate, Raster-Overlays,
`line`-Verweise auflösen) → measure (Kanten-Snap, Füllfarbe+Transparenz
gegen Hintergrund-Platte, Verläufe per Regression, Ausblenden, Eckradius per IoU, Ränder, Text-Tinte/Farbe/
Verlauf senkrecht oder waagrecht/Kontur, Balken) → build (Komponenten-Bibliothek, Schema v2, ganzzahlige Offsets
wie Roblox) → fit (Font-Matching, Overlay-Messung, Render-Diff-Schleife mit gleichzeitiger Störung, Ergebnis
gecacht) → effects (Glows backen) → slots (Ersatzbilder) → hybrid (nur eigene Grafik) → score (dE<8 je Bereich,
Heatmap) → critic (feste Prüfliste) → report + Gate.

## Tricks, die eingebaut sind (Hintergrund für Befunde im Bericht)
- **Exakte Roblox-Glyphen:** Der Render-Server registriert die Schriftdateien der lokalen Studio-Installation
  (`%LOCALAPPDATA%/Roblox/Versions/*/content/fonts`, oder `ROBLOX_FONTS_DIR`) je Schnitt. Fehlt ein Schnitt lokal
  (Cloud-Schnitte wie Montserrat ExtraBold), gilt die gleiche Schrift von Google Fonts. Gewicht 900 heisst in
  Roblox `Heavy`. Die Schriftdateien werden nie ins Repo kopiert.
- **Durchscheinende Overlays (Tooltips, Popups):** T wird aus Pixelpaaren quer zur Overlay-Kante gelöst
  (aussen = darunter, innen = Mischung), nicht gegen die Hintergrund-Platte. Blendet ein Overlay nach unten aus
  (keine Unterkante), wird T je Zeile gemessen, als Rampe (konstant, dann linear bis unsichtbar) in einen
  UIGradient-Transparency übersetzt und die Box verlängert. Alles darunter wird entmischt neu gemessen,
  sonst wäre es doppelt abgedunkelt.
- **Hybrid (nur `own_assets`):** Bausteine, die nativ unter `HYBRID_MIN` (90 %) bleiben, werden zum Bild-Stück
  aus der eigenen Grafik (ImageLabel, Kinder bleiben nativ darüber, Text als Attribut `RuiText`).
  Der Hintergrund ist dann die Referenz ohne UI. Bei fremder Grafik ist Hybrid immer aus.
- **Browser-Cache:** Bild-URLs tragen einen Inhalts-Hash (`?v=`), sonst zeigt der Renderer alte Ausschnitte.

## Grenzen, die du ehrlich nennst
- Schrift: nur Roblox-Schriften (kein Font-Upload). Exakt nur, wenn das Original eine Roblox-Schrift nutzt;
  sonst die ähnlichste. Mit eigener Grafik übernimmt die Hybrid-Stufe Texte, die nativ nicht reichen, als Bild.
- Gemalte Grafik bei fremden Bildern: Ersatzbilder im Stil, nicht 1:1. Mit eigener Grafik (`own_assets`) 1:1.
- Video-/JPEG-Kompression im Referenzbild begrenzt die messbare Treue.
- Responsive Verhalten lässt sich aus einem Bild nicht ablesen: Ergebnis ist für die Design-Auflösung exakt.
  Der Export legt alles ausser dem Hintergrund in eine Bühne in Designgrösse, die per `UIScale` mitskaliert
  (StyleQuery-Regeln `RefStage`, 5-%-Schritte). Auf Telefonen wird es entsprechend klein.
- Gemalte Flächen (Reiter, Pinselstriche, Texturen) als `slot` mit `slot_kind: decor` beschreiben, nicht als
  `panel`: sie bekommen ein eigenes Ersatzbild (Farbfeld + Korn) und Texte darauf werden gegen das Bild gemessen.

## Ab 0.4.0
- Vision-Hilfen (bei API-Zugang automatisch): Bild in der Grösse, die das Modell ohne Verkleinern sieht
  (Opus 5.5: bis 2576 px Kante / 4784 Bild-Token, 1920x1080 bleibt unverändert), Mark-Grid als zweites Bild,
  Werkzeug `zoom(x, y, w, h)` und Teilbereiche je oberster Gruppe (DCGen).
- Mehrrunden-Korrektur: `python -m ref2ui refine <bild> <ausgabe> [--rounds 3]`; ohne API `--prompt` und die
  Szene selbst korrigieren, dann `run <bild> --vision <szene>`. Eine Runde zählt nur, wenn die UI-Treue steigt.
- Schriften: `ROBLOX_FONTS_DIR` = Ordner mit den Roblox-Schriften (families/*.json), sonst gelten Google Fonts.
  font_hints darf je Rolle eine Liste von Familien sein. Marketplace-Serifen (Libre Baskerville, Lora, PT Serif,
  Playfair Display) laufen über ihre Asset-ID.
- report.md nennt Text- und Flächen-Treue getrennt; Befunde tragen eine Fehlerart (color, layout, alignment,
  component, image, text).

## Ab 0.5.0

- **Schriften**: Der Schriftvergleich prüft alle Schnitte der Roblox-Schriften (`ref2ui/roblox_fonts.json`, 41 eingebaute
  und 72 Creator-Store-Familien; neu erzeugen mit `python tools/build_roblox_fonts.py <roblox-fonts-ordner>`). Danach
  werden Grösse, Lage und Kontur je Text am Rendering nachgemessen. `TextSize` ist in Roblox die Zeilenhöhe, nicht die
  Geviertgrösse; der Renderer rechnet das je Schrift um.
- **Schärfe-Angleich**: Unscharfe Vorlagen (Video-Standbilder) werden an den Flächenkanten vermessen. Nur für den
  Vergleich werden die Renderings gleich unscharf gemacht. Im Bericht stehen beide Werte („UI roh“ und angeglichen).
- **Komponenten (nur eigene Grafik)**: Container, die mehrfach oder als eigener Baustein vorkommen, bekommen in der Szene
  `component` (z. B. `UnitCard`) und bei gleicher Form mit anderer Farbe `variant` (z. B. `mythic`). Die Stufe
  `python -m ref2ui components <bild> --vision <szene> --own-assets --out <ordner>` rechnet jede Ebene exakt aus dem
  Bild heraus (Farbe und Deckung), legt gleiche Instanzen zu einer Textur zusammen (Median, 9-Slice bei verschiedenen
  Grössen) und setzt die UI nur aus diesen Texturen wieder zusammen. Lies `components.png` (Bogen aller Texturen) und
  `components.json` (Treue je Komponente): Wird eine Komponente nicht geteilt, stimmt meist eine Box der Szene nicht
  oder es ist wirklich eine andere Variante. Korrigiere dann die Szene, nie die Messwerte.
  Reihenfolge der Person: zuerst muss diese Komponenten-Fassung 100 % erreichen, danach die native Fassung.
- **Komponenten neu zeichnen lassen (nur eigene Grafik)**: `python -m ref2ui component-sheets <lauf>` legt die
  herausgerechneten Texturen in fester Lage auf Blätter (1536x1024, Magenta) und schreibt `PROMPT.md`. Die Person
  lässt die Blätter selbst von einer Bild-KI neu zeichnen (nie eine Webseite fernsteuern). Danach
  `python -m ref2ui component-place <lauf> <bild.png> --sheet N`: zerschneiden, auf Grösse und Umriss des Originals
  bringen (die Deckung bleibt die gemessene), neu zusammensetzen und jede Textur einzeln gegen ihr Original messen.
  Was nicht passt, wird verworfen. Nenne der Person die Werte aus `components-gen-N.json` und zeige `components-gen-N.png`.
- **Szene für Komponenten** (zusätzliche Felder): `clip: true` an einer Gruppe, deren Kinder am Rand abgeschnitten
  werden (Scroll-Bereich; angeschnittene Karten mit voller Box angeben, auch über den Bildrand hinaus). `veil: down|up`
  an einem Slot `effect`, der als halbdurchsichtiger Schleier über anderen Bausteinen liegt (Ausblendung am Listenende):
  Deckung und Farbe werden gemessen, wenn dieselbe Komponente einmal frei und einmal darunter vorkommt, und die
  Bausteine darunter werden ohne den Schleier herausgerechnet. Gleiche Icons bekommen `component` und `variant`
  (z. B. `StatusIcon`, `check`): ihre Form ergibt sich aus dem, was über verschiedenen Untergründen gleich bleibt.
- **Saubere Komponenten**: Jeder Container besteht aus fester Form plus weichem Schein. Schein und Kantenreste liegen
  nicht im Baustein darunter (ein Fenster enthält keine Schatten seiner Karten). `masks/<Name>.png` zeigt, was von einer
  Textur in der Vorlage wirklich zu sehen war; der Rest ist verdeckt und nur ruhig gefüllt. Das kostet etwas gemessene
  Treue gegenüber Texturen mit eingebackenen Resten; nenne beide Sachverhalte ehrlich.
- **Funktionale Ebenen statt flacher Bilder** (`ref2ui/layers.py`, in `components` eingebaut): Ein Balken als ein Bild
  lässt sich nicht füllen. Viereckige Bausteine (Balken, Felder) werden darum aus der Textur gemessen und per Code neu
  gezeichnet: `Ground` und `Frame` als 9-Slice, `Fill` als eigener ImageLabel (9-Slice, UIGradient), dessen Breite dem
  Wert folgt (`Size.X.Scale = RuiValueBase + Wert * RuiValueSpan`), `Dots` als kleine Kachel (ScaleType Tile, UIGradient
  für Farbe und Deckung) in einem Schnitt-Frame. Der gemessene Wert steht in `RuiValue`. Übernommen wird nur, was
  gegen die herausgelöste Textur mindestens 97 % (weicher Vergleich) und 90 % (streng) erreicht; alles andere
  (Figuren, Karten, gemalte Flächen) bleibt ein herausgelöstes Bild. `components.json` nennt unter `layered` je
  Baustein beide Werte und ob er übernommen wurde. Nenne der Person die Zahl der übernommenen Bausteine.
- **Kontaktbögen**: `python -m ref2ui contact <lauf> --out <ordner>` legt Übersicht, Bausteine (Textur, sichtbare
  Stellen, Form) und alle übrigen Texturen beschriftet auf wenige Blätter. Zeig sie der Person bei jedem Schritt.
