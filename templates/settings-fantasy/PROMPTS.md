# Grafiken für das Einstellungsmenü

Fünf Bilder ersetzen die Farbfeld-Platzhalter. Jedes Bild unter dem genannten Pfad speichern (PNG), die Grösse
passt das Dokument selbst an. Keine Schrift, keine Logos, kein Motiv aus fremden Spielen.

Zwei Wege:
1. **Selbst in ChatGPT:** Prompt einfügen, Bild herunterladen, unter dem Pfad speichern.
2. **OpenAI-API** (kostet pro Bild, Einrichtung in `docs/openai-bilder.md`): `assets_io.generate(slot, ordner, "openai")`
   mit dem Slot aus `assets/slots.json`. Vorher `--dry-run` bzw. Kosten prüfen.

Gemeinsamer Stil (an jeden Prompt anhängen):
> Dark fantasy game UI asset, painterly but clean, charcoal black and warm grey stone, subtle gold accents,
> soft scratches and brush texture, no text, no letters, no logos, no characters.

## 1. Hintergrund — `assets/background.png` (1920×1086, deckend)
Dark charcoal stone wall texture filling the whole frame, fine diagonal scratches and chalk-like smudges,
soft blurred smoke in the center, slightly lighter middle and darker vignette edges, very low contrast so
UI text stays readable.

## 2. Aktiver Reiter — `assets/tab3.png` (250×96, Querformat)
Light silver-white cloudy marble slab, rectangular tab shape with a small V-shaped notch centered on the top
edge and on the bottom edge, slightly frayed painted edges, soft grey veins, transparent background outside
the shape.

## 3. Inaktive Reiter — `assets/tab1.png`, `assets/tab2.png`, `assets/tab4.png` (252×91)
Dark almost black stone tab with beveled corners, faint embossed diamond emblem on the right third,
very subtle warm grey highlights on the top edge, transparent background outside the shape.
(Ein Bild reicht, als drei Dateien speichern.)

## 4. Pinselband hinter dem Titel — `assets/header-band.png` (564×58)
Single horizontal dark charcoal brush stroke, dense on the left, fraying and fading out to the right,
dry-brush bristle marks, transparent background.
