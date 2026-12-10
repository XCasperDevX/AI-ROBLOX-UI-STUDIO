"""Stufe "components": die eigene Grafik in wiederverwendbare Komponenten und Texturen zerlegen.

Nur mit own_assets (die Grafik gehört der Person). Ablauf, fest:

  1. Zerlegen: Alle Bausteine der Szene in Mal-Reihenfolge durchgehen. Für jeden Baustein wird seine eigene
     Ebene aus der Vorlage herausgerechnet (Farbe + Deckung gegen das, was darunter schon liegt). Wo andere
     Bausteine darüber liegen (Kinder, Texte, Icons), ist die Ebene ein Loch, das gefüllt wird.
     Die Zerlegung ist exakt: Alle Ebenen übereinander ergeben wieder die Vorlage.
  2. Teilen: Container mit gleicher Komponente und Variante (z. B. alle Karten "mythic") werden deckungsgleich
     ausgerichtet und zu EINER Textur verrechnet (Median je Pixel über alle Instanzen; Löcher einer Instanz
     füllen die anderen). Gleiche Icons werden ebenfalls erkannt und geteilt.
  3. Zusammensetzen: Die UI wird nur aus den geteilten Texturen wieder aufgebaut und gegen die Vorlage gemessen,
     gesamt und je Komponente. Der Verlust durch das Teilen ist damit sichtbar, nichts wird versteckt.

Ergebnis: assets/components/*.png, components.json (Komponenten, Varianten, Instanzen, Treue),
components.png (Bogen aller Texturen) und assembled.png (nur aus Komponenten zusammengesetzt).
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config
from .imageops import srgb_to_lab, delta_e

PAD = {"panel": 8, "bar": 5, "text": 7, "slot": 0, "divider": 3}   # Rand um die Box (Schein, Schatten, Kontur)
ICON_PAD = 3
T0, T1 = 1.5, 9.0          # Farbabstand (dE) zum Untergrund: darunter durchsichtig, darüber deckend
INK_DE = 4.0               # Farbabstand, ab dem ein Pixel in der Textbox als Tinte zählt
SHAPE_T = 0.45             # Deckung, ab der ein Pixel zur Form des Containers zählt
ALIGN_MAX = 10             # Suchbereich beim Ausrichten der Instanzen (Pixel)
SUBPIXEL = False           # Roblox setzt Offsets nur auf ganze Pixel: Instanzen ganzzahlig ausrichten
ALIGN_CAP = 0.12           # Deckel für Helligkeitsabweichungen beim Ausrichten (anderer Text zählt wenig)
SIZE_TOL = 4               # bis zu dieser Abweichung gelten Instanzen als gleich gross (Messtoleranz)
MERGE_DE = 16.0            # beim Teilen zählt ein Pixel als gleich bis zu diesem dE (dünne Linien, halbe Pixel Versatz)
MERGE_MIN = 0.92           # Instanzen teilen eine Textur nur, wenn sie jede so gut wiedergibt
STRICT_DE, STRICT_MIN = 8.0, 0.95   # Bilder ohne Komponenten-Namen (nicht als gleich angegeben) teilen nur fast deckungsgleich
SLICE_C = 6                # Breite des gestreckten Mittelstreifens beim 9-Slice
OPAQUE_SLOTS = ("figure", "portrait", "background", "decor", "effect")
HALO = 7                   # Hof um die Form eines Containers (Schein, weiche Kante): Loch im Baustein darunter
TEXT_HALO = 11             # Durchmesser, um den die Tinte eines Textes erweitert wird (Kontur, Schatten)
DESIGN = False                # Design-Datei mit Komponenten-Definitionen (in Arbeit: feste Kinder-Lage kostet noch Treue)
LAYERED = True                # Bausteine als funktionale Ebenen per Code nachbauen (ref2ui/layers.py), wo es genau genug ist
LAYER_MIN = 0.97              # Mindest-Treue (weicher Vergleich, nur sichtbare Stellen) für die Übernahme
LAYER_MIN_STRICT = 0.90       # und streng (dE < 8 je Pixel)
LAYER_SEEN = 0.5              # mindestens so viel der Textur muss in der Vorlage sichtbar sein              # geeignete Bausteine als echte Komponenten (Design-Datei) ausgeben
COMPENSATE = "all"         # all: einmalige Flächen gleichen aus, plate: nur der Hintergrund, none: nichts
RING_SIGMA = 1.5           # Glättung des Hofs um die Form (nur der weiche Schein bleibt)
VEIL_MAX = 0.6             # unter einem Schleier gilt ein Pixel bis zu dieser Deckung als gemessen (sonst zu viel Rauschen)
ICON_SAME = 10.0           # dE, bis zu dem ein Icon-Pixel über verschiedenen Untergründen als gleich gilt


# ---------------------------------------------------------------- Reihenfolge und Boxen

def paint_order(scene):
    """Mal-Reihenfolge wie in Roblox (ZIndexBehavior Sibling): Geschwister nach z, Kinder über den Eltern."""
    kids = {}
    for i, n in enumerate(scene["nodes"]):
        kids.setdefault(n["parent"], []).append((n.get("z", 1), i, n))
    out = []

    def walk(pid):
        for _, _, n in sorted(kids.get(pid, []), key=lambda t: (t[0], t[1])):
            out.append(n)
            walk(n["id"])
    walk(None)
    return out


def _pad_of(n):
    if n["kind"] == "slot":
        return ICON_PAD if n.get("slot_kind") == "icon" else 0
    return PAD.get(n["kind"], 0)


def _pbox(n, params, W, H, clamp=True):
    p = params.get(n["id"]) or dict(zip("xywh", n["box"]))
    if n["kind"] == "text":            # Texte: die abgelesene Box, nicht das (breitere) TextLabel
        x, y, w, h = n["box"]
    else:
        x, y, w, h = p["x"], p["y"], p["w"], p["h"]
    pad = _pad_of(n)
    x0, y0 = int(np.floor(x - pad)), int(np.floor(y - pad))
    x1, y1 = int(np.ceil(x + w + pad)), int(np.ceil(y + h + pad))
    if not clamp:
        return x0, y0, x1, y1
    return max(0, x0), max(0, y0), min(W, x1), min(H, y1)


def clip_rects(scene):
    """Schnittrechteck je Baustein: Schnittmenge aller Vorfahren mit clip (wie ClipsDescendants)."""
    by = {n["id"]: n for n in scene["nodes"]}
    out = {}
    for n in scene["nodes"]:
        r, p = None, n["parent"]
        while p is not None:
            pn = by[p]
            if pn.get("clip"):
                x, y, w, h = pn["box"]
                c = (int(round(x)), int(round(y)), int(round(x)) + int(round(w)), int(round(y)) + int(round(h)))
                r = c if r is None else (max(r[0], c[0]), max(r[1], c[1]), min(r[2], c[2]), min(r[3], c[3]))
            p = pn["parent"]
        out[n["id"]] = r
    return out


def _cut(box, W, H):
    """Teil einer Ebenen-Box, der im Bild liegt: (Bild-Ausschnitt, Ebenen-Ausschnitt) oder None."""
    x0, y0, x1, y1 = box
    X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if X1 <= X0 or Y1 <= Y0:
        return None
    return (slice(Y0, Y1), slice(X0, X1)), (slice(Y0 - y0, Y1 - y0), slice(X0 - x0, X1 - x0))


# ---------------------------------------------------------------- Deckung herausrechnen

def matte(obs, bg):
    """Farbe und Deckung eines Bausteins gegen den Untergrund. a*fg + (1-a)*bg ergibt wieder obs."""
    d = obs - bg
    dist = delta_e(srgb_to_lab(obs), srgb_to_lab(bg))
    a = np.clip((dist - T0) / (T1 - T0), 0, 1)
    need = np.maximum(np.where(d > 0, d / np.maximum(1 - bg, 1e-3), 0),
                      np.where(d < 0, -d / np.maximum(bg, 1e-3), 0)).max(-1)
    a = np.where(a > 0, np.clip(np.maximum(a, need), 0, 1), 0).astype(np.float32)
    fg = np.where(a[..., None] > 0, bg + d / np.maximum(a[..., None], 1e-3), obs)
    return np.clip(fg, 0, 1).astype(np.float32), a


def _hull_shape(a, inner):
    """Form des Containers: konvexe Hülle der deutlich deckenden Pixel, die zur Box gehören."""
    strong = (a >= SHAPE_T).astype(np.uint8)
    n, lab = cv2.connectedComponents(strong)
    if n <= 1:
        return None
    keep = np.zeros_like(strong)
    ix0, iy0, ix1, iy1 = inner
    for i in range(1, n):
        m = lab == i
        if m.sum() >= 12 and m[iy0:iy1, ix0:ix1].any():
            keep |= m.astype(np.uint8)
    pts = cv2.findNonZero(keep)
    if pts is None or len(pts) < 8:
        return None
    hull = cv2.convexHull(pts)
    shape = np.zeros_like(strong)
    cv2.fillConvexPoly(shape, hull, 1)
    return shape.astype(bool)


def footprint(ref, n, box, params):
    """Grundfläche eines Containers in seiner Ebenen-Box: konvexe Hülle der Pixel, die sich deutlich von der
    glatt fortgesetzten Umgebung abheben. Ohne klare Kanten: die gemessene Box."""
    H, W = ref.shape[:2]
    x0, y0, x1, y1 = box
    pad = _pad_of(n)
    X0, Y0, X1, Y1 = max(0, x0 - 6), max(0, y0 - 6), min(W, x1 + 6), min(H, y1 + 6)
    crop = ref[Y0:Y1, X0:X1]
    m = np.zeros(crop.shape[:2], bool)
    m[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = True
    bg = _inpaint(crop, m)
    d = delta_e(srgb_to_lab(crop), srgb_to_lab(bg))[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
    h, w = d.shape
    inner = (min(pad, w // 2), min(pad, h // 2), max(w - pad, w // 2 + 1), max(h - pad, h // 2 + 1))
    inside = np.zeros(d.shape, bool)
    inside[inner[1]:inner[3], inner[0]:inner[2]] = True
    # Schwelle über der Unruhe der Umgebung (Rand um die Box), damit deren Textur nicht zur Form zählt
    ring = d[~inside]
    thr = max(T1, 3.0 * float(np.median(ring))) if ring.size else T1
    strong = inside & (d >= thr)
    a = strong.astype(np.float32)
    # Container füllen ihre Box: die mittleren 80 % jeder Seite der Kanten-Bounding-Box gehören zur Form,
    # die Ecken bestimmt die Hülle der Kantenpixel (Fasen, Rundungen, Schrägen)
    rows, cols = np.where(strong.sum(1) >= 3)[0], np.where(strong.sum(0) >= 3)[0]
    if rows.size and cols.size:
        r0, r1, c0, c1 = rows[0], rows[-1], cols[0], cols[-1]
        # Seite ohne deutliche Kante (dunkle Tafel auf dunklem Grund): dort gilt die gemessene Box
        # (dann ganz bis in die Ecken, weil dort auch keine Kante die Ecke bestimmt)
        mh, mw = int(0.1 * (r1 - r0)), int(0.1 * (c1 - c0))
        full = [False] * 4
        if r0 - inner[1] > 4:
            r0, full[0] = inner[1], True
        if inner[3] - 1 - r1 > 4:
            r1, full[1] = inner[3] - 1, True
        if c0 - inner[0] > 4:
            c0, full[2] = inner[0], True
        if inner[2] - 1 - c1 > 4:
            c1, full[3] = inner[2] - 1, True
        a[r0, (c0 if full[0] else c0 + mw):(c1 if full[0] else c1 - mw) + 1] = 1
        a[r1, (c0 if full[1] else c0 + mw):(c1 if full[1] else c1 - mw) + 1] = 1
        a[(r0 if full[2] else r0 + mh):(r1 if full[2] else r1 - mh) + 1, c0] = 1
        a[(r0 if full[3] else r0 + mh):(r1 if full[3] else r1 - mh) + 1, c1] = 1
    shape = _hull_shape(a, inner)
    box_area = max(1, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    if shape is None or shape.sum() < 0.6 * box_area:
        shape = np.zeros(a.shape, bool)
        shape[inner[1]:inner[3], inner[0]:inner[2]] = True
    return shape


def ink_mask(ref, box, W, H, pad=3):
    """Tinte eines Textes: Abstand zum glatt aus der Umgebung geschätzten Untergrund. Die Schwelle richtet sich
    nach der Unruhe des Untergrunds um die Box (Rasterpunkte, Korn), damit Textur nicht als Tinte zählt.
    box = Ebenen-Box des Textes (mit Rand); die Maske bleibt innerhalb dieser Box."""
    x0, y0, x1, y1 = box
    X0, Y0, X1, Y1 = max(0, x0 - 8), max(0, y0 - 8), min(W, x1 + 8), min(H, y1 + 8)
    crop = ref[Y0:Y1, X0:X1]
    m = np.zeros(crop.shape[:2], bool)
    m[y0 - Y0 + pad:y1 - Y0 - pad, x0 - X0 + pad:x1 - X0 - pad] = True
    bg = _inpaint(crop, m)
    d = delta_e(srgb_to_lab(crop), srgb_to_lab(bg))
    ring = ~m
    smooth = cv2.GaussianBlur(crop, (0, 0), 3)
    noise = delta_e(srgb_to_lab(crop), srgb_to_lab(smooth))[ring]
    thr = max(INK_DE, float(np.percentile(noise, 90)) * 1.5) if noise.size else INK_DE
    ink = ((d > thr) & m).astype(np.uint8)
    # mit Hof: Kontur, Schatten und Schein des Textes gehören zum Text, nicht zur Fläche darunter
    ink = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (TEXT_HALO, TEXT_HALO))).astype(bool)
    box_m = np.zeros(crop.shape[:2], bool)
    box_m[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = True
    full = np.zeros((H, W), bool)
    full[Y0:Y1, X0:X1] = ink & box_m
    return full


def _inpaint(rgb, hole):
    """Löcher glatt aus der Umgebung füllen (Push-Pull über eine Bildpyramide, keine Schlieren)."""
    if not hole.any():
        return rgb
    if hole.all():
        return rgb
    w = (~hole).astype(np.float32)
    img = (rgb * w[..., None]).astype(np.float32)
    levels = [(img, w)]
    while min(img.shape[:2]) > 1 and (w < 1e-3).any():
        size = ((img.shape[1] + 1) // 2, (img.shape[0] + 1) // 2)
        img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
        w = cv2.resize(w, size, interpolation=cv2.INTER_AREA)
        if img.ndim == 2:
            img = img[..., None]
        levels.append((img, w))
    img, w = levels[-1]
    cur = img / np.maximum(w[..., None], 1e-4)
    for img, w in reversed(levels[:-1]):
        up = cv2.resize(cur, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR)
        if up.ndim == 2:
            up = up[..., None]
        norm = img / np.maximum(w[..., None], 1e-4)
        k = np.clip(w[..., None] * 4, 0, 1)      # schwach belegte Zellen weich einblenden
        cur = k * norm + (1 - k) * up
    return np.where(hole[..., None], cur, rgb).astype(np.float32)


def component_plate(ref, scene, params):
    """Hintergrund für die Zerlegung: die Vorlage, nur unter den Bausteinen glatt gefüllt."""
    H, W = ref.shape[:2]
    m = np.zeros((H, W), bool)
    clips = clip_rects(scene)
    for n in scene["nodes"]:
        if n["kind"] == "group":
            continue
        x0, y0, x1, y1 = _pbox(n, params, W, H)
        c = clips.get(n["id"])
        if c is not None:
            x0, y0, x1, y1 = max(x0, c[0]), max(y0, c[1]), min(x1, c[2]), min(y1, c[3])
        if x1 > x0 and y1 > y0:
            m[y0:y1, x0:x1] = True
    return _inpaint(ref, m)


def _instance_groups(order, by_variant=True, kinds=("panel",)):
    """Instanzen derselben Komponente (und Variante), die laut Szene gleich gross sind."""
    groups = {}
    for n in order:
        if n["kind"] not in kinds or not n.get("component"):
            continue
        key = (n["kind"], n["component"], n.get("variant", "") if by_variant else "")
        for g in groups.setdefault(key, []):
            w0, h0 = g[0]["box"][2], g[0]["box"][3]
            if abs(n["box"][2] - w0) <= max(SIZE_TOL, 0.06 * w0) and abs(n["box"][3] - h0) <= max(SIZE_TOL, 0.06 * h0):
                g.append(n)
                break
        else:
            groups[key].append([n])
    return [g for gs in groups.values() for g in gs if len(g) > 1]


def regroup(ref, order, boxes):
    """Gleiche Komponenten bekommen deckungsgleiche Ausschnitte: Die Boxen werden an einer Instanz ausgerichtet
    (Versatz aus dem Bildvergleich), damit Messfehler einzelner Boxen das Teilen nicht verhindern."""
    H, W = ref.shape[:2]
    for g in _instance_groups(order, by_variant=False) + _instance_groups(order, kinds=("slot",)):
        areas = sorted((boxes[n["id"]][2] - boxes[n["id"]][0]) * (boxes[n["id"]][3] - boxes[n["id"]][1]) for n in g)
        med = areas[len(areas) // 2]
        base = min(g, key=lambda n: abs((boxes[n["id"]][2] - boxes[n["id"]][0]) * (boxes[n["id"]][3] - boxes[n["id"]][1]) - med))
        bx0, by0, bx1, by1 = boxes[base["id"]]
        A = {"obs": ref[by0:by1, bx0:bx1]}
        for n in g:
            if n is base:
                continue
            x0, y0, x1, y1 = boxes[n["id"]]
            dx, dy, _ = _shift_to(A, {"obs": ref[y0:y1, x0:x1]})
            nx0, ny0 = int(round(x0 - dx)), int(round(y0 - dy))
            boxes[n["id"]] = (max(0, nx0), max(0, ny0), min(W, nx0 + (bx1 - bx0)), min(H, ny0 + (by1 - by0)))


def consensus(order, boxes, foot):
    """Gleiche Komponenten haben dieselbe Form, auch über Varianten hinweg (gleiche Form, andere Farbe):
    Mehrheit der Grundflächen (bei zwei Instanzen die Schnittmenge)."""
    for g in _instance_groups(order, by_variant=False):
        shapes = [foot[n["id"]] for n in g]
        if len({s.shape for s in shapes}) != 1:
            continue
        vote = np.mean(np.stack(shapes).astype(np.float32), axis=0)
        common = vote > 0.5 if len(g) > 2 else vote > 0.99
        if common.sum() < 0.5 * max(s.sum() for s in shapes):
            continue
        for n in g:
            foot[n["id"]] = common.copy()


# ---------------------------------------------------------------- Schleier und Icon-Formen

def _children(scene):
    kids = {}
    for n in scene["nodes"]:
        kids.setdefault(n["parent"], []).append(n)
    return kids


def _descendants(kids, nid):
    for c in kids.get(nid, []):
        yield c
        yield from _descendants(kids, c["id"])


def _hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _pava(y, w):
    """Monoton steigende Anpassung (Pool Adjacent Violators)."""
    vals, wts, cnt = [], [], []
    for v, ww in zip(y, w):
        vals.append(float(v))
        wts.append(float(ww))
        cnt.append(1)
        while len(vals) > 1 and vals[-2] > vals[-1]:
            tw = wts[-2] + wts[-1]
            v2 = (vals[-2] * wts[-2] + vals[-1] * wts[-1]) / max(tw, 1e-9)
            c2 = cnt[-2] + cnt[-1]
            vals[-2:], wts[-2:], cnt[-2:] = [v2], [tw], [c2]
    return np.concatenate([np.full(c, v, np.float32) for v, c in zip(vals, cnt)])


def estimate_veil(img, scene, order, boxes, veil, veil_boxes, outside):
    """Schleier messen (z. B. Ausblendung am Ende einer Liste): Dieselbe Komponente kommt einmal frei und einmal
    unter dem Schleier vor. Je Bildzeile ergibt der Vergleich Deckung und Farbe:
    verschleiert = (1 - a) * frei + a * Farbe. Ohne solches Paar: None (der Schleier bleibt ein Bild-Stück)."""
    vb = boxes[veil["id"]]
    vx0, vy0, vx1, vy1 = vb
    kids = _children(scene)
    rows = {}
    for g in _instance_groups(order, by_variant=True):
        clear = [n for n in g if not any(_hit(boxes[n["id"]], v) for v in veil_boxes)]
        veiled = [n for n in g if _hit(boxes[n["id"]], vb)]
        if not clear or not veiled:
            continue
        an = clear[0]
        ax0, ay0, ax1, ay1 = boxes[an["id"]]
        for bn in veiled:
            bx0, by0, bx1, by1 = boxes[bn["id"]]
            if (bx1 - bx0, by1 - by0) != (ax1 - ax0, ay1 - ay0):
                continue
            ex = np.zeros((ay1 - ay0, ax1 - ax0), bool)      # Inhalte, die je Instanz verschieden sind
            for n_, (ox, oy) in ((an, (ax0, ay0)), (bn, (bx0, by0))):
                for d in _descendants(kids, n_["id"]):
                    if d["id"] not in boxes or (d["kind"] == "slot" and d.get("slot_kind") != "icon"):
                        continue
                    dx0, dy0, dx1, dy1 = boxes[d["id"]]
                    ex[max(0, dy0 - oy):max(0, dy1 - oy), max(0, dx0 - ox):max(0, dx1 - ox)] = True
            c0, c1 = max(vx0, bx0) - bx0, min(vx1, bx1) - bx0
            for y in range(max(vy0, by0), min(vy1, by1)):
                r = y - by0
                keep = ~ex[r]
                keep[:c0] = False
                keep[c1:] = False
                keep &= ~outside[y, bx0:bx1] & ~outside[ay0 + r, ax0:ax1]
                a, b = img[ay0 + r, ax0:ax1][keep], img[y, bx0:bx1][keep]
                fit = None
                for _ in range(3):
                    if len(a) < 12:
                        break
                    am, bm = a.mean(0), b.mean(0)
                    va = float(((a - am) ** 2).sum())
                    if va < 1e-3:
                        break
                    sl = float(((a - am) * (b - bm)).sum() / va)
                    ic = bm - sl * am
                    fit = (sl, ic, va)
                    res = np.abs(b - (sl * a + ic)).max(-1)
                    k = res <= max(0.02, 2.5 * float(np.median(res)))
                    if k.all():
                        break
                    a, b = a[k], b[k]
                if fit:
                    rows.setdefault(y, []).append(fit)
    n = vy1 - vy0
    if len(rows) < max(8, 0.3 * n):
        return None
    ys = np.arange(vy0, vy1)
    sl, wt, ic = np.full(n, np.nan, np.float32), np.zeros(n, np.float32), np.zeros((n, 3), np.float32)
    for y, lst in rows.items():
        w = sum(f[2] for f in lst)
        sl[y - vy0] = sum(f[0] * f[2] for f in lst) / w
        ic[y - vy0] = sum(f[1] * f[2] for f in lst) / w
        wt[y - vy0] = w
    have = ~np.isnan(sl)
    alpha = np.clip(1 - np.nan_to_num(sl, nan=1.0), 0, 1)
    mid = have & (alpha > 0.08) & (alpha < 0.92)
    if mid.sum() < 6:
        return None
    # Gerade durch den Übergang, Ausreisser (Zeilen mit wenig Zeichnung, anderem Inhalt) fallen heraus
    use = mid.copy()
    for _ in range(4):
        k, d = np.polyfit(ys[use], alpha[use], 1, w=np.sqrt(wt[use]))
        res = np.abs(alpha - (k * ys + d))
        nxt = mid & (res <= max(0.06, 2.5 * float(np.median(res[use]))))
        if nxt.sum() < 6 or (nxt == use).all():
            break
        use = nxt
    down = veil.get("veil") == "down"
    if (k <= 0) == down:
        return None
    lin = np.clip(k * ys + d, 0, 1)
    ok = have & (np.abs(alpha - lin) <= 0.12)
    prof = np.where(ok, alpha, lin).astype(np.float32)
    prof = cv2.medianBlur(prof.reshape(-1, 1), 5).ravel()
    w = np.where(ok, 1.0, 0.3)
    prof = _pava(prof, w) if down else _pava(prof[::-1], w[::-1])[::-1]
    strong = have & (alpha > 0.3)
    if strong.sum() < 3:
        return None
    color = np.clip((ic[strong] * wt[strong, None]).sum(0) / max(float((alpha[strong] * wt[strong]).sum()), 1e-6), 0, 1)
    return {"alpha": np.ascontiguousarray(prof, np.float32), "color": color.astype(np.float32), "direction": veil["veil"],
            "ramp": [round(float(-d / k) - vy0, 1), round(float((1 - d) / k) - vy0, 1)], "rows": int(have.sum())}


def _unveil(img, bad, vbox, est):
    """Schleier wegrechnen: Bild, wie es ohne ihn aussähe; wo er zu dicht ist, gilt nichts als gemessen."""
    x0, y0, x1, y1 = vbox
    a = est["alpha"][:, None, None]
    out, bad = img.copy(), bad.copy()
    out[y0:y1, x0:x1] = np.clip((img[y0:y1, x0:x1] - a * est["color"]) / np.maximum(1 - a, 1e-3), 0, 1)
    bad[y0:y1, x0:x1] |= (est["alpha"] > VEIL_MAX)[:, None]
    return out, bad


def _fill_holes(m):
    h, w = m.shape
    ff = np.zeros((h + 2, w + 2), np.uint8)
    ff[1:-1, 1:-1] = m
    cv2.floodFill(ff, None, (0, 0), 2)
    return ff[1:-1, 1:-1] != 2


def icon_shapes(src, order, boxes):
    """Form gleicher Icons, die auf verschiedenen Untergründen liegen: Pixel, die in allen Instanzen gleich sind,
    gehören zum Icon (und sind deckend), der Rest ist Untergrund. So bleibt kein Rest des Untergrunds am Icon."""
    out = {}
    for g in _instance_groups(order, kinds=("slot",)):
        crops = []
        for n in g:
            x0, y0, x1, y1 = boxes[n["id"]]
            img, bad = src(n)
            if bad[y0:y1, x0:x1].mean() < 0.2:
                crops.append(srgb_to_lab(img[y0:y1, x0:x1]))
        if len(crops) < 2 or len({c.shape for c in crops}) != 1:
            continue
        st = np.stack(crops)
        med = np.median(st, axis=0)
        d = np.sqrt(((st - med) ** 2).sum(-1))
        dev = np.sort(d, axis=0)[-2] if len(crops) > 2 else d.max(axis=0)      # ein Ausreisser darf abweichen
        same = dev < ICON_SAME
        if same.mean() > 0.97:                 # gleiche Untergründe: nichts zu trennen
            continue
        m = cv2.morphologyEx(same.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        k, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        if k <= 1:
            continue
        pts = cv2.findNonZero((lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8))
        keep = np.zeros(m.shape, np.uint8)
        cv2.fillConvexPoly(keep, cv2.convexHull(pts), 1)      # Abzeichen sind gewölbt (Kreis, Raute, Schild)
        keep = keep.astype(bool)
        if keep.sum() < 0.12 * keep.size:
            continue
        for n in g:
            if boxes[n["id"]][2] - boxes[n["id"]][0] == keep.shape[1] and boxes[n["id"]][3] - boxes[n["id"]][1] == keep.shape[0]:
                out[n["id"]] = keep
    return out


def halo_masks(src, order, boxes, foot):
    """Loch, das ein Container in die Bausteine unter ihm schneidet: seine Form plus Hof (Schein, weiche Kante).
    Kommt die Komponente mehrfach vor, zählt im Hof nur, was in allen Instanzen gleich ist: das gehört zur
    Komponente. Was sich unterscheidet (z. B. der andersfarbige Rahmen der Karte darunter), bleibt unten."""
    if not HALO:
        return dict(foot)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * HALO + 1, 2 * HALO + 1))
    out = {i: cv2.dilate(f.astype(np.uint8), k).astype(bool) for i, f in foot.items()}
    for g in _instance_groups(order, by_variant=True):
        crops = []
        for n in g:
            x0, y0, x1, y1 = boxes[n["id"]]
            img, bad = src(n)
            if bad[y0:y1, x0:x1].mean() < 0.2:
                crops.append(srgb_to_lab(img[y0:y1, x0:x1]))
        if len(crops) < 2 or len({c.shape for c in crops}) != 1:
            continue
        st = np.stack(crops)
        d = np.sqrt(((st - np.median(st, axis=0)) ** 2).sum(-1))
        dev = np.sort(d, axis=0)[-2] if len(crops) > 2 else d.max(axis=0)
        same = cv2.morphologyEx((dev < ICON_SAME).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
        for n in g:
            f = foot[n["id"]]
            if f.shape == same.shape:
                out[n["id"]] = f | (out[n["id"]] & same)
    return out


# ---------------------------------------------------------------- 1 Zerlegen

def decompose(ref, plate, scene, params):
    """Exakte Zerlegung in Ebenen. Gibt (layers, canvas) zurück; canvas = alle Ebenen übereinander.
    Bausteine dürfen über den Bildrand und über ihr Schnittrechteck (clip) hinausragen: gearbeitet wird auf einem
    erweiterten Feld, gemessen und gemalt nur im sichtbaren Teil."""
    H0, W0 = ref.shape[:2]
    order = [n for n in paint_order(scene) if n["kind"] != "group"]
    raw = {n["id"]: _pbox(n, params, W0, H0, clamp=False) for n in order}
    over = max([0] + [max(-b[0], -b[1], b[2] - W0, b[3] - H0) for b in raw.values()])
    P = over + ALIGN_MAX + 2 if over > 0 else 0
    if P:
        ref = np.pad(ref, ((P, P), (P, P), (0, 0)), mode="edge")
        plate = np.pad(plate, ((P, P), (P, P), (0, 0)), mode="edge")
    H, W = ref.shape[:2]
    outside = np.ones((H, W), bool)
    outside[P:P + H0, P:P + W0] = False
    boxes = {i: (max(0, b[0] + P), max(0, b[1] + P), min(W, b[2] + P), min(H, b[3] + P)) for i, b in raw.items()}
    clips = clip_rects(scene)
    pos = {n["id"]: k for k, n in enumerate(order)}
    regroup(ref, order, boxes)

    def vis_of(nid):
        x0, y0, x1, y1 = boxes[nid]
        v = np.ones((y1 - y0, x1 - x0), bool)
        c = clips.get(nid)
        if c is not None:
            v[:] = False
            cx0, cy0, cx1, cy1 = (c[0] + P - x0, c[1] + P - y0, c[2] + P - x0, c[3] + P - y0)
            v[max(0, cy0):max(0, cy1), max(0, cx0):max(0, cx1)] = True
        return v

    # Schleier: von oben nach unten wegrechnen; jeder Baustein wird in dem Bild gemessen, das ohne die
    # Schleier über ihm entstünde
    veils = [n for n in order if n["kind"] == "slot" and n.get("veil")]
    vboxes = [boxes[v["id"]] for v in veils]
    levels, ests = [(len(order), ref, outside)], {}
    for v in sorted(veils, key=lambda n: pos[n["id"]], reverse=True):
        est = estimate_veil(levels[-1][1], scene, order, boxes, v, vboxes, outside)
        if est is None:
            continue
        ests[v["id"]] = est
        img, bad = _unveil(levels[-1][1], levels[-1][2], boxes[v["id"]], est)
        levels.append((pos[v["id"]], img, bad))

    def src(n):
        k = pos[n["id"]]
        for idx, img, bad in reversed(levels):
            if idx > k:
                return img, bad
        return levels[0][1], levels[0][2]

    inks = {n["id"]: ink_mask(src(n)[0], boxes[n["id"]], W, H) for n in order if n["kind"] == "text"}
    # Grundfläche je Container: seine Form (Hülle der Kanten), nicht die Box mit Rand. Was im Rand um die Form
    # liegt, gehört weiter dem Baustein darunter (sonst wandert dessen Textur in die Ränder der Kinder).
    foot = {n["id"]: footprint(src(n)[0], n, boxes[n["id"]], params) for n in order if n["kind"] in ("panel", "bar")}
    consensus(order, boxes, foot)
    icons = icon_shapes(src, order, boxes)
    halos = halo_masks(src, order, boxes, foot)
    rings = {i: cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) for i, m in icons.items()}
    # Lochmaske je Baustein: alles, was später gemalt wird und ihn überdeckt
    above = np.zeros((H, W), bool)
    holes = {}
    halo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * HALO + 1, 2 * HALO + 1))
    cover = np.zeros((H, W), bool)             # Boxen der später gemalten Bausteine
    for n in reversed(order):
        nid = n["id"]
        x0, y0, x1, y1 = boxes[nid]
        holes[nid] = above[y0:y1, x0:x1].copy()
        if HALO and holes[nid].any():
            # schmale Stege zwischen den Höfen (Lücken zwischen Karten) zählen mit, soweit ein Baustein sie abdeckt
            X0, Y0, X1, Y1 = max(0, x0 - 2 * HALO), max(0, y0 - 2 * HALO), min(W, x1 + 2 * HALO), min(H, y1 + 2 * HALO)
            cl = cv2.morphologyEx(above[Y0:Y1, X0:X1].astype(np.uint8), cv2.MORPH_CLOSE, halo).astype(bool)
            holes[nid] |= (cl & cover[Y0:Y1, X0:X1])[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
        vis = vis_of(nid)
        if n["kind"] != "text" and nid not in rings and nid not in ests:      # diese Ebenen decken ihre ganze Box ab
            cover[y0:y1, x0:x1] |= vis
        if n["kind"] == "text":
            above[y0:y1, x0:x1] |= inks[nid][y0:y1, x0:x1] & vis
        elif nid in foot:
            # mit Hof: Schein und Kantenreste um die Form gehören dem Baustein selbst, nicht dem darunter
            above[y0:y1, x0:x1] |= halos[nid] & vis
        elif nid in rings:
            above[y0:y1, x0:x1] |= rings[nid] & vis
        elif nid in ests:
            pass                                 # Schleier: die Bausteine darunter scheinen durch
        else:
            above[y0:y1, x0:x1] |= vis
    canvas = plate.copy()
    layers = []
    for n in order:
        nid, k = n["id"], n["kind"]
        x0, y0, x1, y1 = boxes[nid]
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        img, bad = src(n)
        vis = vis_of(nid)
        obs, bg = img[y0:y1, x0:x1], canvas[y0:y1, x0:x1]
        hole = holes[nid] | bad[y0:y1, x0:x1] | ~vis
        fg, a = matte(obs, bg)
        if k == "text":
            a = np.where(inks[nid][y0:y1, x0:x1], a, 0)
            fg = np.where(a[..., None] > 0, fg, obs)
        opaque = k == "slot" and n.get("slot_kind") in OPAQUE_SLOTS and nid not in ests and nid not in icons
        shape = None
        if nid in icons:
            a = np.where(icons[nid], 1.0, np.where(rings[nid], a, 0)).astype(np.float32)
            fg = np.where(icons[nid][..., None], obs, fg)
        elif opaque:
            shape = np.ones(a.shape, bool)
        elif k in ("panel", "bar"):
            shape = foot[nid]
        if shape is not None:
            a = np.where(shape, 1.0, a).astype(np.float32)
            fg = np.where(shape[..., None], obs, fg)
        # Löcher: Deckung nur innerhalb der Form, Farbe aus der Umgebung
        a = np.where(hole & ~(shape if shape is not None else np.zeros(a.shape, bool)), 0, a).astype(np.float32)
        fg = _inpaint(fg, hole & (a > 0))
        c = clips.get(nid)
        layer = {"id": nid, "kind": k, "node": n, "box": [x0 - P, y0 - P, x1 - P, y1 - P], "rgb": fg, "a": a, "valid": ~hole,
                 "shape": shape if k in ("panel", "bar") else None,
                 "opaque": bool(opaque), "bg": bg.copy(), "obs": obs.copy(), "clip": list(c) if c is not None else None}
        if nid in ests:
            layer["veil"] = ests[nid]
        layers.append(layer)
        comp = a[..., None] * fg + (1 - a[..., None]) * bg
        canvas[y0:y1, x0:x1] = np.where(vis[..., None], comp, bg)
    return layers, canvas[P:P + H0, P:P + W0]


# ---------------------------------------------------------------- 2 Teilen

def clean_rings(layers, sigma=RING_SIGMA):
    """Hof eines Containers glätten: Um die feste Form bleibt nur der weiche Schein (Schatten, Leuchten).
    Die feine Zeichnung der Fläche darunter, die beim Herausrechnen im Hof gelandet ist, fällt heraus und wird
    danach von der Fläche darunter wieder aufgenommen (compensate)."""
    for l in layers:
        sh = l.get("shape")
        if sh is None or not sh.any() or sh.all():
            continue
        sh = cv2.dilate(sh.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)     # Kantenglättung der Form bleibt
        out = (~sh).astype(np.float32)
        a = l["a"] * out
        wsum = np.maximum(cv2.GaussianBlur(out, (0, 0), sigma), 1e-4)
        a_s = cv2.GaussianBlur(a, (0, 0), sigma) / wsum
        pm = cv2.GaussianBlur(l["rgb"] * a[..., None], (0, 0), sigma) / wsum[..., None]
        a_s = np.where(a_s < 0.04, 0, a_s)
        rgb_s = np.clip(pm / np.maximum(a_s[..., None], 1e-3), 0, 1)
        keep = sh | (a <= 0)                       # Löcher im Hof (dort liegt etwas anderes darüber) bleiben leer
        l["a"] = np.where(keep, l["a"], a_s).astype(np.float32)
        l["rgb"] = np.where((sh | (l["a"] <= 0))[..., None], l["rgb"], rgb_s).astype(np.float32)


def _lum(l):
    return (l["rgb"] @ np.array([0.299, 0.587, 0.114], np.float32)) * l["a"]


def _warp(arr, shape, dx, dy, interp=cv2.INTER_CUBIC, fill=0.0):
    """arr um (dx, dy) (auch Bruchteile von Pixeln) verschoben in ein Feld der Grösse shape legen."""
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    src = arr.astype(np.float32)
    out = cv2.warpAffine(src, M, (shape[1], shape[0]), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=fill)
    return out


def _gray(l):
    """Kantenbild des Ausschnitts (farbunabhängig): so lassen sich auch Varianten anderer Farbe ausrichten."""
    g = l["obs"] @ np.array([0.299, 0.587, 0.114], np.float32)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    e = np.sqrt(gx * gx + gy * gy)
    return np.clip(e / max(float(np.percentile(e, 97)), 1e-3), 0, 1) * 0.5


def _shift_to(ref_l, l):
    """Versatz (dx, dy), mit dem l deckungsgleich auf ref_l liegt: erst ganze Pixel, dann Viertelpixel.
    Verglichen werden die Ausschnitte der Vorlage; grosse Abweichungen (anderer Text, anderes Icon) sind gedeckelt."""
    A, B = _gray(ref_l), _gray(l)
    h, w = min(A.shape[0], B.shape[0]), min(A.shape[1], B.shape[1])
    lim = min(ALIGN_MAX, max(2, w // 4), max(2, h // 4))
    best = (1e9, 0, 0)
    for dy in range(-lim, lim + 1):
        for dx in range(-lim, lim + 1):
            ax0, ay0, bx0, by0 = max(0, dx), max(0, dy), max(0, -dx), max(0, -dy)
            ww, hh = w - abs(dx), h - abs(dy)
            e = float(np.minimum(np.abs(A[ay0:ay0 + hh, ax0:ax0 + ww] - B[by0:by0 + hh, bx0:bx0 + ww]), ALIGN_CAP).mean())
            if e < best[0]:
                best = (e, dx, dy)
    e0, ix, iy = best
    fine = (e0, float(ix), float(iy))
    if not SUBPIXEL:
        return fine[1], fine[2], fine[0]
    ones = np.ones(B.shape, np.float32)
    for fy in np.arange(-0.75, 0.76, 0.25):
        for fx in np.arange(-0.75, 0.76, 0.25):
            if fx == 0 and fy == 0:
                continue
            Bw = _warp(B, A.shape, ix + fx, iy + fy, cv2.INTER_CUBIC)
            m = _warp(ones, A.shape, ix + fx, iy + fy, cv2.INTER_LINEAR) > 0.99
            e = float(np.minimum(np.abs(A - Bw), ALIGN_CAP)[m].mean())
            if e < fine[0] - 1e-5:
                fine = (e, ix + fx, iy + fy)
    return fine[1], fine[2], fine[0]


def _place(arr, shape, dx, dy, fill=0.0):
    """arr um (dx, dy) verschoben in ein Feld der Grösse shape legen (Bruchteile: neu abgetastet)."""
    if arr.dtype == bool:
        return _warp(arr.astype(np.float32), shape, dx, dy, cv2.INTER_LINEAR, 0.0) > 0.99
    if float(dx).is_integer() and float(dy).is_integer():
        dx, dy = int(dx), int(dy)
        out = np.full(shape + arr.shape[2:], fill, arr.dtype)
        h, w = shape
        sx0, sy0 = max(0, -dx), max(0, -dy)
        tx0, ty0 = max(0, dx), max(0, dy)
        ww, hh = min(arr.shape[1] - sx0, w - tx0), min(arr.shape[0] - sy0, h - ty0)
        if ww > 0 and hh > 0:
            out[ty0:ty0 + hh, tx0:tx0 + ww] = arr[sy0:sy0 + hh, sx0:sx0 + ww]
        return out
    return np.clip(_warp(arr, shape, dx, dy, cv2.INTER_CUBIC if arr.ndim == 3 else cv2.INTER_LINEAR, fill), 0, 1)


def _to_core(arr, w0, h0, L, R, T, B, fill=0.0):
    """Instanz auf die Kerngrösse (w0, h0) bringen: Ränder unverändert, Mitte auf den Mittelstreifen gemittelt."""
    h, w = arr.shape[:2]
    a = arr.astype(np.float32)

    def squeeze(x, n, lo, hi, axis):
        if x.shape[axis] == n:
            return x
        idx = [slice(None)] * x.ndim
        idx[axis] = slice(0, lo)
        first = x[tuple(idx)]
        idx[axis] = slice(x.shape[axis] - hi, x.shape[axis])
        last = x[tuple(idx)]
        idx[axis] = slice(lo, x.shape[axis] - hi)
        mid = x[tuple(idx)]
        c = n - lo - hi
        size = (c, mid.shape[0]) if axis == 1 else (mid.shape[1], c)
        mid = cv2.resize(mid, size, interpolation=cv2.INTER_AREA)
        if mid.ndim < x.ndim:
            mid = mid[..., None]
        return np.concatenate([first, mid, last], axis=axis)
    a = squeeze(a, w0, L, R, 1)
    a = squeeze(a, h0, T, B, 0)
    return a


def expand(tex, w, h):
    """Geteilte Textur auf Instanzgrösse bringen (9-Slice wie in Roblox: Ränder fest, Mitte gestreckt)."""
    rgb, a = tex["rgb"], tex["a"]
    h0, w0 = a.shape
    sl = tex.get("slice")
    if (w, h) == (w0, h0) or not sl:
        return rgb, a
    L, T, R, B = sl["left"], sl["top"], w0 - sl["right"], h0 - sl["bottom"]

    def stretch(x, n, lo, hi, axis):
        if x.shape[axis] == n:
            return x
        idx = [slice(None)] * x.ndim
        idx[axis] = slice(0, lo)
        first = x[tuple(idx)]
        idx[axis] = slice(x.shape[axis] - hi, x.shape[axis])
        last = x[tuple(idx)]
        idx[axis] = slice(lo, x.shape[axis] - hi)
        mid = x[tuple(idx)]
        c = max(1, n - lo - hi)
        size = (c, mid.shape[0]) if axis == 1 else (mid.shape[1], c)
        mid = cv2.resize(mid, size, interpolation=cv2.INTER_LINEAR)
        if mid.ndim < x.ndim:
            mid = mid[..., None]
        return np.concatenate([first, mid, last], axis=axis)
    out = []
    for x in (rgb, a):
        x = stretch(x, w, L, R, 1)
        x = stretch(x, h, T, B, 0)
        out.append(x)
    return out[0], out[1]


def _merge(group, slice_mode=False):
    """Instanzen zu einer Textur: Median je Pixel über die gültigen (nicht überdeckten) Pixel.
    slice_mode: verschieden grosse Instanzen als 9-Slice (Ränder deckungsgleich, Mitte gestreckt)."""
    ws, hs = [l["a"].shape[1] for l in group], [l["a"].shape[0] for l in group]
    slx, sly = slice_mode and max(ws) - min(ws) > 1, slice_mode and max(hs) - min(hs) > 1
    w0 = min(ws) if slx else group[0]["a"].shape[1]
    h0 = min(hs) if sly else group[0]["a"].shape[0]
    L = (w0 - SLICE_C) // 2 if slx else 0
    R = w0 - SLICE_C - L if slx else 0
    T = (h0 - SLICE_C) // 2 if sly else 0
    B = h0 - SLICE_C - T if sly else 0
    core = []
    for l in group:
        if slx or sly:
            wl = w0 if slx else l["a"].shape[1]
            hl = h0 if sly else l["a"].shape[0]
            core.append({"obs": _to_core(l["obs"], wl, hl, L, R, T, B),
                         "rgb": _to_core(l["rgb"], wl, hl, L, R, T, B), "a": _to_core(l["a"][..., None], wl, hl, L, R, T, B)[..., 0],
                         "valid": _to_core(l["valid"][..., None].astype(np.float32), wl, hl, L, R, T, B)[..., 0] > 0.999})
        else:
            core.append(l)
    base = core[0]
    shape = (h0, w0)
    stack_rgb, stack_a, stack_v, shifts = [], [], [], []
    for c in core:
        dx, dy, _ = (0, 0, 0.0) if (c is base or (slx and sly)) else _shift_to(base, c)
        if slx:
            dx = 0
        if sly:
            dy = 0
        shifts.append((dx, dy))
        stack_rgb.append(_place(c["rgb"], shape, dx, dy))
        stack_a.append(_place(c["a"], shape, dx, dy))
        stack_v.append(_place(c["valid"], shape, dx, dy, fill=False))
    rgb, a, v = np.stack(stack_rgb), np.stack(stack_a), np.stack(stack_v)
    cnt = v.sum(0)
    none = cnt == 0
    vv = v | none[None]
    with np.errstate(all="ignore"):
        med_rgb = np.nanmedian(np.where(vv[..., None], rgb, np.nan), axis=0)
        med_a = np.nanmedian(np.where(vv, a, np.nan), axis=0)
    tex = {"rgb": med_rgb.astype(np.float32), "a": med_a.astype(np.float32), "seen_mask": cnt > 0,
           "seen": round(float(((cnt > 0) | (med_a < 0.05)).mean()), 4)}
    if slx or sly:
        tex["slice"] = {"left": L if slx else 0, "top": T if sly else 0,
                        "right": (L + SLICE_C) if slx else w0, "bottom": (T + SLICE_C) if sly else h0}
    return tex, shifts


def _member_fidelity(tex, l, shift, de_ok=MERGE_DE):
    """Wie gut gibt die geteilte Textur diese Instanz wieder? Verglichen wird das Ergebnis auf dem Untergrund
    der Instanz (geteilte Textur darüber gegen eigene Ebene darüber), nur auf sichtbaren Pixeln."""
    h, w = l["a"].shape
    dx, dy = shift
    if tex.get("slice"):
        rgb, a = expand(tex, w, h)
    else:
        rgb = _place(tex["rgb"], (h, w), -dx, -dy)
        a = _place(tex["a"], (h, w), -dx, -dy)
    own = l["a"][..., None] * l["rgb"] + (1 - l["a"][..., None]) * l["bg"]
    got = a[..., None] * rgb + (1 - a[..., None]) * l["bg"]
    m = l["valid"] & ((l["a"] > 0.05) | (a > 0.05))
    if m.sum() < 20:
        return 1.0
    de = delta_e(srgb_to_lab(got), srgb_to_lab(own))
    return float((de[m] < de_ok).mean())


def _cluster(instances, same_size=False, strict=False):
    """Gierig gruppieren: eine Instanz kommt nur dazu, wenn die gemeinsame Textur alle Mitglieder gut wiedergibt.
    Zuerst als gleich grosse Stücke (Messtoleranz der Boxen), sonst als 9-Slice."""
    clusters = []
    for l in instances:
        for c in clusters:
            trial = c["members"] + [l]
            hs = [m["a"].shape[0] for m in trial]
            ws = [m["a"].shape[1] for m in trial]
            dw, dh = max(ws) - min(ws), max(hs) - min(hs)
            modes = []
            if not c.get("sliced") and dw <= SIZE_TOL and dh <= SIZE_TOL:
                modes.append(False)
            if not same_size and max(dw, dh) > 1 and min(ws) >= SLICE_C + 8 and min(hs) >= SLICE_C + 8:
                modes.append(True)
            done = False
            for mode in modes:
                tex, shifts = _merge(trial, mode)
                fid = [_member_fidelity(tex, m, s, STRICT_DE if strict else MERGE_DE) for m, s in zip(trial, shifts)]
                if min(fid) >= (STRICT_MIN if strict else MERGE_MIN):
                    c.update(members=trial, tex=tex, shifts=shifts, fid=fid, sliced=bool(tex.get("slice")))
                    done = True
                    break
            if done:
                break
        else:
            clusters.append({"members": [l], "tex": {"rgb": l["rgb"], "a": l["a"], "seen_mask": l["valid"],
                                                     "seen": round(float((l["valid"] | (l["a"] < 0.05)).mean()), 4)},
                             "shifts": [(0, 0)], "fid": [1.0]})
    return clusters


def share(layers):
    """Ebenen gruppieren. Gibt Texturen zurück: [{name, component, variant, rgb, a, slice?, uses:[{id, x, y, w, h}]}]."""
    comp_inst, order = {}, []
    for l in layers:
        n = l["node"]
        if n.get("component") and (l["kind"] == "panel" or (l["kind"] == "slot" and min(l["a"].shape) >= 8)):
            key = (n["component"], n.get("variant", ""), l["kind"])
            if key not in comp_inst:
                comp_inst[key] = []
                order.append(("comp", key))
            comp_inst[key].append(l)
        elif l["kind"] == "slot" and min(l["a"].shape) >= 8 and not l.get("veil"):
            key = ("__slot__", n.get("slot_kind", "icon"))
            if key not in comp_inst:
                comp_inst[key] = []
                order.append(("slot", key))
            comp_inst[key].append(l)
        else:
            order.append(("single", l))
    textures, used = [], {}

    def uniq(base):
        k = used.get(base, 0)
        used[base] = k + 1
        return base if k == 0 else f"{base}-{k + 1}"

    def use(l, shift=(0, 0)):
        u = {"id": l["id"], "x": round(l["box"][0] - shift[0], 2), "y": round(l["box"][1] - shift[1], 2),
             "w": l["a"].shape[1], "h": l["a"].shape[0]}
        if l.get("clip"):
            u["clip"] = l["clip"]
        return u
    for kind, item in order:
        if kind == "single":
            l = item
            name = {"text": "text", "bar": "bar"}.get(l["kind"], l["node"].get("slot_kind", l["kind"])) + "-" + l["id"]
            t = {"name": name, "component": None, "variant": "", "kind": l["kind"], "rgb": l["rgb"], "a": l["a"], "uses": [use(l)],
                 "seen_mask": l["valid"], "seen": round(float((l["valid"] | (l["a"] < 0.05)).mean()), 4)}
            if l.get("veil"):
                # Schleier als reiner Verlauf (eine Farbe, Deckung je Zeile): so ist er nativ baubar und wiederverwendbar
                est = l["veil"]
                ideal = {"rgb": np.broadcast_to(est["color"], l["rgb"].shape).astype(np.float32).copy(),
                         "a": np.repeat(est["alpha"][:, None], l["a"].shape[1], axis=1).astype(np.float32)}
                f = _member_fidelity(ideal, l, (0, 0))
                if f >= MERGE_MIN:
                    t.update(ideal, name="Veil-" + l["id"], component="Veil", member_fidelity=[round(f, 4)],
                             veil={"color": [round(float(c), 4) for c in est["color"]], "ramp": est["ramp"],
                                   "direction": est["direction"]})
            textures.append(t)
        elif kind == "slot":
            sk = item[1]
            for c in _cluster(comp_inst[item], same_size=True, strict=True):
                g = c["members"]
                tex = dict(c["tex"])
                tex.pop("slice", None)
                textures.append({"name": uniq(("Icon-" if sk == "icon" else "Image-") + g[0]["id"]),
                                 "component": "Icon" if sk == "icon" else "Image", "variant": "", "kind": "slot", **tex,
                                 "member_fidelity": [round(f, 4) for f in c["fid"]],
                                 "uses": [dict(use(l, s), w=tex["a"].shape[1], h=tex["a"].shape[0]) for l, s in zip(g, c["shifts"])]})
        else:
            comp, var, lk = item
            for c in _cluster(comp_inst[item], same_size=lk == "slot"):
                t = {"name": uniq(comp + ("-" + var if var else "")), "component": comp, "variant": var, "kind": lk, **c["tex"],
                     "member_fidelity": [round(f, 4) for f in c["fid"]]}
                sh0 = c["members"][0].get("shape")
                if sh0 is not None and sh0.shape == t["a"].shape:
                    t["shape"] = sh0
                if t.get("slice"):
                    sl = t["slice"]
                    full_w, full_h = sl["right"] == t["a"].shape[1], sl["bottom"] == t["a"].shape[0]
                    t["uses"] = [dict(use(l, (s[0] if full_w else 0, s[1] if full_h else 0)),
                                      w=t["a"].shape[1] if full_w else l["a"].shape[1],
                                      h=t["a"].shape[0] if full_h else l["a"].shape[0]) for l, s in zip(c["members"], c["shifts"])]
                else:
                    t["uses"] = [dict(use(l, s), w=c["tex"]["a"].shape[1], h=c["tex"]["a"].shape[0]) for l, s in zip(c["members"], c["shifts"])]
                textures.append(t)
    return textures


# ---------------------------------------------------------------- 3 Zusammensetzen und messen

def assemble(plate, layers, textures):
    """Nur aus den (geteilten) Texturen in Mal-Reihenfolge zusammensetzen."""
    H, W = plate.shape[:2]
    by_id = {u["id"]: (t, u) for t in textures for u in t["uses"]}
    out = plate.copy()
    for l in layers:
        t, u = by_id[l["id"]]
        rgb, a = expand(t, u["w"], u["h"])
        _over(out, rgb, a, int(round(u["x"])), int(round(u["y"])), u.get("clip"))   # Roblox: Offsets sind ganze Pixel
    return out


def compensate(ref, layers, textures, plate=None, tau=0.6, tau_plate=0.12):
    """Einmalige Bausteine gleichen aus, was geteilte Texturen über ihnen nicht genau treffen: Wo das, was darüber
    liegt, noch durchscheint (Höfe, weiche Kanten, Schleier), wird ihre Farbe so bestimmt, dass alles zusammen
    wieder die Vorlage ergibt. Von oben nach unten; geteilte Texturen bleiben unverändert."""
    H, W = ref.shape[:2]
    by_id = {u["id"]: (t, u) for t in textures for u in t["uses"]}
    C = np.zeros((H, W, 3), np.float32)          # was über dem aktuellen Baustein schon gemalt ist (vorgewichtet)
    T = np.ones((H, W), np.float32)              # wie viel von darunter noch durchscheint
    changed = 0
    for l in reversed(layers):
        t, u = by_id[l["id"]]
        x, y = int(round(u["x"])), int(round(u["y"]))
        rgb, a = expand(t, u["w"], u["h"])
        box = [x, y, x + a.shape[1], y + a.shape[0]]
        if u.get("clip"):
            c = u["clip"]
            box = [max(box[0], c[0]), max(box[1], c[1]), min(box[2], c[2]), min(box[3], c[3])]
        cut = _cut(box, W, H)
        if cut is None:
            continue
        im = cut[0]
        ly = (slice(im[0].start - y, im[0].stop - y), slice(im[1].start - x, im[1].stop - x))
        if COMPENSATE == "all" and len(t["uses"]) == 1 and not t.get("slice") and not t.get("veil"):
            m = (a[ly] >= 0.99) & (T[im] > tau)
            if m.any():
                want = np.clip((ref[im] - C[im]) / np.maximum(T[im][..., None], 1e-3), 0, 1)
                new = np.where(m[..., None], np.round(want * 255) / 255, t["rgb"][ly])
                changed += int((np.abs(new - t["rgb"][ly]).max(-1) > 1e-3).sum())
                t["rgb"] = t["rgb"].copy()
                t["rgb"][ly] = new
                rgb = t["rgb"]
        C[im] += (T[im] * a[ly])[..., None] * rgb[ly]
        T[im] *= 1 - a[ly]
    if plate is not None and COMPENSATE != "none":   # der Hintergrund ist die unterste einmalige Fläche
        m = T > tau_plate
        want = np.clip((ref - C) / np.maximum(T[..., None], 1e-3), 0, 1)
        plate[m] = np.round(want[m] * 255) / 255
    return changed


def _over(canvas, rgb, a, x, y, clip=None):
    H, W = canvas.shape[:2]
    fx, fy = x - np.floor(x), y - np.floor(y)
    x, y = int(np.floor(x)), int(np.floor(y))
    if fx > 1e-3 or fy > 1e-3:
        shape = (a.shape[0] + 1, a.shape[1] + 1)
        pm = _warp(rgb * a[..., None], shape, fx, fy, cv2.INTER_CUBIC)
        a = np.clip(_warp(a, shape, fx, fy, cv2.INTER_CUBIC), 0, 1)
        rgb = np.clip(pm / np.maximum(a[..., None], 1e-4), 0, 1)
    h, w = a.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if clip is not None:
        x0, y0, x1, y1 = max(x0, clip[0]), max(y0, clip[1]), min(x1, clip[2]), min(y1, clip[3])
    if x1 <= x0 or y1 <= y0:
        return
    r = rgb[y0 - y:y1 - y, x0 - x:x1 - x]
    al = a[y0 - y:y1 - y, x0 - x:x1 - x, None]
    canvas[y0:y1, x0:x1] = al * r + (1 - al) * canvas[y0:y1, x0:x1]


def fidelity(ref, img, mask=None):
    de = delta_e(srgb_to_lab(ref), srgb_to_lab(img))
    d = de[mask] if mask is not None else de.ravel()
    if d.size == 0:
        return None
    return {"fidelity": round(float((d < config.DE_OK).mean()), 4), "mean_de": round(float(d.mean()), 3),
            "p99_de": round(float(np.percentile(d, 99)), 2), "pixels": int(d.size)}


def _quantize(t):
    """So wie die PNG-Datei die Textur speichert (8 Bit), damit die Messung dem Export entspricht."""
    rgb = np.round(np.clip(t["rgb"], 0, 1) * 255) / 255
    a = np.round(np.clip(t["a"], 0, 1) * 255) / 255
    return rgb.astype(np.float32), a.astype(np.float32)


def functional_layers(textures, adir, log=print):
    """Bausteine, die sich per Code genau genug nachbauen lassen, werden zu funktionalen Ebenen
    (Grund, Füllung mit Wert, Punktraster, Rahmen). Die Textur des Bausteins wird für das Zusammensetzen
    durch die neu gezeichnete Fassung ersetzt; die herausgelöste bleibt als Datei daneben liegen.
    Was die Schwelle nicht erreicht (Figuren, Karten, gemalte Flächen), bleibt ein herausgelöstes Bild.
    Varianten einer Komponente werden gemeinsam entschieden, damit alle denselben Aufbau haben:
    der Median muss die Schwelle erreichen, keine Variante darf mehr als 2 Punkte darunter liegen."""
    from . import layers as L
    cand = []
    for t in textures:
        if t["kind"] not in ("panel", "bar") or t.get("slice") or t.get("veil") or t.get("seen", 1.0) < LAYER_SEEN:
            continue
        h, w = t["a"].shape
        if w * h > 200000 or w < 24 or h < 16:
            continue
        tex = np.dstack([t["rgb"], t["a"]]).astype(np.float32) * 255.0
        seen = t.get("seen_mask")
        seen = np.ones((h, w), bool) if seen is None or seen.shape != (h, w) else seen.astype(bool)
        best = None
        # Balken zuerst als Kapsel (runde Enden, Glanzpunkt), sonst wie alle anderen als Viereck; das bessere gilt
        for fitter in ((L.fit_bar, L.fit) if t["kind"] == "bar" else (L.fit,)):
            try:
                model = fitter(tex, seen)
                if model is None:
                    continue
                comp = L.composite(model)
                strict, _ = L.compare(comp, tex, seen)
                soft, _ = L.compare(comp, tex, seen, soft=1.0)
            except Exception as e:                               # nicht jede Form passt: dann bleibt das Bild
                log(f"[components] Ebenen {t['name']}: nicht messbar ({type(e).__name__})")
                continue
            # weich zählt mindestens so viel wie streng: der Weichzeichner zieht bei kleinen Bausteinen mit viel
            # verdeckter Fläche (Textloch) deren Reste herein, obwohl jeder sichtbare Pixel stimmt
            sf = max(soft["fidelity"], strict["fidelity"])
            if best is None or sf > best["soft"]:
                best = {"t": t, "model": model, "comp": comp, "strict": strict["fidelity"], "soft": sf}
        if best:
            cand.append(best)
    groups = {}
    for c in cand:
        groups.setdefault(c["t"]["component"] or c["t"]["name"], []).append(c)
    done = []
    for key, cs in groups.items():
        so, st = [c["soft"] for c in cs], [c["strict"] for c in cs]
        ok = (float(np.median(so)) >= LAYER_MIN and min(so) >= LAYER_MIN - 0.02
              and float(np.median(st)) >= LAYER_MIN_STRICT and min(st) >= LAYER_MIN_STRICT - 0.02)
        for c in cs:
            t, model = c["t"], c["model"]
            info = {"strict": round(c["strict"], 4), "soft": round(c["soft"], 4)}
            if not ok:
                done.append({"name": t["name"], "accepted": False, **info})
                continue
            exp = L.save_layers(L.export(model), t["name"], adir)
            pat = model.get("pattern")
            info.update({"value": None if L.value_of(model) is None else round(L.value_of(model), 4),
                         "pattern": [round(v, 3) for v in pat["period"]] if pat else None,
                         "layers": [{"name": lay["name"], "role": lay["role"], "file": f"assets/components/layers/{lay['file'].name}",
                                     "size": lay["px"]} for lay in exp["layers"]]})
            t["layered"] = {"export": exp, "info": info}
            t["rgb"], t["a"] = (c["comp"][..., :3] / 255.0).astype(np.float32), (c["comp"][..., 3] / 255.0).astype(np.float32)
            t["rgb"], t["a"] = _quantize(t)
            done.append({"name": t["name"], "accepted": True, **info})
    ok = [d for d in done if d["accepted"]]
    log(f"[components] funktionale Ebenen: {len(ok)} von {len(done)} geprüften Bausteinen per Code nachgebaut"
        + (": " + ", ".join(d["name"] for d in ok) if ok else ""))
    return done


def run(ref, plate, scene, params, out: Path, own_assets: bool, log=print, render=False, name="RefUI"):
    if not own_assets:
        return {"active": False, "reason": "fremde Grafik: keine Komponenten aus der Vorlage"}
    out = Path(out)
    adir = out / "assets" / "components"
    adir.mkdir(parents=True, exist_ok=True)
    H, W = ref.shape[:2]
    plate = component_plate(ref, scene, params)
    layers, exact = decompose(ref, plate, scene, params)
    if HALO:
        clean_rings(layers)
    textures = share(layers)
    for t in textures:
        t["rgb"], t["a"] = _quantize(t)
    # echte Komponenten: Kinder an fester Stelle relativ zur Wurzel (verändert die Platzierung, danach wird gemessen)
    from . import component_design
    plan = component_design.plan(scene, layers, textures) if DESIGN else None
    plate = np.round(plate * 255) / 255
    fixed = compensate(ref, layers, textures, plate)
    (adir / "masks").mkdir(exist_ok=True)
    for t in textures:
        rgba = np.dstack([t["rgb"], t["a"]])
        Image.fromarray((rgba * 255).round().astype(np.uint8), "RGBA").save(adir / f"{t['name']}.png")
        t["file"] = f"assets/components/{t['name']}.png"
        sm = t.get("seen_mask")
        if sm is not None and sm.shape == t["a"].shape and t.get("seen", 1.0) < 0.98:
            # was von dieser Textur in der Vorlage wirklich zu sehen war (der Rest ist verdeckt und nur gefüllt)
            Image.fromarray((sm * 255).astype(np.uint8)).save(adir / "masks" / f"{t['name']}.png")
            t["mask"] = f"assets/components/masks/{t['name']}.png"
        if t.get("shape") is not None:
            Image.fromarray((t["shape"] * 255).astype(np.uint8)).save(adir / "masks" / f"{t['name']}.shape.png")
            t["shape_file"] = f"assets/components/masks/{t['name']}.shape.png"
    Image.fromarray((np.clip(plate, 0, 1) * 255).round().astype(np.uint8)).save(adir / "Background.png")
    layered = functional_layers(textures, adir, log) if LAYERED else []
    img = assemble(np.round(plate * 255) / 255, layers, textures)
    Image.fromarray((np.clip(img, 0, 1) * 255).round().astype(np.uint8)).save(out / "assembled.png")
    de = delta_e(srgb_to_lab(ref), srgb_to_lab(img))
    heat = np.clip(de / 24.0, 0, 1)
    hm = cv2.applyColorMap((heat * 255).astype(np.uint8), cv2.COLORMAP_TURBO)[..., ::-1]
    Image.fromarray(hm).save(out / "assembled-heatmap.png")
    ui = np.zeros((H, W), bool)
    for l in layers:
        c = _cut(l["box"], W, H)
        if c:
            ui[c[0]] |= l["valid"][c[1]] | (l["kind"] != "slot")
    total = fidelity(ref, img)
    res = {"active": True, "total": total, "ui": fidelity(ref, img, ui), "exact": fidelity(ref, exact),
           "layers": len(layers), "textures": len(textures), "components": []}
    by_layer = {l["id"]: l for l in layers}
    comps = {}
    for t in textures:
        m = np.zeros((H, W), bool)
        for u in t["uses"]:
            l = by_layer[u["id"]]
            c = _cut(l["box"], W, H)
            if c:
                m[c[0]] |= (l["valid"] & (l["a"] > 0.5))[c[1]]
        f = fidelity(ref, img, m) if m.any() else None
        t["fidelity"] = f
        if t["component"]:
            comps.setdefault(t["component"], []).append(t)
    for cname, ts in comps.items():
        res["components"].append({"name": cname, "variants": [
            {"variant": t["variant"], "texture": t["file"], "size": [t["a"].shape[1], t["a"].shape[0]], "instances": len(t["uses"]),
             "slice": t.get("slice"), "ids": [u["id"] for u in t["uses"]], "fidelity": (t["fidelity"] or {}).get("fidelity"),
             "mean_de": (t["fidelity"] or {}).get("mean_de")} for t in ts]})
    res["shared"] = {"textures_shared": sum(1 for t in textures if len(t["uses"]) > 1),
                     "instances_shared": sum(len(t["uses"]) for t in textures if len(t["uses"]) > 1),
                     "unique": sum(1 for t in textures if len(t["uses"]) == 1)}
    res["order"] = [l["id"] for l in layers]
    res["texture_list"] = [{"name": t["name"], "file": t["file"], "component": t["component"], "variant": t["variant"],
                            "kind": t["kind"], "slice": t.get("slice"), "size": [int(t["a"].shape[1]), int(t["a"].shape[0])],
                            "instances": len(t["uses"]), "fidelity": (t.get("fidelity") or {}).get("fidelity"),
                            "seen": t.get("seen", 1.0), **({"mask": t["mask"]} if t.get("mask") else {}),
                            **({"shape": t["shape_file"]} if t.get("shape_file") else {}),
                            **({"veil": t["veil"]} if t.get("veil") else {}),
                            **({"layered": t["layered"]["info"]} if t.get("layered") else {})} for t in textures]
    res["layered"] = layered
    res["placement"] = [{"id": u["id"], "texture": t["name"], "x": u["x"], "y": u["y"], "w": int(u["w"]), "h": int(u["h"]),
                         **({"clip": u["clip"]} if u.get("clip") else {})} for t in textures for u in t["uses"]]
    doc, design = build_doc(scene, layers, textures, out, name=name, plan=plan)
    (out / "ui-components.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf8")
    shown = "ui-components.json"
    if design:
        (out / "design").mkdir(exist_ok=True)
        (out / "design" / f"{name}.design.json").write_text(json.dumps(design, indent=1, ensure_ascii=False), encoding="utf8")
        res["design"] = {"file": f"design/{name}.design.json", "components": plan["summary"], "moved": plan["moved"],
                         "instances": len(plan["instances"])}
        # aufgelöst (Komponenten eingesetzt): das zeigt der Renderer, und so prüft es der Validator
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "schema"))
        import design as rui_design  # noqa: E402
        merged, errs = rui_design.resolve(doc, str(out / "ui-components.json"))
        res["design"]["errors"] = errs
        if not errs:
            shown = "ui-components.resolved.json"
            (out / shown).write_text(json.dumps(merged, indent=1, ensure_ascii=False), encoding="utf8")
    if render:
        # Gegenprobe im echten Renderer: dasselbe Dokument, wie es exportiert wird
        from .render import Renderer
        from .imageops import to_float
        r = Renderer("")
        try:
            r.render(out / shown, out / "rendered.png", W, H)
        finally:
            r.close()
        with Image.open(out / "rendered.png") as im_:
            res["rendered"] = fidelity(ref, to_float(im_))
    (out / "components.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf8")
    sheet(textures, out / "components.png")
    log(f"[components] {len(layers)} Ebenen -> {len(textures)} Texturen ({res['shared']['textures_shared']} geteilt für "
        f"{res['shared']['instances_shared']} Instanzen); zusammengesetzt: Treue {total['fidelity']:.4f}, mittleres dE {total['mean_de']}")
    return res


def build_doc(scene, layers, textures, out: Path, name="RefUI", plan=None):
    """UI-Dokument nur aus den Komponenten-Texturen: jeder Baustein ein ImageLabel mit seiner (geteilten) Textur,
    Kinder darin. Texte sind in dieser Stufe Bild-Stücke; der Wortlaut steht im Attribut RuiText."""
    from . import build
    from .slots import file_url
    W, H = scene["image"]["width"], scene["image"]["height"]
    by_id = {u["id"]: (t, u) for t in textures for u in t["uses"]}
    by_name = {t["name"]: t for t in textures}
    kids = {}
    for i, n in enumerate(scene["nodes"]):
        kids.setdefault(n["parent"], []).append((n.get("z", 1), i, n))
    assets, seen = [], set()

    def asset(t):
        aid = "cmp-" + t["name"].lower()
        if aid not in seen:
            seen.add(aid)
            a = {"id": aid, "kind": "image", "name": t["name"],
                 "source": {"file": t["file"], "preview": file_url(out / t["file"]), "generatedBy": "ref2ui/components"}}
            if t.get("slice"):
                sl = t["slice"]
                a["sliceCenter"] = {"$type": "Rect", "value": [sl["left"], sl["top"], sl["right"], sl["bottom"]]}
            assets.append(a)
        return aid

    def asset_of(tex_name):
        return asset(by_name[tex_name])

    def layer_asset(t, lay):
        aid = f"cmp-{t['name']}-{lay['name']}".lower()
        if aid not in seen:
            seen.add(aid)
            rel = f"assets/components/layers/{lay['file'].name}"
            assets.append({"id": aid, "kind": "image", "name": f"{t['name']}{lay['name']}",
                           "source": {"file": rel, "preview": file_url(out / rel), "generatedBy": "ref2ui/layers"},
                           "size": {"$type": "Vector2", "value": lay["px"]}})
        return aid

    def make(n, origin, zi):
        nid = n["id"]
        if plan and nid in plan["instances"]:
            # Instanz einer Komponente: Aufbau und Kinder kommen aus der Design-Datei
            from . import component_design
            t, u = by_id[nid]
            x, y = int(round(u["x"])), int(round(u["y"]))
            node = {"id": nid, "name": build._inst_name(nid), "className": "ImageLabel",
                    "component": component_design.instance_node(nid, plan["instances"][nid], plan, asset_of),
                    "properties": {"Position": build.U2(x - origin[0], y - origin[1]), "ZIndex": zi}}
            return node
        lay_nodes = []
        if nid in by_id and by_id[nid][0].get("layered"):
            # funktionale Ebenen statt eines flachen Bildes: Grund, Füllung (Breite = Wert), Muster, Rahmen
            from . import layers as L
            t, u = by_id[nid]
            x, y, w, h = int(round(u["x"])), int(round(u["y"])), int(u["w"]), int(u["h"])
            lay_nodes = L.nodes(t["layered"]["export"], nid, lambda lay, t=t: layer_asset(t, lay))
            props, cls = {}, "Frame"
        elif nid in by_id:
            t, u = by_id[nid]
            x, y, w, h = int(round(u["x"])), int(round(u["y"])), int(u["w"]), int(u["h"])
            props = {"Image": {"$type": "Content", "asset": asset(t)}}
            if t.get("slice"):
                sl = t["slice"]
                props["ScaleType"] = build.E("ScaleType", "Slice")
                props["SliceCenter"] = {"$type": "Rect", "value": [sl["left"], sl["top"], sl["right"], sl["bottom"]]}
            cls = "ImageLabel"
        else:
            x, y, w, h = [int(round(v)) for v in n["box"]]
            props, cls = {}, "Frame"
            if n.get("clip"):
                props["ClipsDescendants"] = True
        props.update({"Position": build.U2(x - origin[0], y - origin[1]), "Size": build.U2(w, h),
                      "BackgroundTransparency": 1, "BorderSizePixel": 0, "ZIndex": zi})
        node = {"id": nid, "name": build._inst_name(nid), "className": cls, "properties": props}
        at = {}
        if n.get("component"):
            at["RuiComponent"] = n["component"]
            if n.get("variant"):
                at["RuiVariant"] = n["variant"]
        if nid in by_id:
            at["RuiTexture"] = by_id[nid][0]["name"]
        if lay_nodes:
            info = by_id[nid][0]["layered"]["info"]
            at["RuiLayers"] = ",".join(lay["role"] for lay in info["layers"])
            if info.get("value") is not None:
                at["RuiValue"] = info["value"]
        if n["kind"] == "text":
            at["RuiText"] = n.get("text", "")
            if n.get("font_role"):
                at["RuiFontRole"] = n["font_role"]
        if n["kind"] == "slot":
            at["RuiSlot"] = n.get("slot_kind", "")
        if at:
            node["attributes"] = at
        ch = [make(c, (x, y), j + 1 + len(lay_nodes)) for j, (_, _, c) in enumerate(sorted(kids.get(nid, []), key=lambda t: (t[0], t[1])))]
        if ch or lay_nodes:
            node["children"] = lay_nodes + ch
        return node

    top = [{"id": "background", "name": "Background", "className": "ImageLabel", "properties": {
        "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "BackgroundTransparency": 1, "BorderSizePixel": 0,
        "Image": {"$type": "Content", "asset": "cmp-background"}, "ScaleType": build.E("ScaleType", "Crop")},
        "attributes": {"RuiSlot": "background"}}]
    assets.append({"id": "cmp-background", "kind": "image", "name": "Background", "source": {
        "file": "assets/components/Background.png", "preview": file_url(out / "assets/components/Background.png"),
        "generatedBy": "ref2ui/components"}})
    for j, (_, _, n) in enumerate(sorted(kids.get(None, []), key=lambda t: (t[0], t[1]))):
        top.append(make(n, (0, 0), j + 2))
    root = {"id": "ref-gui", "className": "ScreenGui", "name": name,
            "properties": {"ResetOnSpawn": False, "ZIndexBehavior": build.E("ZIndexBehavior", "Sibling"),
                           "IgnoreGuiInset": True, "ScreenInsets": build.E("ScreenInsets", "None")},
            "children": top}
    root, sheets = build._stage(root, W, H)
    doc = {"$schema": "../roblox-ui-document.schema.json", "schemaVersion": 2, "target": "roblox",
           "meta": {"name": name, "description": "Aus eigener Grafik in Komponenten zerlegt (ref2ui components).",
                    "generator": f"swissui-studio/ref2ui-{config.VERSION}",
                    "designViewport": {"$type": "Vector2", "value": [W, H]}},
           "stylesheets": sheets, "assets": assets, "root": root}
    design = None
    if plan and plan["components"]:
        from . import component_design
        design = component_design.design_file(plan, name, asset_of)      # legt auch die Assets der Definitionen an
        doc["imports"] = [f"design/{name}.design.json"]
    return build._order(doc), design


def run_file(image, scene_file, out, own_assets, log=print, render=True):
    """Komponenten-Stufe allein: normalisieren, Szene laden, Boxen messen, zerlegen, teilen, messen."""
    from . import build, measure, vision
    from .imageops import background_plate, box_mask, to_float
    from .pipeline import normalize
    if not own_assets:
        return {"active": False, "reason": "fremde Grafik: keine Komponenten aus der Vorlage (--own-assets nur bei eigener Grafik)"}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    im, _ = normalize(Path(image), out)
    ref = to_float(im)
    scene = vision.validate(json.loads(Path(scene_file).read_text(encoding="utf8")))
    ui = box_mask(ref.shape, [n["box"] for n in scene["nodes"] if n["kind"] != "group"], pad=2)
    plate = background_plate(ref, ui, box_mask(ref.shape, [i["box"] for i in scene["ignore"]]))
    meas = measure.measure_all(ref, plate, scene)
    params = build.initial_params(scene, meas)
    return run(ref, plate, scene, params, out, True, log=log, render=render, name=build._inst_name(Path(image).stem.lower().replace("_", "-")) or "RefUI")


# ---------------------------------------------------------------- Bogen

def _font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _checker(w, h, s=8):
    yy, xx = np.mgrid[0:h, 0:w]
    c = (((xx // s) + (yy // s)) % 2).astype(np.float32)
    return (0.16 + 0.07 * c)[..., None].repeat(3, -1)


def sheet(textures, path, width=1900):
    """Bogen aller Komponenten-Texturen und geteilten Icons auf Karo-Grund (zeigt die Transparenz)."""
    items = [t for t in textures if t["component"]]
    items.sort(key=lambda t: (t["component"] == "Icon", t["component"], t["variant"]))
    f, fs = _font(15), _font(13)
    x, y, rowh, pos = 12, 12, 0, []
    for t in items:
        h, w = t["a"].shape
        sc = min(1.0, 420 / w, 300 / h)
        tw, th = max(1, int(w * sc)), max(1, int(h * sc))
        cw = max(tw, 150)
        if x + cw + 12 > width:
            x, y, rowh = 12, y + rowh + 16, 0
        pos.append((t, x, y, tw, th))
        x += cw + 16
        rowh = max(rowh, th + 40)
    S = Image.new("RGB", (width, y + rowh + 12), (18, 18, 22))
    d = ImageDraw.Draw(S)
    for t, x, y, tw, th in pos:
        h, w = t["a"].shape
        bg = _checker(w, h)
        im = t["a"][..., None] * t["rgb"] + (1 - t["a"][..., None]) * bg
        S.paste(Image.fromarray((im * 255).astype(np.uint8)).resize((tw, th), Image.LANCZOS), (x, y + 38))
        fid = (t.get("fidelity") or {}).get("fidelity")
        name = t["name"]
        while len(name) > 4 and d.textlength(name, font=f) > max(tw, 150):
            name = name[:-2]
        d.text((x, y), name + ("" if name == t["name"] else "…"), font=f, fill=(255, 255, 255))
        d.text((x, y + 19), f"{len(t['uses'])}x" + (f"  Treue {fid * 100:.1f} %" if fid is not None else ""), font=fs,
               fill=(140, 230, 150) if (fid or 0) >= 0.98 else (240, 200, 90))
    S.save(path)
