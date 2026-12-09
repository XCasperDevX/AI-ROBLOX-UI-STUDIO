"""Material-Profil je Element: Korn, Kratzer, Glanzkante und Schattenkante, gemessen und nativ nachgebaut.

Gemessen (je Fläche, Spur/Füllung eines Balkens, Trennlinie; Kinder-Boxen ausgespart):
- grain.amp:    Stärke der Feinstruktur (Standardabweichung des Hochpasses der Helligkeit, 0..1)
- grain.bright: Anteil heller Ausreisser (Kratzer, Glanzpunkte) an der Feinstruktur, 0..1
- grain.scale:  grob/fein (Energie im 3-px-Band geteilt durch 1-px-Band)
- bevel.top / bevel.bottom: Helligkeit der oberen/unteren 2-px-Kante gegen das Innere (+ = heller)

Nachbau ohne fremde Pixel: eine eigene, kachelbare Rausch-Textur (fester Seed) als ImageLabel-Kind mit
ScaleType Tile über der Fläche. Die Stärke (ImageTransparency) wird nach dem Rendern kalibriert, bis die
Feinstruktur des Nachbaus der des Originals entspricht (perceptual.grain). Glanz- und Schattenkanten als
1-px-Frames am oberen bzw. unteren Rand.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

GRAIN_MIN = 0.012     # darunter gilt eine Fläche als glatt (kein Korn-Kind)
BEVEL_MIN = 0.04      # Helligkeitsunterschied der Kante, ab dem eine Glanz-/Schattenkante gesetzt wird
TILE = 256
SEED = 20261209


def _lum(rgb):
    return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32)


def _region(shape, box, holes=()):
    H, W = shape[:2]
    m = np.zeros((H, W), bool)
    x, y, w, h = (int(round(v)) for v in box)
    m[max(0, y + 2):min(H, y + h - 2), max(0, x + 2):min(W, x + w - 2)] = True
    for hx, hy, hw, hh in holes:
        hx, hy, hw, hh = int(hx), int(hy), int(hw), int(hh)
        m[max(0, hy - 3):min(H, hy + hh + 3), max(0, hx - 3):min(W, hx + hw + 3)] = False
    return m


def grain(rgb, mask):
    if mask.sum() < 30:
        return None
    L = _lum(rgb)
    hp1 = L - cv2.GaussianBlur(L, (0, 0), 1.0)
    hp3 = cv2.GaussianBlur(L, (0, 0), 1.0) - cv2.GaussianBlur(L, (0, 0), 3.0)
    v = (L - cv2.GaussianBlur(L, (0, 0), 2.0))[mask]
    # robust (MAD): einzelne Kanten, Schrift-Reste oder Linien in der Fläche zählen nicht als Korn
    amp = float(1.4826 * np.median(np.abs(v - np.median(v))))
    pos = float((v[v > 0] ** 2).sum() / max((v ** 2).sum(), 1e-9))
    scale = float(hp3[mask].std() / max(hp1[mask].std(), 1e-6))
    return {"amp": round(amp, 4), "bright": round(pos, 3), "scale": round(scale, 3)}


def bevel(rgb, box):
    H, W = rgb.shape[:2]
    x, y, w, h = (int(round(v)) for v in box)
    if w < 8 or h < 8 or x < 0 or y < 0 or x + w > W or y + h > H:
        return None
    L = _lum(rgb[y:y + h, x:x + w])
    inner = float(np.median(L[3:-3, 3:-3])) if h > 8 else float(np.median(L))
    return {"top": round(float(np.median(L[:2])) - inner, 3), "bottom": round(float(np.median(L[-2:])) - inner, 3)}


def stripe_profile(rgb, box, extra=1):
    """Querschnitt einer geraden Linie: Farbe je Pixelzeile (bzw. -spalte), Median über die mittleren 80 %
    der Länge. Nachbau als gestapelte 1-px-Frames: Glanz- und Schattenkante der Linie bleiben erhalten."""
    H, W = rgb.shape[:2]
    x, y, w, h = (int(round(v)) for v in box)
    vertical = h > w
    if vertical:
        a0, a1 = max(0, y + h // 10), min(H, y + h - h // 10)
        cols = range(max(0, x - extra), min(W, x + w + extra))
        rows = [np.median(rgb[a0:a1, c], axis=0) for c in cols]
        start = max(0, x - extra)
    else:
        a0, a1 = max(0, x + w // 10), min(W, x + w - w // 10)
        rr = range(max(0, y - extra), min(H, y + h + extra))
        rows = [np.median(rgb[r, a0:a1], axis=0) for r in rr]
        start = max(0, y - extra)
    if a1 - a0 < 8 or not rows:
        return None
    return {"axis": "x" if vertical else "y", "start": start,
            "colors": ["#%02X%02X%02X" % tuple(int(round(float(c) * 255)) for c in np.clip(r, 0, 1)) for r in rows]}


def profile_all(ref, scene, meas, params=None):
    """Ergänzt meas[id]["material"] für panel, bar, divider."""
    kids = {}
    for n in scene["nodes"]:
        kids.setdefault(n["parent"], []).append(n)
    out = {}
    for n in scene["nodes"]:
        if n["kind"] not in ("panel", "bar", "divider"):
            continue
        m = meas.get(n["id"]) or {}
        box = (params or {}).get(n["id"])
        box = [box["x"], box["y"], box["w"], box["h"]] if box else (m.get("box") or n["box"])
        holes = [((params or {}).get(c["id"]) and [params[c["id"]][k] for k in ("x", "y", "w", "h")]) or c["box"]
                 for c in kids.get(n["id"], [])]
        prof = {}
        if n["kind"] == "divider":
            pr = stripe_profile(ref, box)
            if pr:
                prof["stripes"] = pr
            m["material"] = prof
            meas[n["id"]] = m
            out[n["id"]] = prof
            continue
        if n["kind"] == "bar":
            # Querschnitt getrennt für Füllung und Spur (Rahmen, Abstand, Glanz), je mittlere 60 % des Teils
            r_ = float((params or {}).get(n["id"], {}).get("ratio", m.get("ratio", 1.0)) or 1.0)
            fx0, fx1 = box[0] + box[2] * r_ * 0.2, box[0] + box[2] * r_ * 0.8
            tx0, tx1 = box[0] + box[2] * (r_ + (1 - r_) * 0.2), box[0] + box[2] * (r_ + (1 - r_) * 0.8)
            sf = stripe_profile(ref, [fx0 - (fx1 - fx0) / 8, box[1], (fx1 - fx0) * 1.25, box[3]], extra=4)
            st_ = stripe_profile(ref, [tx0 - (tx1 - tx0) / 8, box[1], (tx1 - tx0) * 1.25, box[3]], extra=4) if r_ < 0.9 else None
            if sf:
                prof["stripes_fill"] = sf
            if st_:
                prof["stripes_track"] = st_
        if n["kind"] == "bar":
            # nur die Füllung (links bis ratio): dort sitzt die Metall-Textur
            r = float((params or {}).get(n["id"], {}).get("ratio", m.get("ratio", 1.0)) or 1.0)
            fb = [box[0], box[1], max(4, box[2] * r), box[3]]
            g = grain(ref, _region(ref.shape, [fb[0] - 2, fb[1] - 2, fb[2] + 4, fb[3] + 4]))
        else:
            g = grain(ref, _region(ref.shape, box, holes))
        if g:
            prof["grain"] = g
        b = bevel(ref, box) if n["kind"] == "panel" else None
        if b:
            prof["bevel"] = b
        if prof:
            m["material"] = prof
            meas[n["id"]] = m
            out[n["id"]] = prof
    return out


def grain_tile(path: Path, seed=SEED, scale=0.5):
    """Eigene kachelbare Rausch-Textur (zwei Oktaven, Fourier-gefiltert, daher nahtlos).
    Weiss für positive, schwarz für negative Werte, Deckung = Betrag. scale = Anteil der groben Oktave."""
    rng = np.random.default_rng(seed)
    def band(sigma):
        n = rng.standard_normal((TILE, TILE))
        f = np.fft.fft2(n)
        ky = np.fft.fftfreq(TILE)[:, None]
        kx = np.fft.fftfreq(TILE)[None, :]
        g = np.exp(-2 * (np.pi ** 2) * (sigma ** 2) * (kx ** 2 + ky ** 2))
        b = np.real(np.fft.ifft2(f * g))
        return b / b.std()
    s = max(0.0, min(1.0, scale))
    n = (1 - s) * band(0.6) + s * band(1.8)
    n = n / np.abs(n).max()
    rgba = np.zeros((TILE, TILE, 4), np.uint8)
    rgba[..., :3] = np.where(n[..., None] > 0, 255, 0)
    rgba[..., 3] = (np.abs(n) * 255).astype(np.uint8)
    Image.fromarray(rgba).save(path)
    return path


def initial_transparency(amp):
    """Startwert: Kachel-Deckung im Mittel ~0.27; Kornstärke etwa (1-T) * 0.27 * Kontrast (~0.6)."""
    k = amp / (0.27 * 0.6)
    return round(float(np.clip(1.0 - k, 0.0, 0.98)), 3)


def calibrate(ref, img, scene, params, meas, holes_of):
    """Eine Kalibrier-Runde: ImageTransparency je Korn-Kind so anpassen, dass die Feinstruktur passt.
    Gibt die mittlere relative Abweichung vor der Anpassung zurück."""
    devs = []
    for n in scene["nodes"]:
        p = params.get(n["id"]) or {}
        g = ((meas.get(n["id"]) or {}).get("material") or {}).get("grain")
        if "grainT" not in p or not g:
            continue
        box = [p["x"], p["y"], p["w"], p["h"]]
        if n["kind"] == "bar":
            box = [box[0], box[1], max(4, box[2] * float(p.get("ratio", 1.0))), box[3]]
            mk = _region(img.shape, [box[0] - 2, box[1] - 2, box[2] + 4, box[3] + 4])
        else:
            mk = _region(img.shape, box, holes_of(n["id"]))
        gi = grain(img, mk)
        if not gi:
            continue
        have, want = gi["amp"], g["amp"]
        devs.append(abs(have - want) / max(want, 1e-4))
        k_now = 1.0 - p["grainT"]
        # Korn aus Textur ~ k * c; die Grundstruktur der glatten Fläche ist ~0, daher linear skalieren
        k_new = k_now * (want / max(have, 1e-4)) if have > 1e-4 else min(1.0, k_now * 2)
        p["grainT"] = round(float(np.clip(1.0 - k_new, 0.0, 0.98)), 3)
    return float(np.mean(devs)) if devs else 0.0
