# Spritesheets für das Einstellungsmenü (ChatGPT)

Zwei Sheets decken alle restlichen Grafiken ab. Die Icons sind schon fertig.

**So gehst du vor**
1. In ChatGPT ein neues Bild anfangen und **nur** das Referenzbild `sheets/<name>.ref.png` hochladen (nicht die Legende).
2. Den Prompt unten einfügen. Format: Querformat 1536×1024.
3. Das Ergebnis als `<name>.png` in diesen Ordner speichern (`sheet-kopf-reiter.png`, `sheet-zeilen-regler.png`) und mir schicken.
4. Ich zerschneide es mit `assets/tools/cut_sheet.py` und baue die Teile ein.

Die Datei `<name>.legende.png` ist nur für dich: Sie zeigt, welches Teil wo liegt.
Passt ein einzelnes Teil nicht, reicht es, ChatGPT im gleichen Chat um eine korrigierte Version des ganzen Sheets zu bitten
("redo only item 4, keep everything else identical").

**Wichtig für das Zerschneiden:** Die Teile dürfen sich nicht berühren, und der Hintergrund muss transparent sein
(geht das nicht, eine einzige flache Farbe, am besten Magenta #FF00FF). Kein Schatten auf den Hintergrund.

---

## Sheet 1: `sheet-kopf-reiter` (Kopfbereich und Reiter)

Referenz: `sheets/sheet-kopf-reiter.ref.png`

```
Create a game UI sprite sheet, landscape 1536x1024, for a dark fantasy settings menu.
The attached image is a layout reference: every grey or dark placeholder shape marks the exact position, size and
outline of one asset. Replace each placeholder with a finished, hand-painted version in the same place and at the
same size. Keep all 8 assets clearly separated with empty space between them; nothing may touch or overlap.
Fully transparent background (if not possible: one flat pure magenta #FF00FF background, no gradient, no shadow on it).
No text, no letters, no numbers, no logos, no characters, no frame around the sheet.

Style: painterly but clean, charcoal black and warm grey stone, worn antique gold accents (#E7B37B), soft scratches,
dry-brush texture, subtle and low contrast so white text stays readable on top.

Assets, top to bottom, left to right:
1. Wide horizontal charcoal brush stroke: dense and solid on the left, fraying into dry bristle streaks to the right.
2. Long thin antique-gold decorative line, slightly hand-drawn, softly fading out at both ends.
3. Short thin antique-gold line, same style, fading at both ends.
4. Inactive menu tab: dark almost black stone slab with beveled top corners, faint embossed diamond outline in the
   right third, very subtle warm highlight along the top edge.
5. Active menu tab: light silver-white cloudy marble slab, small V-notch centered in the top edge and in the bottom
   edge, slightly frayed painted edges, soft grey veins.
6. Round button plate: dark charcoal disc with a thin worn metal rim, empty center.
7. Thin decorative ring, faded and partly broken on the left side, muted warm grey.
8. Very soft warm golden light glow, wide horizontal oval, almost transparent at the edges.
```

## Sheet 2: `sheet-zeilen-regler` (Zeilen, Regler, Dropdown, Fussleiste)

Referenz: `sheets/sheet-zeilen-regler.ref.png`

```
Create a game UI sprite sheet, landscape 1536x1024, for a dark fantasy settings menu.
The attached image is a layout reference: every placeholder shape marks the exact position, size and outline of one
asset. Replace each placeholder with a finished, hand-painted version in the same place and at the same size.
Keep all 13 assets clearly separated with empty space between them; nothing may touch or overlap.
Fully transparent background (if not possible: one flat pure magenta #FF00FF background, no gradient, no shadow on it).
No text, no letters, no numbers, no logos, no icons, no characters, no frame around the sheet.

Style: painterly but clean, charcoal black and warm grey stone, worn antique gold accents (#E7B37B), soft scratches,
subtle and low contrast. Panels and plates must have even edges and a plain, calm middle, so they can be stretched
as 9-slice images (decoration only near the edges, never in the center).

Assets:
1. Long settings row plate: dark charcoal, very slightly lighter than black, faint stone texture, thin darker edge.
2. Selected settings row: same plate with a thin antique-gold border and a soft warm golden glow just outside it.
3. Thin antique-gold underline, strong on the left, fading out to the right.
4. Empty slider track: recessed dark grey bar with a thin dark inner edge.
5. Slider fill: warm antique-gold bar with a subtle metallic sheen, same height as the track.
6. Small slider box: dark grey recessed box with a small off-white square handle at the left.
7. Dropdown field: very dark flat box with a thin muted border, empty (no arrow).
8. Dropdown list entry: very dark flat strip, slightly lighter than the field, no border.
9. Large content panel: almost black, very subtle stone texture, thin muted edge, calm center.
10. Footer button plate: dark charcoal plate, soft worn edges.
11. Footer bar: long near-black strip with a thin warm grey line along its top edge.
12. Vertical scrollbar track: thin muted grey line (only the line, no arrows).
13. Scrollbar handle: narrow vertical pill, muted warm grey, slight metal sheen.
```

---

## Was wohin kommt

| Teil | Wird zu |
|---|---|
| header-band | Pinselband hinter "Settings" |
| gold-line-long, gold-line-short | Goldlinien im Kopfbereich |
| tab-inactive | Reiter 1, 2, 4 |
| tab-active | Reiter 3 (Alternative zum bisherigen Marmor) |
| button-round | Knöpfe X, », ← |
| ring-ornament, title-glow | Zierring und Schein hinter dem Titel |
| row-plate, row-plate-active | Zeilen, ausgewählte Zeile (9-Slice) |
| section-underline | Linie unter "Audio Volumes" und "Graphics" |
| slider-track, slider-fill, mini-slider | Regler |
| dropdown-field, dropdown-option | Dropdown |
| panel | Inhaltsfläche (9-Slice) |
| footer-button, footer-bar | Fussleiste |
| scrollbar-track, scrollbar-thumb | Bildlaufleiste |

Ich übernehme ein Sprite nur dort, wo es die Treue zum Original nicht verschlechtert. Wo die native Fläche
(UIStroke, UIGradient) besser abschneidet, bleibt sie, und ich sage dir das.
