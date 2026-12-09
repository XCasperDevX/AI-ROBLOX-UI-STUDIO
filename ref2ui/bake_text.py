"""Text als Bild backen, wenn Roblox die Schrift des Originals nicht hat.

Roblox erlaubt keine eigenen Schriftdateien. Hat das Original eine Schrift, die weder lokal noch im
Creator Marketplace liegt (Beispiel Settings-Menü: EB Garamond), kann ein Text-Knoten mit
`"bake_font"` in der Szene als Bild gebacken werden:

- `"bake_font": "auto"` wählt aus allen freien Schriften in ref2ui/fonts/ (SIL OFL, dürfen mitgeliefert
  werden) Familie und Gewicht mit der besten Deckung der Glyphform; `"bake_font": "EBGaramond"` legt die
  Familie fest.
- Gerendert wird der Text selbst (nie Pixel aus der Referenz), in der gemessenen Farbe, so skaliert,
  dass die Tinte genau in der gemessenen Tintenbox sitzt.
- Im Export wird der Knoten ein ImageLabel (Attribut RuiText behält den Text). Nachteil: nicht
  übersetzbar und nur durch neues Backen änderbar. Deshalb nur für Überschriften gedacht.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


FONT_DIR = Path(__file__).resolve().parent / "fonts"
WEIGHTS = (400, 500, 600, 700, 800)
SUPER = 2  # Bild in doppelter Auflösung (schärfer im Spiel)


def file_url(p: Path) -> str:
    """Wie slots.file_url (ohne OpenCV-Abhängigkeit): file://-URL mit Inhalts-Hash gegen den Browser-Cache."""
    import hashlib
    p = Path(p).resolve()
    return p.as_uri() + "?v=" + (hashlib.sha1(p.read_bytes()).hexdigest()[:10] if p.exists() else "0")


def families() -> dict[str, Path]:
    return {p.stem: p for p in sorted(FONT_DIR.glob("*.ttf"))}


def _font(path: Path, size: int, weight: int):
    ft = ImageFont.truetype(str(path), size)
    try:
        axes = ft.get_variation_axes()
        vals = []
        for a in axes:
            name = a.get("name")
            name = name.decode() if isinstance(name, bytes) else name
            vals.append(max(a["minimum"], min(a["maximum"], weight)) if name == "Weight" else a["default"])
        ft.set_variation_by_axes(vals)
    except (OSError, AttributeError):
        if weight != 400:
            return None
    return ft


def glyph_alpha(text: str, path: Path, weight: int, size_wh) -> np.ndarray | None:
    """Deckung 0..1 des Textes, Tinte exakt auf size_wh (w, h) gestreckt."""
    ft = _font(path, 160, weight)
    if ft is None:
        return None
    l, t, r, b = ft.getbbox(text)
    im = Image.new("L", (r - l + 20, b - t + 20))
    ImageDraw.Draw(im).text((10 - l, 10 - t), text, font=ft, fill=255)
    a = np.asarray(im)
    ys, xs = np.where(a > 20)
    if len(xs) == 0:
        return None
    crop = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    w, h = max(1, int(round(size_wh[0]))), max(1, int(round(size_wh[1])))
    return np.asarray(crop.resize((w, h), Image.LANCZOS), dtype=np.float32) / 255.0


def ref_alpha(ref, plate, ink, color) -> np.ndarray:
    """Geschätzte Deckung im Original: Lage jedes Pixels zwischen Platte und Textfarbe (nur zum Vergleichen)."""
    x, y, w, h = ink
    r = ref[y:y + h, x:x + w].reshape(-1, 3)
    p = plate[y:y + h, x:x + w].reshape(-1, 3)
    c = np.array([int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)], dtype=np.float32)
    d = c[None, :] - p
    a = ((r - p) * d).sum(1) / np.maximum((d * d).sum(1), 1e-4)
    return np.clip(a, 0, 1).reshape(h, w)


def _row_colors(ref, ra, ink, flat, rows, bands=8):
    """Senkrechter Farbverlauf der Schrift (wie ein UIGradient mit 8 Stufen), gemessen als Median der
    sicher deckenden Glyph-Pixel je Band. Fehlen in einem Band Pixel, gilt die gemessene Grundfarbe."""
    x, y, w, h = ink
    px = ref[y:y + h, x:x + w]
    cols = []
    for b in range(bands):
        y0, y1 = int(b * h / bands), max(int((b + 1) * h / bands), int(b * h / bands) + 1)
        m = ra[y0:y1] > 0.7
        cols.append(np.median(px[y0:y1][m], axis=0) * 255 if m.sum() >= 6 else np.array(flat, np.float32))
    cols = np.array(cols, np.float32)
    t = (np.arange(rows) + 0.5) / rows * bands - 0.5
    out = np.stack([np.interp(t, np.arange(bands), cols[:, c]) for c in range(3)], 1)
    return np.clip(out, 0, 255).astype(np.uint8)


def choose(text, ra, family=None):
    """Beste (Familie, Gewicht) nach Glyphmasken-IoU (Fehler = 1 - IoU); gibt auch die Tabelle zurück."""
    fams = families()
    if family and family != "auto":
        fams = {family: fams[family]}
    table = []
    for name, path in fams.items():
        for wt in WEIGHTS:
            ga = glyph_alpha(text, path, wt, (ra.shape[1], ra.shape[0]))
            if ga is None:
                continue
            # IoU der Glyphmasken: unempfindlich gegen Textur und Verlauf im Original (Deckung dort oft < 1)
            rm, cm = ra > 0.35, ga > 0.5
            iou = (rm & cm).sum() / max(1, (rm | cm).sum())
            table.append((round(1.0 - float(iou), 4), name, wt))
    table.sort()
    return table[0], table


def bake(ref, plate, scene, meas, params, outdir: Path) -> tuple[dict, list]:
    """raster-Einträge für build_doc (wie die Hybrid-Stufe) und eine Zusammenfassung je Knoten."""
    outdir.mkdir(parents=True, exist_ok=True)
    raster, info = {}, []
    for n in scene["nodes"]:
        if n["kind"] != "text" or not n.get("bake_font"):
            continue
        m = meas.get(n["id"]) or {}
        ink, color = m.get("ink"), m.get("color")
        if not ink or not color or not n.get("text"):
            info.append({"id": n["id"], "skipped": "keine Tintenbox oder Farbe gemessen"})
            continue
        ra = ref_alpha(ref, plate, ink, color)
        (err, fam, wt), table = choose(n["text"], ra, n["bake_font"])
        p = params[n["id"]]
        bx, by = int(np.floor(min(p["x"], ink[0]))), int(np.floor(min(p["y"], ink[1])))
        bw = int(np.ceil(max(p["x"] + p["w"], ink[0] + ink[2]))) - bx
        bh = int(np.ceil(max(p["y"] + p["h"], ink[1] + ink[3]))) - by
        ga = glyph_alpha(n["text"], families()[fam], wt, (ink[2] * SUPER, ink[3] * SUPER))
        rgba = np.zeros((bh * SUPER, bw * SUPER, 4), np.uint8)
        rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
        ox, oy = (ink[0] - bx) * SUPER, (ink[1] - by) * SUPER
        hh, ww = ga.shape
        rgba[oy:oy + hh, ox:ox + ww, :3] = _row_colors(ref, ra, ink, rgb, hh)[:, None, :]
        rgba[oy:oy + hh, ox:ox + ww, 3] = (ga * 255).astype(np.uint8)
        f = outdir / f"text-{n['id']}.png"
        Image.fromarray(rgba).save(f)
        aid = "text-" + n["id"]
        # Box des Bildes: params so setzen, dass build_doc das Bild genau dort platziert
        params[n["id"]].update(x=bx, y=by, w=bw, h=bh)
        raster[n["id"]] = {"asset": aid, "box": [bx, by, bw, bh],
                           "info": {"file": f"assets/{f.name}", "preview": file_url(f), "name": aid,
                                    "generatedBy": f"ref2ui/bake_text ({fam} {wt}, SIL OFL)"}}
        info.append({"id": n["id"], "font": fam, "weight": wt, "shape_error": err,
                     "runner_up": [list(t) for t in table[1:3]]})
    return raster, info
