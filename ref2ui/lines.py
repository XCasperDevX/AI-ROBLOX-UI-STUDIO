"""Stufe "lines": dunkle und helle Linien im Referenzbild als nummerierte Polylinien, mit Koordinatenraster.

Zweck: Gemalte Details (Zierlinien, Trennstriche, Risse, Pinselkanten, Rahmen) sind für ein Vision-Modell
schwer pixelgenau zu beschreiben. Dieses Werkzeug misst sie und legt zwei Dinge ab:
  - lines.json: je Linie id (d0, d1, … dunkel / l0, l1, … hell), Punkte in Bildkoordinaten (1920er Raster),
    Länge, Breite, Kontrast, mittlere Farbe, gerade ja/nein
  - Overlay-Bilder: Referenz in Graustufen, Raster (25 px fein, 50 px kräftig, Beschriftung alle 50 px),
    dunkle Linien rot, helle blau, jeweils mit Kennung. Übersicht plus vergrösserte Kacheln.
Die KI liest die Kacheln, bevor sie die Szene schreibt, und verweist im Knoten mit "line": "d7" auf eine
Linie. Die Geometrie kommt dann aus der Messung, nicht aus geschätzten Zahlen.

Verfahren, fest und deterministisch:
  1. Graustufen (L aus Lab), Hesse-Matrix auf zwei Skalen (Sigma 1.2 und 2.4), skalennormiert.
     Grösster Eigenwert > 0 = dunkle Rinne, kleinster < 0 = heller Grat.
  2. Schwelle relativ zum Bild (Perzentil) und absolut, dann Skelett (Zhang-Suen), Pfade verfolgen.
  3. Pfade vereinfachen (Douglas-Peucker 1.5 px), kurze verwerfen, nach Länge x Stärke sortieren, nummerieren.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .imageops import srgb_to_lab, hex_of

SIGMAS = (1.2, 2.4)
MIN_LEN = 14            # px, kürzere Pfade sind Rauschen
REL_PERCENTILE = 97.0   # Schwelle relativ zur Bildstatistik
ABS_MIN = 2.2           # Mindest-Stärke (L-Einheiten, skalennormiert)
SIMPLIFY = 1.5          # Douglas-Peucker-Toleranz in px
MAX_PER_KIND = 400
STRAIGHT = 0.97         # Sehne / Pfadlänge ab hier gilt eine Linie als gerade
SIDE_LOBE_PX = 4      # Abstand, in dem eine Gegenlinie als Nebenkeule gilt
SIDE_LOBE_RATIO = 0.6  # gilt nur, wenn mindestens so stark wie 0.6 x Gegenseite
TILE = (480, 270)       # Kachel-Ausschnitt in Bildpixeln (Faktor 2.5 vergrössert)
TILE_SCALE = 2.5


def _hessian(L, s):
    g = cv2.GaussianBlur(L, (0, 0), s)
    dxx = cv2.Sobel(g, cv2.CV_32F, 2, 0, ksize=3)
    dyy = cv2.Sobel(g, cv2.CV_32F, 0, 2, ksize=3)
    dxy = cv2.Sobel(g, cv2.CV_32F, 1, 1, ksize=3)
    tr = dxx + dyy
    d = np.sqrt(((dxx - dyy) * 0.5) ** 2 + dxy ** 2)
    l1 = tr * 0.5 + d   # grösster
    l2 = tr * 0.5 - d   # kleinster
    return l1 * s * s, l2 * s * s


def ridge_maps(rgb):
    L = srgb_to_lab(rgb)[..., 0].astype(np.float32)
    dark = np.zeros_like(L)
    light = np.zeros_like(L)
    width = np.zeros_like(L)
    for s in SIGMAS:
        l1, l2 = _hessian(L, s)
        dk = np.where((l1 > 0) & (np.abs(l1) > 2 * np.abs(l2)), l1, 0)
        lt = np.where((l2 < 0) & (np.abs(l2) > 2 * np.abs(l1)), -l2, 0)
        upd = np.maximum(dk, lt) > np.maximum(dark, light)
        width = np.where(upd, s * 2, width)
        dark = np.maximum(dark, dk)
        light = np.maximum(light, lt)
    return L, dark, light, width


def _thin(mask):
    """Zhang-Suen-Skelett, vektorisiert."""
    img = mask.astype(np.uint8).copy()
    while True:
        changed = False
        for step in (0, 1):
            p = np.pad(img, 1)
            P2, P3, P4, P5 = p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:], p[2:, 2:]
            P6, P7, P8, P9 = p[2:, 1:-1], p[2:, :-2], p[1:-1, :-2], p[:-2, :-2]
            nb = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(n.astype(np.int16) for n in nb)
            seq = nb + [P2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.int16) for i in range(8))
            if step == 0:
                c = (P2 * P4 * P6 == 0) & (P4 * P6 * P8 == 0)
            else:
                c = (P2 * P4 * P8 == 0) & (P2 * P6 * P8 == 0)
            rm = (img == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            if rm.any():
                img[rm] = 0
                changed = True
        if not changed:
            return img.astype(bool)


_N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _trace(skel):
    """Skelett in Pfade zerlegen (Endpunkt zu Endpunkt/Kreuzung), Schleifen am Ende."""
    H, W = skel.shape
    ys, xs = np.nonzero(skel)
    pts = set(zip(ys.tolist(), xs.tolist()))

    def nbrs(p):
        y, x = p
        return [(y + dy, x + dx) for dy, dx in _N8 if (y + dy, x + dx) in pts]

    deg = {p: len(nbrs(p)) for p in pts}
    used = set()
    paths = []

    def walk(start, nxt):
        path = [start, nxt]
        used.add(frozenset((start, nxt)))
        cur, prev = nxt, start
        while deg[cur] == 2:
            cand = [q for q in nbrs(cur) if q != prev and frozenset((cur, q)) not in used]
            if not cand:
                break
            prev, cur = cur, cand[0]
            used.add(frozenset((prev, cur)))
            path.append(cur)
        return path

    for p in sorted(pts):
        if deg[p] != 2:
            for q in nbrs(p):
                if frozenset((p, q)) not in used:
                    paths.append(walk(p, q))
    for p in sorted(pts):
        for q in nbrs(p):
            if frozenset((p, q)) not in used:
                paths.append(walk(p, q))
    return paths


def _plen(a):
    return float(np.sqrt((np.diff(a, axis=0) ** 2).sum(1)).sum()) if len(a) > 1 else 0.0


def detect(rgb, ignore=None):
    """Alle Linien. rgb float (H,W,3). ignore: bool-Maske, die nicht zählt."""
    L, dark, light, width = ridge_maps(rgb)
    out = []
    for kind, m in (("d", dark), ("l", light)):
        vals = m[m > 0]
        if vals.size == 0:
            continue
        thr = max(ABS_MIN, float(np.percentile(vals, REL_PERCENTILE)) * 0.5)
        mask = m > thr
        # Nebenkeulen: neben einer kräftigen dunklen Rinne liefert die Hesse-Matrix helle "Grate" (und umgekehrt).
        # Die gelten nur, wenn sie deutlich stärker sind als die Gegenseite in ihrer Nähe.
        other = light if kind == "d" else dark
        near = cv2.dilate(other, np.ones((2 * SIDE_LOBE_PX + 1, 2 * SIDE_LOBE_PX + 1), np.uint8))
        mask &= m > near * SIDE_LOBE_RATIO
        if ignore is not None:
            mask &= ~ignore
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)).astype(bool)
        skel = _thin(mask)
        cands = []
        for path in _trace(skel):
            a = np.array([(x, y) for y, x in path], dtype=np.float32)
            ln = _plen(a)
            if ln < MIN_LEN:
                continue
            simp = cv2.approxPolyDP(a.reshape(-1, 1, 2), SIMPLIFY, False).reshape(-1, 2)
            ys, xs = a[:, 1].astype(int), a[:, 0].astype(int)
            strength = float(m[ys, xs].mean())
            col = rgb[ys, xs].mean(0)
            chord = float(np.linalg.norm(a[-1] - a[0]))
            cands.append({
                "points": [[int(round(x)), int(round(y))] for x, y in simp],
                "length": round(ln, 1),
                "width": round(float(width[ys, xs].mean()), 1),
                "strength": round(strength, 2),
                "color": hex_of(col),
                "straight": bool(chord / ln >= STRAIGHT) if ln else False,
                "angle": round(float(np.degrees(np.arctan2(a[-1][1] - a[0][1], a[-1][0] - a[0][0]))) % 180, 1),
            })
        cands.sort(key=lambda c: (-c["length"] * c["strength"], c["points"][0]))
        for i, c in enumerate(cands[:MAX_PER_KIND]):
            out.append({"id": f"{kind}{i}", "kind": "dark" if kind == "d" else "light", **c})
    return out


def bbox(line):
    a = np.array(line["points"])
    x0, y0 = a.min(0)
    x1, y1 = a.max(0)
    return [int(x0), int(y0), int(x1 - x0 + 1), int(y1 - y0 + 1)]


def node_box(line, hint=None):
    """Box für einen Szenen-Knoten aus einer Linie. Quer zur Linie (Lage, Strichbreite) gilt die Messung.
    Längs der Linie gilt die Vereinigung mit der Szenen-Box (hint): auslaufende, schwache Enden erkennt die
    Kantensuche nicht, die KI sieht sie aber."""
    x, y, w, h = bbox(line)
    t = max(2, int(round(line["width"])))
    if w >= h:
        cy = y + h / 2
        x0, x1 = x, x + w
        if hint:
            x0, x1 = min(x0, hint[0]), max(x1, hint[0] + hint[2])
        return [int(x0), int(round(cy - t / 2)), int(x1 - x0), max(h, t)]
    cx = x + w / 2
    y0, y1 = y, y + h
    if hint:
        y0, y1 = min(y0, hint[1]), max(y1, hint[1] + hint[3])
    return [int(round(cx - t / 2)), int(y0), max(w, t), int(y1 - y0)]


def resolve_scene(scene, lines):
    """Knoten mit "line": "d7" (oder einer Liste ["l4", "l9"]) bekommen Lage und Strichbreite aus der
    gemessenen Linie. Gibt die aufgelösten Kennungen zurück; unbekannte Kennungen als Fehler."""
    by = {l["id"]: l for l in lines}
    used, missing = [], []
    for n in scene["nodes"]:
        ref = n.get("line")
        if not ref:
            continue
        refs = ref if isinstance(ref, list) else [ref]
        found = [by[r] for r in refs if r in by]
        missing += [r for r in refs if r not in by]
        if not found:
            continue
        if len(found) == 1:
            line = found[0]
        else:  # mehrere Stücke einer unterbrochenen Linie: zusammenfassen
            line = {"points": [p for f in found for p in f["points"]],
                    "width": float(np.mean([f["width"] for f in found]))}
        n["box"] = node_box(line, n.get("box"))
        used += [r for r in refs if r in by]
    return used, missing


def _covered(line, scene, tol=4):
    """Liegt die Linie auf/in einem Szenen-Knoten (Text, Slot, Divider oder Panelkante)?"""
    a = np.array(line["points"], dtype=np.float32)
    if len(a) >= 2:
        # dicht abtasten
        seg = []
        for p, q in zip(a[:-1], a[1:]):
            k = max(2, int(np.linalg.norm(q - p) // 4))
            seg.append(np.linspace(p, q, k))
        a = np.concatenate(seg)
    hit = np.zeros(len(a), bool)
    for n in scene["nodes"]:
        if n["kind"] == "group":
            continue
        x, y, w, h = n["box"]
        inside = (a[:, 0] >= x - tol) & (a[:, 0] <= x + w + tol) & (a[:, 1] >= y - tol) & (a[:, 1] <= y + h + tol)
        if n["kind"] == "panel":
            near_edge = inside & ((np.abs(a[:, 0] - x) <= tol) | (np.abs(a[:, 0] - x - w) <= tol) |
                                  (np.abs(a[:, 1] - y) <= tol) | (np.abs(a[:, 1] - y - h) <= tol))
            hit |= near_edge
        else:
            hit |= inside
    return float(hit.mean()) if len(hit) else 1.0


def uncovered(lines, scene, min_len=60):
    """Lange, gerade Linien, die kein Szenen-Knoten erklärt: Kandidaten für fehlende Divider/Rahmen."""
    out = []
    for l in lines:
        if l["length"] < min_len or not l["straight"]:
            continue
        cov = _covered(l, scene)
        # Linie, auf die ein Knoten schon verweist, ist erklärt
        if any(l["id"] == r or (isinstance(r, list) and l["id"] in r) for r in (n.get("line") for n in scene["nodes"])):
            continue
        if cov < 0.5:
            out.append({"id": l["id"], "kind": l["kind"], "box": node_box(l), "length": l["length"],
                        "color": l["color"], "covered": round(cov, 2)})
    return out


# ---------- Overlays ----------

def _font(sz):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def _gray(rgb):
    L = srgb_to_lab(rgb)[..., 0]
    # lokaler Kontrast hoch, damit feine Striche sichtbar sind
    g = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(16, 16)).apply(np.clip(L * 2.55, 0, 255).astype(np.uint8))
    return Image.fromarray(g).convert("RGB")


def _draw(img, lines, x0, y0, sc, grid_fine, grid_major, label_every, fsz, lw):
    d = ImageDraw.Draw(img)
    W, H = img.size
    f = _font(fsz)
    gx = (x0 // grid_fine) * grid_fine
    while (gx - x0) * sc <= W:
        X = (gx - x0) * sc
        major = gx % grid_major == 0
        d.line([(X, 0), (X, H)], fill=(120, 40, 140) if major else (30, 80, 95), width=2 if major else 1)
        if gx % label_every == 0:
            d.text((X + 3, 2), str(gx), fill=(235, 220, 40), font=f)
        gx += grid_fine
    gy = (y0 // grid_fine) * grid_fine
    while (gy - y0) * sc <= H:
        Y = (gy - y0) * sc
        major = gy % grid_major == 0
        d.line([(0, Y), (W, Y)], fill=(120, 40, 140) if major else (30, 80, 95), width=2 if major else 1)
        if gy % label_every == 0:
            d.text((3, Y + 2), str(gy), fill=(235, 220, 40), font=f)
        gy += grid_fine
    for l in lines:
        col = (240, 70, 40) if l["kind"] == "dark" else (60, 200, 240)
        pts = [((x - x0) * sc, (y - y0) * sc) for x, y in l["points"]]
        if len(pts) >= 2:
            d.line(pts, fill=col, width=lw)
        mx, my = pts[len(pts) // 2]
        if -20 < mx < W and -20 < my < H:
            d.text((mx + 3, my - fsz - 1), l["id"], fill=(255, 255, 255), font=f,
                   stroke_width=2, stroke_fill=(0, 0, 0))


def overlays(rgb, lines, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("tile-*.png"):
        old.unlink()
    H, W = rgb.shape[:2]
    base = _gray(rgb)
    ov = base.copy()
    big = [l for l in lines if l["length"] >= 40]
    _draw(ov, big, 0, 0, 1.0, 50, 100, 100, 14, 2)
    ov.save(out_dir / "overview.png")
    tiles = []
    tw, th = TILE
    for ty in range(0, H, th):
        for tx in range(0, W, tw):
            inl = [l for l in lines if any(tx <= x < tx + tw and ty <= y < ty + th for x, y in l["points"])]
            if not inl:
                continue
            crop = base.crop((tx, ty, min(W, tx + tw), min(H, ty + th)))
            crop = crop.resize((int(crop.width * TILE_SCALE), int(crop.height * TILE_SCALE)), Image.BICUBIC)
            _draw(crop, inl, tx, ty, TILE_SCALE, 25, 50, 50, 16, 3)
            name = f"tile-x{tx:04d}-y{ty:04d}.png"
            crop.save(out_dir / name)
            tiles.append({"file": name, "box": [tx, ty, tw, th], "lines": len(inl)})
    return {"overview": "overview.png", "tiles": tiles}


def analyze(rgb, out_dir: Path, ignore=None):
    lines = detect(rgb, ignore)
    ov = overlays(rgb, lines, out_dir)
    data = {"grid": {"fine": 25, "major": 50}, "legend": "d = dunkle Linie (rot), l = helle Linie (blau)",
            "lines": lines, **ov}
    (out_dir / "lines.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf8")
    return lines, data
