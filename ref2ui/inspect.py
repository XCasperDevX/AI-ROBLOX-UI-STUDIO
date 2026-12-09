"""Visueller Mess-Test: zeigt für ein oder mehrere Elemente, was ref2ui gemessen hat und wie der Nachbau abweicht.

    python -m ref2ui inspect <lauf-ordner> --node tab1-label [--node tab1] [--out mess-test.png]
    python -m ref2ui inspect <lauf-ordner> --box 430,160,270,110

Je Element eine Zeile mit vier Feldern:
1. Original vergrössert, Raster in Original-Pixeln, Szenen-Box (weiss gestrichelt), gemessene Box bzw. Tintenbox (grün),
   Linien aus der Linien-Analyse (rot dunkel, blau hell)
2. Nachbau (Export-Vorschau) im gleichen Ausschnitt und Raster, Box aus dem Fit (orange)
3. Kanten: Original cyan, Nachbau magenta, gemeinsam weiss
4. Abweichung als Heatmap (dE; schwarz = gleich, rot = stark)
Darunter die Messwerte: Farben als Farbfelder mit Hex, Verlauf, Kontur, Schrift (Familie, Gewicht, Grösse),
Material (Korn, Kratzer-Anteil, Glanz-/Schattenkante) und die Wahrnehmungs-Masse (SSIM, dE, Kanten, Korn).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import material, perceptual
from .imageops import delta_e, srgb_to_lab
from .vision_aids import _font, _label, mark_grid

CELL = 420     # Breite eines Feldes in der Tafel
PAD = 24       # Rand um das Element im Ausschnitt


def _load(p):
    with Image.open(p) as im:
        return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0


def _crop_box(box, W, H, pad=PAD):
    x, y, w, h = box
    x0, y0 = max(0, int(x - pad)), max(0, int(y - pad))
    x1, y1 = min(W, int(np.ceil(x + w + pad))), min(H, int(np.ceil(y + h + pad)))
    return x0, y0, x1, y1


def _zoomed(arr, cb, z):
    x0, y0, x1, y1 = cb
    im = Image.fromarray((np.clip(arr[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8))
    return im.resize((int((x1 - x0) * z), int((y1 - y0) * z)), Image.NEAREST)


def _rect(d, box, cb, z, color, dash=False, width=2):
    x, y, w, h = box
    X0, Y0 = (x - cb[0]) * z, (y - cb[1]) * z
    X1, Y1 = (x + w - cb[0]) * z, (y + h - cb[1]) * z
    if not dash:
        d.rectangle([X0, Y0, X1, Y1], outline=color, width=width)
        return
    for a, b in (((X0, Y0), (X1, Y0)), ((X1, Y0), (X1, Y1)), ((X1, Y1), (X0, Y1)), ((X0, Y1), (X0, Y0))):
        n = max(1, int(np.hypot(b[0] - a[0], b[1] - a[1]) // 8))
        for i in range(0, n, 2):
            t0, t1 = i / n, min(1, (i + 1) / n)
            d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0), (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)],
                   fill=color, width=width)


def _step(z):
    """Rasterabstand in Original-Pixeln, so dass Linien am Bildschirm mindestens 70 px auseinander liegen."""
    return next((s for s in (2, 5, 10, 25, 50, 100, 200, 500) if s * z >= 70), 500)


def _panel_rows(run: Path, ids, boxes):
    ref = _load(run / "reference.png")
    prev = _load(run / "preview.png")
    H, W = ref.shape[:2]
    scene = json.loads((run / "work" / "scene.json").read_text(encoding="utf8"))
    meas = json.loads((run / "work" / "measure.json").read_text(encoding="utf8"))
    params = json.loads((run / "work" / "params.json").read_text(encoding="utf8"))
    rep = json.loads((run / "report.json").read_text(encoding="utf8"))
    lines = json.loads((run / "work" / "lines" / "lines.json").read_text(encoding="utf8"))["lines"] if (run / "work" / "lines" / "lines.json").exists() else []
    fonts = ((rep["stages"].get("fit") or {}).get("font") or {}).get("roles", {})
    bake = {b["id"]: b for b in rep["stages"].get("bake_text") or [] if "id" in b}
    nodes = {n["id"]: n for n in scene["nodes"]}
    de = delta_e(srgb_to_lab(ref), srgb_to_lab(prev))
    items = [(i, nodes[i]["box"]) for i in ids if i in nodes] + [(f"box {b}", b) for b in boxes]
    rows = []
    for nid, sbox in items:
        n = nodes.get(nid, {"id": nid, "kind": "bereich", "box": sbox})
        m = meas.get(nid, {})
        p = params.get(nid)
        fbox = [p["x"], p["y"], p["w"], p["h"]] if p else sbox
        mbox = m.get("ink") or m.get("box")
        union = [min(sbox[0], fbox[0]), min(sbox[1], fbox[1])]
        union += [max(sbox[0] + sbox[2], fbox[0] + fbox[2]) - union[0], max(sbox[1] + sbox[3], fbox[1] + fbox[3]) - union[1]]
        cb = _crop_box(union, W, H)
        cw, ch = cb[2] - cb[0], cb[3] - cb[1]
        if cw > 3 * ch:  # flache Elemente: mehr Rand oben/unten, damit die Umgebung sichtbar bleibt
            cb = _crop_box(union, W, H, pad=PAD + (cw / 3 - ch) / 2)
            cb = (max(0, cb[0] + int((cw / 3 - ch) / 2)), cb[1], min(W, cb[2] - int((cw / 3 - ch) / 2)), cb[3])
        z = min(8.0, CELL / max(1, cb[2] - cb[0]))
        step = _step(z)
        tiles = []
        # 1 Original
        t = mark_grid(_zoomed(ref, cb, z), step=step, origin=(cb[0], cb[1]), zoom=z, cells=False)
        d = ImageDraw.Draw(t)
        _rect(d, sbox, cb, z, (255, 255, 255), dash=True)
        if mbox:
            _rect(d, mbox, cb, z, (60, 255, 90))
        for ln in lines:
            pts = [((x - cb[0]) * z, (y - cb[1]) * z) for x, y in ln["points"]]
            if any(0 <= a <= t.width and 0 <= b <= t.height for a, b in pts):
                d.line(pts, fill=(255, 60, 60) if ln["kind"] == "dark" else (80, 140, 255), width=2)
        tiles.append(("Original + Messung", t))
        # 2 Nachbau
        t2 = mark_grid(_zoomed(prev, cb, z), step=step, origin=(cb[0], cb[1]), zoom=z, cells=False)
        _rect(ImageDraw.Draw(t2), fbox, cb, z, (255, 160, 40))
        tiles.append(("Nachbau (Export)", t2))
        # 3 Kanten
        x0, y0, x1, y1 = cb
        er = perceptual.edges(perceptual._gray(ref[y0:y1, x0:x1]))
        ei = perceptual.edges(perceptual._gray(prev[y0:y1, x0:x1]))
        ev = np.zeros(er.shape + (3,), np.uint8)
        ev[er] = (0, 220, 255)
        ev[ei] = (255, 0, 220)
        ev[er & ei] = (255, 255, 255)
        tiles.append(("Kanten: Original cyan, Nachbau magenta", Image.fromarray(ev).resize(t.size, Image.NEAREST)))
        # 4 Heatmap
        dd = np.clip(de[y0:y1, x0:x1] / 20.0, 0, 1)
        hm = np.stack([dd, dd * 0.35, np.zeros_like(dd)], -1)
        tiles.append(("Abweichung dE (rot = stark)", Image.fromarray((hm * 255).astype(np.uint8)).resize(t.size, Image.NEAREST)))
        # Werte
        per = perceptual.compare(ref, prev, fbox) or {}
        info = [f"{nid}  ({n['kind']})   Szene {list(map(int, sbox))}   Fit {[round(v) for v in fbox]}"
                + (f"   gemessen {list(map(int, mbox))}" if mbox else "")]
        sw = []
        for k in ("color", "fill", "track"):
            if m.get(k):
                sw.append((k, m[k]))
        if m.get("gradient"):
            g = m["gradient"]
            sw += [("Verlauf von", g["c0"]), (f"bis ({g['rotation']}°)", g["c1"])]
        if m.get("stroke"):
            sw.append((f"Kontur {m['stroke'].get('thickness')} px", m["stroke"]["color"]))
        for i, c in enumerate(m.get("palette", [])[:4]):
            sw.append((f"Palette {i + 1}", c))
        if n["kind"] == "text":
            if nid in bake:
                b = bake[nid]
                info.append(f"Schrift: als Bild gebacken, {b['font']} {b['weight']} (Formfehler {b.get('shape_error', b.get('alpha_error'))})")
            else:
                f = fonts.get(n.get("font_role") or "default") or {}
                info.append(f"Schrift: {f.get('family', '?')} {f.get('weight', '')} {f.get('style', '')}   Grösse {p.get('ts') if p else m.get('text_size')} px"
                            f"   gemessen {m.get('text_size')} px   Text \"{n.get('text', '')}\"")
        if n["kind"] == "panel":
            info.append(f"Ecke {m.get('corner')} px   Transparenz {m.get('transparency')}   Fit: L {p.get('L') if p else '-'}  T {p.get('T') if p else '-'}")
        if n["kind"] == "bar":
            info.append(f"Füllstand {m.get('ratio')}   eckig {m.get('square')}")
        g = material.grain(ref, material._region(ref.shape, fbox))
        gi = material.grain(prev, material._region(prev.shape, fbox))
        if g:
            info.append(f"Korn Original {g['amp']:.3f} (Kratzer/Glanz-Anteil {g['bright']:.0%}, grob/fein {g['scale']:.2f})"
                        + (f"   Nachbau {gi['amp']:.3f}" if gi else ""))
        bv = material.bevel(ref, fbox)
        if bv:
            info.append(f"Kante oben {bv['top']:+.3f}, unten {bv['bottom']:+.3f} (Helligkeit gegen Inneres)")
        if per:
            info.append(f"SSIM {per['ssim']:.2f}   dE {per['de']:.1f}   Kanten-F1 {per['edge_f1']:.2f}   Korn {per['grain']:.2f}   Wert {per['score']:.2f}")
        rows.append((tiles, info, sw))
    return rows


def render(run, ids=(), boxes=(), out=None):
    run = Path(run)
    rows = _panel_rows(run, list(ids), [list(map(int, b)) for b in boxes])
    if not rows:
        raise SystemExit("Keine passenden Elemente (ids aus work/scene.json) oder Boxen.")
    f, fs = _font(15), _font(13)
    blocks = []
    for tiles, info, sw in rows:
        th = max(t.height for _, t in tiles)
        tw = sum(t.width for _, t in tiles) + 12 * (len(tiles) - 1)
        lines_h = 22 * len(info) + (34 if sw else 0)
        b = Image.new("RGB", (max(tw, 900), th + 26 + lines_h + 16), (24, 24, 28))
        d = ImageDraw.Draw(b)
        x = 0
        for title, t in tiles:
            d.text((x + 2, 4), title, font=fs, fill=(230, 230, 230))
            b.paste(t, (x, 24))
            x += t.width + 12
        y = th + 30
        for s in info:
            d.text((4, y), s, font=f, fill=(240, 240, 240))
            y += 22
        x = 4
        for name, hexc in sw:
            d.rectangle([x, y + 2, x + 26, y + 26], fill=hexc, outline=(200, 200, 200))
            d.text((x + 32, y + 6), f"{name} {hexc}", font=fs, fill=(220, 220, 220))
            x += 40 + int(d.textlength(f"{name} {hexc}", font=fs)) + 18
        blocks.append(b)
    W = max(b.width for b in blocks)
    H = sum(b.height for b in blocks) + 8 * len(blocks) + 40
    sheet = Image.new("RGB", (W + 16, H), (14, 14, 16))
    d = ImageDraw.Draw(sheet)
    _label(d, (8, 10), f"ref2ui Mess-Test  ·  {run.name}  ·  weiss gestrichelt = Szene, grün = gemessen, orange = Nachbau", f)
    y = 40
    for b in blocks:
        sheet.paste(b, (8, y))
        y += b.height + 8
    out = Path(out or run / "mess-test.png")
    sheet.save(out)
    return out
