# ChatGPT-Prompts für die Inventar-Grafiken

So gehts (mit deinem Plus-Konto, ohne API-Kosten):

1. In ChatGPT einen neuen Chat öffnen und **Nachricht 0** einfügen. Sie legt den Stil für alle Bilder fest.
2. Danach die Prompts **einzeln** nacheinander im selben Chat schicken. Ein Bild pro Nachricht gibt die saubersten Ergebnisse.
3. Jedes Bild herunterladen und genau unter dem angegebenen Dateinamen speichern in:
   `C:\Users\Studi\Documents\roblox-core\AI ROBLOX UI\assets-raw\`
4. Hat ein Icon doch einen Hintergrund oder ein Schachbrettmuster, schreib in ChatGPT: *"Same image, but with a truly transparent background (PNG alpha), no checkerboard."* Notfalls stelle ich es beim Nachbearbeiten frei.
5. Gib mir Bescheid, ich hole die Dateien, stelle frei, schneide zu, mache 256/512 px und die 9-Slice-Werte.

Verläufe brauchen wir nicht als Bild, die macht Roblox mit UIGradient. Der weiche Glow-Sprite entsteht im Skript.

## Nachricht 0 (Stil festlegen)

```
I'm making original game UI assets for my Roblox inventory menu. Over the next messages I'll ask for one image at a time. Keep one consistent art style across all of them. Always output a square 1024x1024 PNG with a fully transparent background (real alpha, no checkerboard, no backdrop), unless I say otherwise. Never add text, letters, numbers or watermarks. Reply only with the image.

Icon style: Single game UI icon for a vibrant anime-style Roblox inventory menu. Chunky, bold silhouette that reads clearly at 32 px. Clean vector-like cel shading: off-white main fill (#F4EEFF) with soft lavender shading (#B9A6E8) and one small crisp highlight, thick even dark-purple outline (#2A1050), subtle drop shadow baked into the outline only. Centered, front view, fills about 80 percent of the canvas, generous even padding. Fully transparent background, no backdrop shape, no circle or badge behind the icon, no text, no letters, no numbers, no watermark.

Rarity emblem style: Single rarity emblem for a Roblox game inventory. Faceted gemstone-crest shape, glossy, bold dark outline (#1A0B33), cel shaded with a bright rim light and a small sparkle. Centered, front view, fills about 80 percent of the canvas. Fully transparent background, no text, no letters, no numbers, no watermark.

Card frame style: Game UI card frame border for an inventory slot, front view, perfectly symmetric left-right and top-bottom. Rounded rectangle border about 7 percent of the width thick, polished beveled edge with inner and outer glow, small ornamental accents only in the four corners, straight plain edges between the corners. The entire inside of the frame is fully transparent and empty. Fully transparent background outside the frame. No text, no characters, no watermark.
```

## Icons

**icon-atk.png**

```
Next icon in the icon style: a short broadsword pointing diagonally up-right, symbol for attack power.
```

**icon-spd.png**

```
Next icon in the icon style: a winged arrow with three speed streaks behind it, symbol for speed.
```

**icon-rng.png**

```
Next icon in the icon style: a crosshair target reticle with four ticks and an outer ring, symbol for attack range.
```

**icon-unequip.png**

```
Next icon in the icon style: a sword with a round minus badge in the lower right corner, symbol for unequip.
```

**icon-sell.png**

```
Next icon in the icon style: a small stack of three round coins with a curved arrow going out to the right, symbol for selling.
```

**icon-feed.png**

```
Next icon in the icon style: a glossy apple with a single leaf and a tiny sparkle, symbol for feeding a pet to level up.
```

**icon-view.png**

```
Next icon in the icon style: a wide open stylized eye, symbol for viewing details.
```

**icon-search.png**

```
Next icon in the icon style: a magnifying glass tilted to the lower right, symbol for search.
```

**icon-close.png**

```
Next icon in the icon style: a bold thick X made of two rounded bars, symbol for close.
```

**icon-capacity.png**

```
Next icon in the icon style: a rounded adventurer backpack with one front pocket and a buckle, symbol for inventory capacity.
```

**icon-currency.png**

```
Next icon in the icon style: a round gold coin with a raised four-pointed star stamped in the middle, shiny gold (#FFC83D) fill with orange shading (#E07B12) instead of the off-white fill, symbol for in-game currency.
```

## Seltenheits-Symbole

**rarity-common.png**

```
Next: a rarity emblem in the rarity emblem style: simple round-cut gem, grey (#9CA3AF) with light silver (#E5E7EB) highlights, one facet ring, the plainest of the set.
```

**rarity-rare.png**

```
Next: a rarity emblem in the rarity emblem style: shield-shaped crest with a sapphire gem, blue (#2563EB) with light blue (#93C5FD) highlights, two small side points.
```

**rarity-epic.png**

```
Next: a rarity emblem in the rarity emblem style: diamond-shaped amethyst crest, purple (#7E22CE) with lilac (#D8B4FE) highlights, small wings on both sides.
```

**rarity-legendary.png**

```
Next: a rarity emblem in the rarity emblem style: crowned gold crest with an orange topaz gem, orange (#EA580C) and gold (#FDE68A) highlights, three crown points and radiant spikes.
```

**rarity-secret.png**

```
Next: a rarity emblem in the rarity emblem style: dark ruby crest with a glowing red eye-shaped gem, crimson (#B91C1C) with pink-red (#FCA5A5) highlights, sharp horned silhouette, mysterious.
```

## Rahmen für Seltenheitskarten (9-Slice)

**frame-common.png**

```
Next: a card frame in the card frame style, grey and silver colors (#6B7280 border, #D1D5DB edge highlight), very subtle glow. Square, the inside must be completely transparent.
```

**frame-rare.png**

```
Next: a card frame in the card frame style, blue colors (#2563EB border, #93C5FD edge highlight), soft blue glow. Square, the inside must be completely transparent.
```

**frame-epic.png**

```
Next: a card frame in the card frame style, purple colors (#7E22CE border, #D8B4FE edge highlight), soft violet glow. Square, the inside must be completely transparent.
```

**frame-legendary.png**

```
Next: a card frame in the card frame style, orange and gold colors (#EA580C border, #FDE68A edge highlight), warm golden glow. Square, the inside must be completely transparent.
```

**frame-secret.png**

```
Next: a card frame in the card frame style, deep red colors (#B91C1C border, #FCA5A5 edge highlight), intense red glow. Square, the inside must be completely transparent.
```

## Galaxy-Hintergrund

**bg-galaxy.png**

```
Now a different kind of image, not an icon: a wide 16:9 landscape image, as large as possible, opaque (no transparency). Wide game menu backdrop: deep space galaxy nebula in magenta, violet and indigo, soft glowing star dust, a few bright twinkling stars, a luminous haze band across the lower third, dreamy and vibrant like an anime gacha game lobby. Slightly darker towards the left and right edges so UI panels stay readable. No planets in the center, no characters, no text, no logos, no UI elements.
```
