"""Icons als Zahlen: Farbschichten mit Umrissen als Vielecke (nur eigene Grafik).

Ein Icon der Vorlage wird vermessen, nicht ausgeschnitten: die Zeichnung (hellste Farbschicht, die nicht den Rand des
Kastens beherrscht) und, falls vorhanden, die dunkle Plakette dahinter (Kreis, Raute) werden als Vielecke mit Farbe
beschrieben. draw() zeichnet das Icon allein aus diesen Zahlen (Füllregel gerade/ungerade, damit Ringe Löcher haben).

  measure(rgb, box)   {"size": [b, h], "layers": [{"role", "c", "polygons": [[[x, y], ...], ...]}], "check": {...}}
  draw(icon)          RGBA 0..255 in der Grösse des Kastens
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from . import layers as L

UP = 4                                       # Umrisse in 4-facher Auflösung (Bruchteile von px)
PAD = 4                                      # Umfeld um den Kasten, um Fläche dahinter und Zeichnung zu trennen
MAX_PTS, MAX_POLYS = 40, 16
CLASSES = 6
NEAR = 0.2                                   # Teile der Zeichnung liegen höchstens so weit auseinander (Anteil der Kastengrösse)


def _hex(c):
    return "#%02X%02X%02X" % tuple(int(round(min(max(float(v), 0.0), 255.0))) for v in c[:3])


def _rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def _level(alpha):
    """Schwelle, bei der die Fläche der Vielecke der Summe der Deckung entspricht (Strichstärke bleibt erhalten)."""
    ink = float(alpha.sum())
    return min((t / 100.0 for t in range(25, 61)), key=lambda t: abs(float((alpha > t).sum()) - ink))


def _polys(mask, holes=True, offset=(0.0, 0.0), level=0.5):
    """Umrisse einer Deckung 0..1 (Schwelle level) als Vielecke (px, um offset verschoben). Mit holes auch die inneren Ränder."""
    soft = cv2.resize(mask.astype(np.float32), None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
    cs, _ = cv2.findContours((soft > level).astype(np.uint8), cv2.RETR_CCOMP if holes else cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in sorted(cs, key=cv2.contourArea, reverse=True)[:MAX_POLYS]:
        if cv2.contourArea(c) < 1.5 * UP * UP:
            continue
        eps = 1.0
        ap = cv2.approxPolyDP(c, eps, True)
        while len(ap) > MAX_PTS:
            eps *= 1.25
            ap = cv2.approxPolyDP(c, eps, True)
        if len(ap) >= 3:
            out.append([[round(float(x) / UP - offset[0], 2), round(float(y) / UP - offset[1], 2)] for x, y in ap[:, 0]])
    return out


def _seed(lab, w, h):
    """Grobe Maske der Zeichnung: hellste Farbschicht, deren Teile überwiegend frei im Kasten liegen."""
    hh, ww = lab.shape[:2]
    cv2.setRNGSeed(7)                                            # gleiche Eingabe = gleiche Ausgabe
    _, lbl, cen = cv2.kmeans(lab.reshape(-1, 3), CLASSES, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.2), 4, cv2.KMEANS_PP_CENTERS)
    lbl = lbl.reshape(hh, ww)
    area = float(w * h)
    sizes = [(lbl == j).sum() for j in range(CLASSES)]
    for k in np.argsort(-cen[:, 0]):                             # hellste Schicht zuerst
        m = lbl == k
        if not 0.02 * area <= m.sum() <= 0.5 * area:
            continue
        darker = [float(cen[j, 0]) for j in range(CLASSES) if j != k and sizes[j] > 0.05 * area]
        if not darker or float(cen[k, 0]) - min(darker) < 18:    # muss sich klar von etwas Dunklerem abheben
            continue
        free = _free(m, min(w, h))
        if free.sum() >= 0.5 * m.sum() and free.sum() >= 0.015 * area:
            return free
    return None


def _free(m, size):
    """Teile einer Maske, die nicht am Rand des Umfelds hängen und beim grössten Teil liegen (Abstand <= NEAR)."""
    hh, ww = m.shape
    n, cc, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    ok = [i for i in range(1, n) if st[i, 4] >= 3 and st[i, 0] > 0 and st[i, 1] > 0 and st[i, 0] + st[i, 2] < ww and st[i, 1] + st[i, 3] < hh]
    if not ok:
        return np.zeros_like(m, bool)
    near = int(round(max(4.0, NEAR * size)))
    keep = cc == max(ok, key=lambda i: st[i, 4])
    rest = set(ok)
    grown = True
    while grown:
        grown = False
        reach = cv2.dilate(keep.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * near + 1, 2 * near + 1))) > 0
        for i in list(rest):
            part = cc == i
            if (part & keep).any():
                rest.discard(i)
            elif (part & reach).any():
                keep |= part
                rest.discard(i)
                grown = True
    return keep


def _alpha(sub, seed):
    """Deckung der Zeichnung je Pixel: Lage der Farbe zwischen der Fläche dahinter (aufgefüllt) und der Zeichnungsfarbe."""
    core = cv2.erode(seed.astype(np.uint8), np.ones((2, 2), np.uint8)) > 0
    col = np.median(sub[core if core.sum() >= 8 else seed], 0)
    zone = cv2.dilate(seed.astype(np.uint8), np.ones((5, 5), np.uint8))
    back = cv2.inpaint(np.clip(sub, 0, 255).astype(np.uint8), zone, 3, cv2.INPAINT_TELEA).astype(np.float32)
    d = col[None, None, :] - back
    a = ((sub - back) * d).sum(-1) / np.maximum((d * d).sum(-1), 1.0)
    return np.clip(a, 0.0, 1.0) * (zone > 0), col


def measure(rgb, box):
    """Icon im Kasten box (x, y, b, h) des Bildes rgb (0..255) vermessen. None, wenn sich keine Zeichnung abhebt."""
    H, W = rgb.shape[:2]
    x, y, w, h = [int(round(v)) for v in box]
    x0, y0, x1, y1 = max(0, x - PAD), max(0, y - PAD), min(W, x + w + PAD), min(H, y + h + PAD)
    sub = np.asarray(rgb[y0:y1, x0:x1, :3], np.float32)
    hh, ww = sub.shape[:2]
    if hh < 8 or ww < 8:
        return None
    lab = L.srgb_to_lab(sub / 255.0).astype(np.float32)
    seed = _seed(lab, w, h)
    if seed is None:
        return None
    alpha, col = _alpha(sub, seed)
    seed = _free(alpha > 0.5, min(w, h))                         # zweiter Durchgang mit der genaueren Maske
    if seed.sum() < 0.015 * w * h:
        return None
    alpha, col = _alpha(sub, seed)
    off = (x - x0, y - y0)
    pl = _polys(alpha, holes=True, offset=off, level=_level(alpha))
    if not pl:
        return None
    layers = []
    plate = _plate(sub, lab, alpha, off)
    if plate:
        layers.append(plate)
    layers.append({"role": "glyph", "c": _hex(col), "polygons": pl})
    icon = {"size": [w, h], "note": "Vielecke in px des Kastens; je Schicht mit Füllregel gerade/ungerade gefüllt, in dieser Reihenfolge",
            "layers": layers}
    # Gegenprobe: neu gezeichnet über der Vorlage, nur dort gemessen, wo das Icon etwas zeichnet (+1 px)
    img = draw(icon)
    bx0, by0 = max(0, x), max(0, y)
    ref = np.asarray(rgb[by0:by0 + h, bx0:bx0 + w, :3], np.float32)
    im = img[by0 - y:by0 - y + ref.shape[0], bx0 - x:bx0 - x + ref.shape[1]]
    a = im[..., 3:4] / 255.0
    de = L.delta_e(L.srgb_to_lab((im[..., :3] * a + ref * (1 - a)) / 255.0), L.srgb_to_lab(ref / 255.0))
    m = cv2.dilate((a[..., 0] > 0.3).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    icon["check"] = {"fidelity": round(float((de[m] < 12).mean()), 3) if m.any() else 0.0, "pixels": int(m.sum())}
    return icon


def _plate(sub, lab, alpha, off):
    """Plakette: die Zeichnung umschliesst eine Fläche (Ring, Raute), die anders gefärbt ist als das Umfeld aussen."""
    hard = (alpha > 0.5).astype(np.uint8)
    cs, _ = cv2.findContours(hard, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    filled = np.zeros_like(hard)
    cv2.drawContours(filled, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    drawn = cv2.dilate((alpha > 0.15).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    inner = (filled > 0) & ~drawn
    outer = (cv2.dilate(filled, np.ones((9, 9), np.uint8)) > 0) & ~(cv2.dilate(filled, np.ones((3, 3), np.uint8)) > 0) & ~drawn
    if inner.sum() < 0.1 * filled.sum() or inner.sum() < 30 or outer.sum() < 10:
        return None
    c_in, c_out = np.median(lab[inner], 0), np.median(lab[outer], 0)
    calm = float((np.linalg.norm(lab[inner] - c_in, axis=-1) < 14).mean())
    if float(np.linalg.norm(c_in - c_out)) < 10 or calm < 0.6:
        return None
    soft = np.maximum(alpha, filled.astype(np.float32))
    pl = _polys(soft, holes=False, offset=off)[:1]
    return {"role": "plate", "c": _hex(np.median(sub[inner], 0)), "polygons": pl} if pl else None


def draw(icon, scale=1):
    """RGBA 0..255 allein aus den Zahlen des Icons (scale: ganzzahlig grösser zeichnen)."""
    w, h = icon["size"]
    W, H = int(math.ceil(w * scale)), int(math.ceil(h * scale))
    out = np.zeros((H, W, 4), np.float64)
    for ly in icon["layers"]:
        m = np.zeros((H * UP, W * UP), np.uint8)
        cv2.fillPoly(m, [np.round(np.array(pl) * UP * scale).astype(np.int32) for pl in ly["polygons"]], 255)
        a = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype(np.float64)[..., None] / 255.0
        out[..., :3] = out[..., :3] * (1 - a) + np.array(_rgb(ly["c"]), float) * a
        out[..., 3:4] = np.maximum(out[..., 3:4], a * 255.0)
    return out
