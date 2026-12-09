# Referenz-Sammlung (lokal, nur Referenz)

Eine eigene Bibliothek aus Bildern, Texturen, Effekten und UI-Screens, die **du selbst von Hand**
herunterlädst (z. B. von ui-resources.com oder roclicks.gg). Die KI nutzt sie als Stil-Referenz und als
Testbilder für ref2ui. Sie liegt in `refs/sammlung/` und ist **gitignored**: nichts davon kommt ins Repo,
in Exporte oder ins Spiel.

## So gehts

1. Downloads nach `refs/sammlung/eingang/` legen, gerne in Unterordner nach Kategorie
   (`eingang/effekte/`, `eingang/hintergruende/`, `eingang/texturen/`, `eingang/ui-screens/` …).
2. Einlesen (gleiche Quelle für alle Dateien darf man gleich mitgeben):
   `python ai/rui.py sammlung einlesen --quelle https://ui-resources.com`
   Doppelte Dateien werden erkannt, WebP mit falscher Endung wird zu PNG.
3. Urheber und Lizenz nachtragen, sobald bekannt (steht meist auf der Karte bzw. Seite der Ressource):
   `python ai/rui.py sammlung setze <id> --urheber "<Name>" --quelle <URL> --lizenz "<z. B. CC0, unklar>" --tags sunburst,gold`
   Offene Einträge: `python ai/rui.py sammlung list --offen`
4. Credits erzeugen: `python ai/rui.py sammlung credits` schreibt `refs/sammlung/CREDITS.md`
   (mit `--out docs/CREDITS-referenzen.md`, wenn du die Liste veröffentlichen willst).
5. Testbild für ref2ui: `python ai/rui.py sammlung testbild <id>` (ohne `--own-assets`).
6. Vor einem Commit: `python ai/rui.py sammlung pruefen` meldet Verweise auf die Sammlung und Kopien
   ihrer Dateien im Repo.

## Regeln

- **Nur Referenz.** Nicht ausschneiden, nicht vektorisieren, nicht hochladen. Credits ersetzen keine Erlaubnis.
- **Ausnahme `--nutzung frei`**: nur, wenn die Lizenz die Nutzung in SwissUI-Studio ausdrücklich erlaubt
  (z. B. CC0, MIT, CC BY mit Nennung). Dafür ist eine Lizenzangabe Pflicht.
- **Kein automatisches Laden.** ui-resources.com verbietet in seinen Nutzungsbedingungen Scraping,
  Browser-Automation und Massen-Downloads ohne Erlaubnis; KIs laden dort nichts selbst.

## Beispiel: VFX-Texturpack von roclicks.gg

Die drei Zips (`vfx-texture-pack-1-sprites`, `-2-flipbooks`, `-3-beams-trails`) ohne Lizenzangabe so einlesen:
entpacken nach `refs/sammlung/eingang/vfx/`, dann

    python ai/rui.py sammlung einlesen --quelle https://roclicks.gg/assets --urheber "RoClicks-Sammlung (Urheber unbekannt)" --lizenz "keine Angabe"

Unterordner wie `Fire` oder `Smoke` werden zu Tags (`sammlung list --kategorie vfx --tag fire`).
Für das Repo eigene Effekte zeichnen: `python assets/tools/ui_fx.py` (Glow, Sonnenstrahlen, Funkeln, Ring,
Speedlines, Halbton, Schimmer).
