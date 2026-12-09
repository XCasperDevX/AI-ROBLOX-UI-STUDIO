# Vorlage: Einstellungsmenü „Dark Fantasy“

Showcase-Vorlage für ein Einstellungsmenü im dunklen Fantasy-Stil: Titel mit Initiale, vier Reiter,
Abschnitte „Audio Volumes“ und „Graphics“, Auswahl mit Pfeilen, Schieberegler, Aufklappliste, Schalter,
Scrollleiste und Fusszeile („Return Back“, „Reset to Default“).

Nachgebaut mit `python -m ref2ui run` aus einer Stil-Referenz aus dem Internet (fremdes Design). Übernommen
sind nur Layout, Farben und Masse, die das Werkzeug gemessen hat. Alle Bilder sind eigene Ersatzbilder
(Icon-Bibliothek, Farbfeld mit Korn). Das Referenzbild liegt nicht im Repo.

## Dateien

- `settings-fantasy.json`: Roblox-UI-Dokument (Schema v2), 1920×1086 als Designgrösse.
- `assets/`: Ersatzbilder (Hintergrund, Reiter, Pinselband, Icons, gebackener Glow) und `slots.json`
  (Box, Art, Palette und Beschreibung je Bild-Slot, Grundlage für Bildgeneratoren).
- `PROMPTS.md`: Prompts für bessere Reiter-, Pinsel- und Hintergrund-Grafiken (OpenAI-API oder selbst in ChatGPT).

## Benutzen

```
python ai/rui.py render templates/settings-fantasy/settings-fantasy.json --devices desktop,tablet,phone
python ai/rui.py export templates/settings-fantasy/settings-fantasy.json --format react-luau
```

Für ein eigenes Spiel den ganzen Ordner kopieren (das Dokument verweist relativ auf `assets/`).

## Treue (Qualitäts-Gate bestanden)

| Bereich | gleiche Pixel (dE < 8) |
|---|---|
| UI gewertet (Export, gebackene Titel) | 93.3 % |
| davon Texte | 66.4 % |
| davon Flächen ohne Text | 97.3 % |
| Inhaltspanel | 94.1 % |
| Fusszeile | 90.4 % |
| Reiter (Texte und Ränder, Texturen sind Bild-Slots) | 83.1 % |
| Bild-Slots mit Ersatzbildern | 72.2 % |
| Gesamtbild (Export) | 95.2 % |

Was das Auge sieht (ref2ui 0.4, je Element-Art, Wert 1 = gleich): Trennlinien 0.89, Regler 0.91, Flächen 0.83,
Texte 0.67, Bild-Slots 0.61. Trennlinien und Regler sind als gemessener Querschnitt aus 1-px-Streifen gebaut,
Flächen mit fehlender Maserung bekommen eine kachelbare Korn-Textur (`assets/grain.png`).

Geometrie: Median 1.0 px. Titel und Abschnitts-Überschriften sind als Bild gebacken (`assets/text-*.png`, EB Garamond 700/800
und Cinzel 800 für die Initiale, SIL OFL, mit gemessenem senkrechtem Farbverlauf). Schriften der übrigen Texte: Zeilen Merriweather Bold,
Reiter und Fusszeile Roboto Condensed Bold Italic, Aufklappliste Arimo Bold.

## Grenzen

- Die Schrift der Referenz ist EB Garamond. Die gibt es in Roblox nicht (auch nicht im Creator Marketplace), eigene
  Schriften lassen sich nicht hochladen. Deshalb sind nur die Überschriften Bilder (nicht übersetzbar, Änderung = neu backen
  mit `bake_font` in der Szene); die Zeilentexte bleiben echte TextLabels und deckeln die Text-Treue bei etwa 67 %.
- Steinhintergrund und aktiver Reiter stammen aus ChatGPT (Person, 2026-12-09); der Hintergrund ist im Farbverlauf
  an die Messung angeglichen (Gesamtbild weiterhin 94.1 %). Icons aus einem ChatGPT-Sheet der Person, freigestellt (`assets/icons-source/`). Pinselband, Goldlinien im Kopf und inaktive Reiter aus dem ChatGPT-Spritesheet `sheets/sheet-kopf-reiter.png`
  (zerschnitten mit `assets/tools/cut_sheet.py`, Band und Reiter im Ton an die Messung angeglichen). Die Goldlinien senken
  das Gesamtbild um 0.2 Punkte (dünne Linien, 1 px Versatz zählt voll), sehen dem Original aber deutlich ähnlicher.
  Weitere Grafiken: `SPRITESHEET-PROMPTS.md`.
- Die Bühne skaliert per `UIScale` in 5-%-Schritten (StyleQuery-Regeln `RefStage`). Auf Telefonen (quer, bis
  1000×500) greift die Abfrage `Phone`: Zoom 0.75, Reiter oben, Inhalt als ScrollingFrame, Kopf, Fusszeile,
  Seitenknöpfe und offene Auswahllisten ausgeblendet. Nach einem Neuaufbau aus ref2ui wieder einfügen mit
  `python templates/settings-fantasy/tools/phone_layout.py templates/settings-fantasy/settings-fantasy.json`.
  Hochformat ist nicht vorgesehen.
