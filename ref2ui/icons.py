"""Eigene Icon-Bibliothek: einfache Vektor-Formen, eingefärbt mit der im Bild gemessenen Palette.

Auswahl per Stichwort aus der Slot-Beschreibung (deterministisch). Die Formen sind eigene
Zeichnungen in neutralem Game-Stil, keine Kopie der Icons im Referenzbild. Für die eigenen
Icons der Person gibt es den Ausschnitt-Modus (own_assets) in slots.py.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from .imageops import rgb_of

S = 8  # Supersampling

KEYWORDS = [
    # Richtungs- und Bedien-Icons zuerst (spezifischer als die allgemeinen Stichworte unten)
    ("return", ("rückkehr", "return", "zurück-pfeil", "u-pfeil")),
    ("refresh", ("kreispfeil", "zurücksetzen", "reset", "refresh", "neu laden")),
    ("diamond-up", ("rautenpfeil nach oben",)),
    ("diamond-down", ("rautenpfeil nach unten",)),
    ("dchev-right", ("doppel-winkelpfeil nach rechts", "doppelpfeil nach rechts", "doppel-chevron")),
    ("dchev-left", ("doppel-winkelpfeil nach links", "doppelpfeil nach links")),
    ("chev-left", ("winkelpfeil nach links", "chevron nach links", "chevron links")),
    ("chev-right", ("winkelpfeil nach rechts", "chevron nach rechts", "chevron rechts")),
    ("tri-down", ("dreieck nach unten", "aufklapp")),
    ("tri-up", ("dreieck nach oben",)),
    ("arrow-left", ("pfeil nach links",)),
    ("arrow-right", ("pfeil nach rechts",)),
    ("speaker", ("lautsprecher", "speaker")),
    ("monitor", ("monitor", "bildschirm")),
    ("cross", (" x ", " x,", "weisses x", "schliessen")),
    ("star4", ("stern", "star", "funkel", "spark")),
    ("lock", ("schloss", "lock")),
    ("sword", ("atk", "schwert", "sword", "angriff")),
    ("speed", ("spd", "speed", "pfeil", "schnell")),
    ("bow", ("rng", "bogen", "bow", "reichweite")),
    ("cross", ("unequip", "kreuz", "cross")),
    ("coin", ("yen", "münz", "coin", "geld", "sell", "¥")),
    ("bowl", ("feed", "futter", "schale")),
    ("flame", ("view", "flamme", "feuer", "flame")),
    ("search", ("lupe", "search", "such")),
    ("filter", ("filter", "trichter")),
    ("backpack", ("rucksack", "backpack", "capacity")),
    ("check", ("haken", "check", "ausgerüstet")),
    ("wings", ("flügel", "emblem", "wing")),
]


def pick(description: str) -> str:
    d = " " + description.lower().replace(",", " ,") + " "
    for name, kws in KEYWORDS:
        if any(k in d for k in kws):
            return name
    return "dot"


def _rgba(hexs, a=255):
    return tuple(int(c * 255) for c in rgb_of(hexs)) + (a,)


def _darker(hexs, f=0.45):
    r = rgb_of(hexs) * f
    return tuple(int(c * 255) for c in r) + (255,)


def draw(name, w, h, color, outline, stroke=None):
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    W, H = w * S, h * S
    cx, cy, r = W / 2, H / 2, min(W, H) / 2 * 0.9
    lw = max(S, int(min(W, H) * 0.08)) if not stroke else max(S, int(round(stroke * S)))
    if name == "star4":
        pts = []
        for i in range(8):
            ang = -math.pi / 2 + i * math.pi / 4
            rr = r if i % 2 == 0 else r * 0.32
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(pts, fill=color, outline=outline)
    elif name == "lock":
        bw, bh = r * 1.5, r * 1.1
        d.arc([cx - r * 0.5, cy - r * 1.0, cx + r * 0.5, cy + r * 0.1], 180, 360, fill=outline, width=lw * 2)
        d.rounded_rectangle([cx - bw / 2, cy - r * 0.2, cx + bw / 2, cy - r * 0.2 + bh], radius=r * 0.2, fill=color, outline=outline, width=lw // 2)
        d.ellipse([cx - r * 0.12, cy + r * 0.2, cx + r * 0.12, cy + r * 0.44], fill=outline)
    elif name == "sword":
        d.line([(cx - r * 0.7, cy + r * 0.7), (cx + r * 0.75, cy - r * 0.75)], fill=color, width=lw * 2)
        d.line([(cx - r * 0.75, cy + r * 0.15), (cx - r * 0.15, cy + r * 0.75)], fill=color, width=lw * 2)
    elif name == "speed":
        for k, dy in enumerate((-0.45, 0, 0.45)):
            y = cy + dy * r
            d.line([(cx - r * (0.9 - 0.2 * abs(dy)), y), (cx + r * 0.3, y)], fill=color, width=lw)
        d.polygon([(cx + r * 0.2, cy - r * 0.6), (cx + r * 0.95, cy), (cx + r * 0.2, cy + r * 0.6)], fill=color)
    elif name == "bow":
        d.arc([cx - r, cy - r, cx + r, cy + r], 135, 315, fill=color, width=lw)
        d.line([(cx - r * 0.7, cy + r * 0.7), (cx + r * 0.7, cy - r * 0.7)], fill=color, width=max(S, lw // 2))
        d.line([(cx - r * 0.8, cy - r * 0.2), (cx + r * 0.8, cy + r * 0.2)], fill=color, width=max(S, lw // 2))
    elif name == "cross":
        for a, b in (((-1, -1), (1, 1)), ((-1, 1), (1, -1))):
            d.line([(cx + a[0] * r * 0.75, cy + a[1] * r * 0.75), (cx + b[0] * r * 0.75, cy + b[1] * r * 0.75)], fill=color, width=lw)
    elif name == "coin":
        d.line([(cx - r * 0.6, cy - r * 0.8), (cx, cy)], fill=color, width=lw)
        d.line([(cx + r * 0.6, cy - r * 0.8), (cx, cy)], fill=color, width=lw)
        d.line([(cx, cy), (cx, cy + r * 0.85)], fill=color, width=lw)
        for dy in (0.05, 0.35):
            d.line([(cx - r * 0.45, cy + dy * r), (cx + r * 0.45, cy + dy * r)], fill=color, width=max(S, lw * 2 // 3))
    elif name == "bowl":
        d.pieslice([cx - r * 0.85, cy - r * 0.5, cx + r * 0.85, cy + r * 0.9], 0, 180, fill=color)
        d.line([(cx + r * 0.1, cy + r * 0.1), (cx + r * 0.6, cy - r * 0.8)], fill=color, width=lw)
    elif name == "flame":
        d.ellipse([cx - r * 0.65, cy - r * 0.1, cx + r * 0.65, cy + r * 0.9], fill=color)
        d.polygon([(cx - r * 0.6, cy + r * 0.3), (cx - r * 0.2, cy - r * 0.9), (cx + r * 0.1, cy - r * 0.2), (cx + r * 0.4, cy - r * 0.7), (cx + r * 0.62, cy + r * 0.3)], fill=color)
    elif name == "search":
        rr = r * 0.6
        d.ellipse([cx - r * 0.85, cy - r * 0.85, cx - r * 0.85 + 2 * rr, cy - r * 0.85 + 2 * rr], outline=color, width=lw)
        d.line([(cx + r * 0.25, cy + r * 0.25), (cx + r * 0.9, cy + r * 0.9)], fill=color, width=int(lw * 1.4))
    elif name == "filter":
        d.polygon([(cx - r * 0.9, cy - r * 0.8), (cx + r * 0.9, cy - r * 0.8), (cx + r * 0.15, cy + r * 0.1), (cx + r * 0.15, cy + r * 0.9), (cx - r * 0.15, cy + r * 0.7), (cx - r * 0.15, cy + r * 0.1)], fill=color)
    elif name == "backpack":
        d.rounded_rectangle([cx - r * 0.7, cy - r * 0.6, cx + r * 0.7, cy + r * 0.95], radius=r * 0.3, fill=color)
        d.arc([cx - r * 0.35, cy - r * 1.0, cx + r * 0.35, cy - r * 0.3], 180, 360, fill=color, width=lw)
        d.rounded_rectangle([cx - r * 0.4, cy + r * 0.15, cx + r * 0.4, cy + r * 0.6], radius=r * 0.1, outline=outline, width=max(S, lw // 2))
    elif name == "check":
        d.line([(cx - r * 0.8, cy), (cx - r * 0.2, cy + r * 0.6), (cx + r * 0.85, cy - r * 0.7)], fill=color, width=int(lw * 1.4), joint="curve")
    elif name == "wings":
        for sgn in (-1, 1):
            d.polygon([(cx, cy + r * 0.5), (cx + sgn * r, cy - r * 0.6), (cx + sgn * r * 0.7, cy + r * 0.1), (cx + sgn * r * 0.35, cy + r * 0.6)], fill=color)
        d.ellipse([cx - r * 0.22, cy - r * 0.3, cx + r * 0.22, cy + r * 0.5], fill=outline)
    elif name in ("chev-left", "chev-right", "dchev-left", "dchev-right"):
        sgn = 1 if name.endswith("right") else -1
        rx, ry = min(r, W * 0.45), min(r, H * 0.45)
        offs = (-0.28, 0.28) if name.startswith("dchev") else (0.0,)
        for o in offs:
            ox = cx + o * rx * 1.6
            d.line([(ox - sgn * rx * 0.35, cy - ry * 0.8), (ox + sgn * rx * 0.35, cy), (ox - sgn * rx * 0.35, cy + ry * 0.8)],
                   fill=color, width=int(lw * (1.0 if stroke else 1.3)), joint="curve")
    elif name in ("arrow-left", "arrow-right"):
        sgn = 1 if name.endswith("right") else -1
        d.line([(cx - sgn * r * 0.85, cy), (cx + sgn * r * 0.8, cy)], fill=color, width=int(lw * (1.0 if stroke else 1.2)))
        d.line([(cx + sgn * r * 0.15, cy - r * 0.6), (cx + sgn * r * 0.85, cy), (cx + sgn * r * 0.15, cy + r * 0.6)],
               fill=color, width=int(lw * 1.2), joint="curve")
    elif name in ("tri-down", "tri-up"):
        s = 1 if name == "tri-down" else -1
        d.polygon([(cx - r * 0.75, cy - s * r * 0.5), (cx + r * 0.75, cy - s * r * 0.5), (cx, cy + s * r * 0.6)], fill=color)
    elif name in ("diamond-up", "diamond-down"):
        s = -1 if name == "diamond-up" else 1
        ry = H * 0.45
        d.polygon([(cx, cy + s * ry), (cx - r * 0.55, cy), (cx, cy - s * ry * 0.35), (cx + r * 0.55, cy)], outline=color, width=max(S, lw // 2))
    elif name == "speaker":
        d.rectangle([cx - r * 0.85, cy - r * 0.28, cx - r * 0.5, cy + r * 0.28], fill=color)
        d.polygon([(cx - r * 0.5, cy - r * 0.28), (cx - r * 0.05, cy - r * 0.7), (cx - r * 0.05, cy + r * 0.7), (cx - r * 0.5, cy + r * 0.28)], fill=color)
        for k in (0.45, 0.8):
            d.arc([cx - r * k + r * 0.05, cy - r * k, cx + r * k + r * 0.05, cy + r * k], -50, 50, fill=color, width=max(S, int(lw * 0.9)))
    elif name == "monitor":
        d.rectangle([cx - r * 0.95, cy - r * 0.75, cx + r * 0.55, cy + r * 0.35], outline=color, width=lw)
        d.rectangle([cx - r * 0.5, cy + r * 0.35, cx + r * 0.1, cy + r * 0.75], fill=color)
        d.rounded_rectangle([cx + r * 0.35, cy - r * 0.35, cx + r * 0.95, cy + r * 0.85], radius=r * 0.08, fill=color, outline=outline, width=max(S, lw // 2))
    elif name == "return":
        d.arc([cx - r * 0.5, cy - r * 0.75, cx + r * 0.9, cy + r * 0.75], -90, 90, fill=color, width=lw)
        d.line([(cx + r * 0.2, cy + r * 0.75), (cx - r * 0.4, cy + r * 0.75)], fill=color, width=lw)
        d.line([(cx + r * 0.2, cy - r * 0.75), (cx - r * 0.75, cy - r * 0.75)], fill=color, width=lw)
        d.polygon([(cx - r * 0.95, cy - r * 0.75), (cx - r * 0.45, cy - r * 1.05), (cx - r * 0.45, cy - r * 0.45)], fill=color)
    elif name == "refresh":
        d.arc([cx - r * 0.75, cy - r * 0.75, cx + r * 0.75, cy + r * 0.75], 40, 330, fill=color, width=lw)
        ax, ay = cx + r * 0.75 * math.cos(math.radians(330)), cy + r * 0.75 * math.sin(math.radians(330))
        d.polygon([(ax - r * 0.35, ay - r * 0.05), (ax + r * 0.3, ay - r * 0.35), (ax + r * 0.25, ay + r * 0.35)], fill=color)
    else:
        d.ellipse([cx - r * 0.4, cy - r * 0.4, cx + r * 0.4, cy + r * 0.4], fill=color)
    return im.resize((w, h), Image.LANCZOS)


LINE_ICONS = ("chev-", "dchev-", "arrow-", "cross", "return", "refresh")


def stroke_width(ref, plate, box):
    """Strichstärke eines Linien-Icons im Bild: Tintenfläche / Skelettlänge (Pixel)."""
    import numpy as np
    from .imageops import delta_e, srgb_to_lab
    from .lines import _thin
    x, y, w, h = (int(v) for v in box)
    sub, bg = ref[y:y + h, x:x + w], plate[y:y + h, x:x + w]
    if sub.size == 0:
        return None
    ink = delta_e(srgb_to_lab(sub), srgb_to_lab(bg)) > 15
    if ink.sum() < 8:
        return None
    sk = _thin(ink) > 0
    import cv2
    dist = cv2.distanceTransform(np.pad(ink, 1).astype(np.uint8), cv2.DIST_L2, 3)[1:-1, 1:-1]
    if sk.sum() < 3:
        return None
    # Breite = 2 x Abstand Mitte-Rand auf dem Skelett (Median), minus 1 px Kantenglättung
    return round(max(1.0, float(2 * np.median(dist[sk]) - 1)), 2)


def render_icon(description, palette, w, h, path, renderer=None, stroke=None):
    name = pick(description or "")
    col = palette[0] if palette else "#FFFFFF"
    # hellste Palettenfarbe als Füllung (Icons sind meist hell auf dunkel oder farbig)
    if palette:
        col = max(palette[:3], key=lambda c: rgb_of(c).sum() + 0.5 * (rgb_of(c).max() - rgb_of(c).min()))
    if not name.startswith(LINE_ICONS):
        stroke = None  # gefüllte Formen: Strichstärke nur für die Kontur, nicht übernehmen
    im = draw(name, max(4, w), max(4, h), _rgba(col), _darker(col), stroke)
    im.save(path)
    return f"icon-library:{name}"
