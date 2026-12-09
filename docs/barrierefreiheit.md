# Gamepad, Fernseher und Barrierefreiheit (Ausbaustufe 12)

Was der Validator und die Vorschau prüfen, und was eine Person (oder die KI anhand des Bildes) selbst prüfen muss.

## Automatisch

| Regel | Was |
|---|---|
| V17 | `gamepad.start` fehlt, ist nicht auswählbar oder liegt in einer Liste; `$keyHint` auf einer unpassenden Property oder mit unbekanntem `Enum.KeyCode` |
| W24 | Ein Knopf ist mit dem Steuerkreuz vom Start aus nicht erreichbar. Die automatische Auswahl von Roblox wird angenähert (nächstes Element in Richtung, seitlicher Versatz zählt doppelt); feste Wege mit `NextSelectionUp/Down/Left/Right` (Ref) haben Vorrang |
| W25 | Touch-Ziel kleiner als 44 px auf `phone` (844 × 390) |
| W26 | Text unter 24 px auf dem Fernseher (1920 × 1080 aus 2 bis 3 m, eigene Faustregel) |
| W27 | Text oder Knopf im äusseren Rand (5 % je Seite), den manche Fernseher abschneiden |

## Vorschau

- Gerät `tv`: 1920 × 1080 mit Gamepad (StyleQueries mit `PreferredInput: Gamepad` greifen, Tasten-Hinweise zeigen Gamepad-Knöpfe).
- `--pseudo`: alle Texte 40 % länger (Pseudo-Sprache) und `--text-scale 1.3`: grössere Schrift. Abgeschnittene Texte stehen im Log.
- `--vision protanopia|deuteranopia|tritanopia`: Filter für die drei häufigen Formen der Farbsehschwäche.

```text
python ai/rui.py render documents/shop.json --devices tv,phone --pseudo --text-scale 1.3
python ai/rui.py render documents/shop.json --devices desktop --vision deuteranopia
```

## Prüfliste neben der Vorschau (von Hand)

1. Wird eine Information nur über Farbe vermittelt (Seltenheit, Fehler, ausgewählt)? Dann zusätzlich Text, Symbol oder Form.
2. Sind im Filter `deuteranopia` und `protanopia` die Seltenheiten oder Zustände noch unterscheidbar?
3. Ist die ausgewählte Karte auch ohne Farbe erkennbar (Rand, Grösse, Häkchen)?
4. Hat jede Hauptaktion einen Tasten-Hinweis für Gamepad und Tastatur (`$keyHint`)?
5. Schliesst B bzw. Escape jedes Fenster (Navigator, Stufe 10)?
6. Ist die Startauswahl (`gamepad.start`) die wichtigste Aktion, nicht „Schliessen“?

## Startauswahl und Tasten-Hinweise

```json
"gamepad": { "start": "buy-btn" },
"properties": {
  "Image":   { "$keyHint": { "gamepad": "ButtonA" } },
  "Visible": { "$keyHint": { "gamepad": "ButtonA", "keyboard": "Return" } }
}
```

- Der Export setzt am Start-Element den Tag `RUI_SelectStart`. Der Navigator wählt es beim Öffnen einer `page` oder eines `modal` aus (nur, wenn zuletzt ein Gamepad benutzt wurde) und stellt beim Schliessen die vorige Auswahl wieder her.
- `$keyHint` auf `Image`: das Roblox-Symbol des Knopfs (`UserInputService:GetImageForKeyCode`), auf `Text`: die Taste der Tastatur, auf `Visible`: true, wenn es für das zuletzt benutzte Gerät einen Hinweis gibt (Touch: nie). Wechselt das Gerät, wechselt der Hinweis.

Offen: Messreihe in Studio, wie gut die Vorhersage der Gamepad-Auswahl stimmt; Shop und Inventar mit emuliertem Gamepad durchspielen.
