# Bilder mit der OpenAI-API erzeugen

SwissUI-Studio kann Icons, Rahmen und Hintergründe über die **offizielle OpenAI-Bild-API** erzeugen.
Die ChatGPT-Webseite wird nie ferngesteuert (das verbieten die Nutzungsbedingungen von OpenAI).

**Wichtig:** ChatGPT Plus enthält **kein** API-Guthaben. Die API ist ein eigenes Konto mit
Vorauszahlung und wird pro Bild abgerechnet.

## Einmal einrichten (ca. 5 Minuten)

1. Auf <https://platform.openai.com> mit dem gleichen OpenAI-Konto anmelden wie bei ChatGPT (oder neu registrieren).
2. **Guthaben aufladen:** Einstellungen → *Billing* → *Add to credit balance*, z. B. 5 oder 10 USD.
   *Auto recharge* ausgeschaltet lassen, dann kann nie mehr abgebucht werden als aufgeladen.
3. **Organisation verifizieren**, falls OpenAI danach fragt (für die Bildmodelle teils nötig):
   Einstellungen → *Organization* → *General* → *Verify Organization*.
4. **Schlüssel erstellen:** Einstellungen → *API keys* → *Create new secret key*,
   Name z. B. `swissui-studio`, Projekt *Default*. Den Schlüssel (`sk-...`) sofort kopieren,
   OpenAI zeigt ihn nur einmal.
5. **Schlüssel eintragen**, im Ordner des Repos:

   ```
   python assets/tools/generate.py --set-key
   ```

   Schlüssel einfügen (die Eingabe bleibt unsichtbar), Enter. Er landet in `.env.local`
   im Repo-Ordner, nur auf diesem Rechner. Die Datei steht in `.gitignore` und wird nie eingecheckt.
   Alternativ geht auch die Umgebungsvariable `OPENAI_API_KEY`.

Den Schlüssel nie in Chats, Issues oder Dateien im Repo einfügen. Wenn er doch einmal irgendwo
gelandet ist: auf platform.openai.com löschen und einen neuen erstellen.

## Benutzen

```
python assets/tools/generate.py --dry-run                 # was würde erzeugt, was kostet es höchstens
python assets/tools/generate.py --only icon-atk           # ein Bild
python assets/tools/generate.py --postprocess             # alle fehlenden Bilder, danach gleich aufbereiten
python assets/tools/generate.py --force --only icon-atk --quality medium
```

- Prompts kommen aus `assets/manifest.json`, Rohbilder landen in `assets/raw/<id>.png`,
  daneben `<id>.json` mit Modell, Tokens und Kosten (nie mit Schlüssel).
- **Stilvorlagen:** vorhandene Rohbilder derselben Art (z. B. deine ChatGPT-Icons) gehen als
  Referenzbilder mit, damit neue Bilder gleich aussehen. `--refs 0` schaltet das aus,
  `"refs": ["icon-spd", ...]` im Manifest wählt sie gezielt.
- **Kostenlimit:** Standard 2 USD pro Lauf (`--max-usd 5` ändert es). Vor jedem Bild wird
  vorsichtig geschätzt; reicht das Limit nicht, stoppt der Lauf, bevor etwas bezahlt wird.
  Danach zählt der echte Preis aus der Antwort der API.
- Schon vorhandene Rohbilder werden übersprungen, ein zweiter Lauf bezahlt nichts doppelt.
- Andere Wege: `--backend local` nutzt einen selbst installierten Bildgenerator auf dem eigenen PC (siehe `image-server/README.md`); `--backend manual` listet, welche Bilder fehlen; die Prompts zum Einfügen in ChatGPT
  stehen in `assets/PROMPTS.md`.

## Modell und Preise (Stand Dezember 2026)

Standard ist `gpt-image-2.5-sunburst` (aus dem Manifest): genau, mit offiziell unterstütztem
transparentem Hintergrund. `gpt-image-2.6-sunburst` ist neuer; ausprobieren mit `--model gpt-image-2.6-sunburst`.
`gpt-image-1` ist seit 23.10.2026 abgeschaltet.

OpenAI rechnet nach Tokens ab (2.6: Bild-Ausgabe 30 USD, Bild-Eingabe 8 USD, Text 5 USD pro 1 Mio. Tokens).
Ein Icon 1024×1024 kostet je nach Qualität grob 0.03 bis 0.10 USD, mit Stilvorlagen etwas mehr;
das ganze Manifest (22 Bilder, hohe Qualität) liegt bei etwa 1 bis 3 USD. Die Sätze stehen in
`assets/tools/openai_prices.json` und lassen sich dort nachführen.

## In ref2ui

`ref2ui/assets_io.py` (Bild-Slots) nutzt denselben Baustein: Schlüssel wie oben,
Modell über `OPENAI_IMAGE_MODEL`, Limit über `OPENAI_MAX_USD` (Standard 1 USD pro Aufruf).
