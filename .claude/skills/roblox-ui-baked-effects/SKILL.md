---
name: roblox-ui-baked-effects
description: Glows, weiche Schatten, Leuchtkanten und Unschärfe in Roblox-UIs exakt nachbilden, obwohl Roblox-UI keinen Weichzeichner hat – Effekte aus dem Bild messen und als 9-Slice-Sprite backen oder nativ per UIShadow. Verwenden bei Glow, Schein, Halo, Schatten, Blur, Milchglas, Neon in einer Roblox-UI.
---

# Glow, Schatten, Unschärfe

Roblox-UI rechnet keine Unschärfe. Deshalb: **messen, backen, als Bild hinter das Element legen.**
Implementiert in `ref2ui/effects.py`, läuft automatisch in `image_to_roblox_ui`.

## Messen (automatisch)
- Ring um jede Fläche, Abstand 1–48 px, andere Elemente ausgenommen. Mittelwert je Abstand minus Hintergrund weiter aussen.
- Überschuss heller = Glow, dunkler = Schatten. Abklingen als Gauss: Sigma per Least-Squares über ln(Überschuss).
- Farbe = Hintergrund + Überschuss bis an den Farbraumrand; Alpha am Rand daraus.

## Nachbauen
1. **Gebackenes Sprite (Standard):** abgerundetes Rechteck (Eckradius der Fläche) + Gauss-Halo als PNG mit Alpha,
   `ScaleType = Slice`, `SliceCenter` = Kernbereich. Skaliert verlustfrei, sieht in Roblox exakt wie im Browser aus.
   Liegt als `ImageLabel` hinter der Fläche (ZIndex tiefer). Datei `assets/fx-<id>.png`.
2. **UIShadow (nativ, seit 2026 Full Release):** für kleine Radien möglich (`BlurRadius`, `Color`, `Transparency`,
   `Spread`). Erst verwenden, wenn die Unschärfe gegen Studio kalibriert ist (Browser zeigt sie als CSS-Schatten an).
3. **Text-Glow:** `UIStroke` (Contextual) mit Transparenz + zweiter, breiterer Stroke-Ebene, oder Text-Sprite backen.
4. **Milchglas/Blur hinter Panels:** Hintergrund vorab weich backen (Farbfeld in `slots.py`) und das Panel halbtransparent
   mit `UIGradient`; echtes Live-Blur gibt es nicht (UIBlur ist unveröffentlicht, siehe `api-registry/feature-status.json`).
4. **Bewegte Glows:** Sprite mit `TweenService` (ImageTransparency, Size) pulsieren lassen; Partikel per `ParticleEmitter2D` (Beta).

## Hochladen
Sprites sind eigene Grafik aus Messwerten – frei verwendbar. Upload über `ref2ui/assets_io.py` (Open Cloud) oder
Studio-Upload; danach `assets_io.apply(out, {"fx-…": "rbxassetid://…"})`.
