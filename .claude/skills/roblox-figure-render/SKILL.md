---
name: roblox-figure-render
description: Figuren und Charakter-Porträts aus einer Referenz-UI als echte Roblox-Avatare nachbilden – R15-Rig in Studio im ViewportFrame mit passender Pose, Kamera, Licht und Bildausschnitt, oder als gebackenes Bild. Verwenden bei Figuren, Charakteren, Avataren, Porträts, 3D-Vorschau, Showcase oder Kartenbildern in einer Roblox-UI.
---

# Figuren als Roblox-Avatar

`image_to_roblox_ui` markiert Figuren-Slots (`slot_kind: figure` = Ganzkörper, `portrait` = Brustbild auf Karten).
Im Dokument liegt darin ein `ViewportFrame` (`RuiFigure`, `RuiCameraFov`) über einem Ersatzbild.

## Ablauf (nur Testplace Place1)
1. `ui.json` mit `e2e/studio/importer.luau` importieren.
2. `ref2ui/studio/figure.luau` als ModuleScript einsetzen, dann
   `Figure.fillAll(gui, { userId = <eigene UserId> })` oder mit `HumanoidDescription` (eigene Kleidung/Accessoires
   oder frei verfügbare Katalog-Teile). Bildausschnitt: `figure` → Ganzkörper, `portrait` → Brustbild.
3. Pose und Blickwinkel aus der Slot-Beschreibung übernehmen (`yaw`; Arme/Kopf über `Motor6D`-Transform oder eine
   eigene Animation). Licht über `ViewportFrame.Ambient`, `LightColor`, `LightDirection`.
4. Abgleich: Studio-Screenshot in Designgrösse, Slot-Bereich gegen das Referenzbild per `ref2ui/score.py`
   (Silhouette/Ausschnitt), Kamera-Abstand und FOV nachstellen, bis Kopfhöhe und Breite passen.
5. Optional backen: Studio-Screenshot des Slots freistellen und als Bild hochladen (spart Laufzeit bei vielen Karten).
   Blender nur, wenn Rim-Light/Glow nötig ist, das Roblox im ViewportFrame nicht kann.

## Regeln
- Fremde, bekannte Figuren (Anime, Marken, Figuren aus anderen Spielen) **nicht** originalgetreu nachbauen:
  nur Pose, Bildausschnitt, Licht und Look übernehmen, Aussehen aus den Avataren der Person.
- Eigene Figuren der Person dürfen 1:1 nachgebaut werden.
- ViewportFrame-Inhalte sieht der Browser-Renderer nicht; die Vorschau zeigt das Ersatzbild.
