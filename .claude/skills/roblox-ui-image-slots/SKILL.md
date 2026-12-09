---
name: roblox-ui-image-slots
description: Bild-Slots einer nachgebauten Roblox-UI füllen – Icons, Hintergründe, Kartenbilder, Dekor – rechtlich sauber (eigene Grafik 1:1, fremde nur im Stil), mit austauschbarem Bildgenerator und Upload zu Roblox inkl. Asset-IDs im Dokument. Verwenden bei Icons, Hintergrund, Bildern, Assets, Upload, rbxassetid oder Platzhaltern einer Roblox-UI.
---

# Bild-Slots: Icons, Hintergründe, Bilder

`image_to_roblox_ui` legt für jeden gemalten Bereich einen Slot an (`ImageLabel`, Attribut `RuiSlot`) und schreibt
`assets/slots.json` (Box, Art, Palette, Prompt, Schutzstatus, Methode). Fülle sie so – in dieser Reihenfolge:

## 1. Wem gehört die Grafik?
- **Der Person (eigenes Spiel, eigene Mockups):** `--own-assets` → Ausschnitt mit Alpha-Maske (GrabCut), 1:1.
- **Fremd (anderes Spiel, Video, Screenshot):** nie ausschneiden, nie vektorisieren, nie Figuren/Logos nachzeichnen.
  Ersatz im gleichen Stil (Schritte 2–4). `protected: true` in der Szene = bekannte Figur/Marke → nur eigenes Motiv.

## 2. Icons
- Standard: eigene Icon-Bibliothek `ref2ui/icons.py` (Stern, Schloss, Schwert, Tempo, Bogen, Kreuz, Münze, Schale,
  Flamme, Lupe, Filter, Rucksack, Haken, Flügel, Winkelpfeil links/rechts, Doppel-Winkelpfeil, Pfeil links/rechts,
  Dreieck auf/ab, Rautenpfeil auf/ab, Lautsprecher, Monitor, Rückkehr-Pfeil, Kreispfeil), Auswahl per Stichwort aus
  der Slot-Beschreibung (Richtung ausschreiben: „Winkelpfeil nach links“), Farbe aus dem Bild.
- Fehlt ein Motiv: Icon in `icons.py` ergänzen (eigene Form, Stichwörter in `KEYWORDS`) – nicht einmalig von Hand malen,
  damit jede Instanz dasselbe Ergebnis bekommt.
- Eigene Icons der Person: `assets_io.generate(slot, out, "file", pfad)`.

## 3. Hintergründe
- Standard: Farbfeld 32×18 aus dem Bild (nur Farbverlauf) + prozedurale Struktur mit festem Seed (`slots._background`):
  Sterne, wenn die Hintergrund-Beschreibung Weltraum/Sterne/Nebel nennt, sonst Korn und feine Kratzer (Stein, Leder,
  Metall), Stärke aus der Feinstruktur des Bildes. Erreicht im Inventar-Test ~98 % gleiche Pixel bei Nebel-Hintergründen.
- Detailreicher Ersatz: Generator mit Prompt aus `slots.json` (Beschreibung + Palette).

## 4. Generator (austauschbar)
- `assets_io.generate(slot, out, "openai")` – offizielle OpenAI-Bild-API (`OPENAI_API_KEY` oder `.env.local`, `OPENAI_IMAGE_MODEL`, Limit `OPENAI_MAX_USD`; Anleitung `docs/openai-bilder.md`).
  Nie die ChatGPT-Webseite per Browser steuern (verstösst gegen die Nutzungsbedingungen).
- Prompt immer aus `assets_io.prompt_for(slot)`: Beschreibung + Palette + fester Stil-Zusatz, keine Namen fremder Figuren.
- Danach `python -m ref2ui run …` ist nicht nötig: Datei liegt am Slot-Pfad, Vorschau zeigt sie sofort.

## 5. Hochladen und eintragen
- `assets_io.upload(pfad, name)` → `rbxassetid://…` (Open Cloud, `ROBLOX_API_KEY`, `ROBLOX_CREATOR_USER_ID`).
  Alternative: Studio-Upload (Roblox-Studio-MCP `upload_image`) in Place1.
- `assets_io.apply(out, {asset_id: uri, …})` schreibt die URIs in `ui.json`; die Vorschau bleibt erhalten.
- Grenzen: Roblox skaliert Bilder über 1024 px herunter; Moderation kann dauern – Status prüfen, bevor du „fertig“ sagst.
