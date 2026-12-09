"""Spritesheet aus ChatGPT in Einzelbilder zerschneiden.

    python assets/tools/cut_sheet.py <sheet.png> <layout.json> <ausgabeordner>

Das Layout (``*.layout.json``) nennt für jedes Teil die Soll-Position im Sheet
(``rect`` = x, y, b, h in Layout-Pixeln) und optional 9-Slice-Ränder (``slice``).
ChatGPT hält die Positionen nur ungefähr ein; deshalb sucht das Werkzeug in einem
Suchfenster um jedes Rechteck den Inhalt und schneidet ihn frei.

Hintergrund: echte Transparenz wird übernommen. Ist das Bild deckend, wird die
Hintergrundfarbe am Rand geschätzt (grau, weiss oder Magenta #FF00FF) und weich
ausgestanzt. Ergebnis: ``<id>.png`` je Teil, ``slices.json`` und ``_kontrolle.png``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


def alpha_from_background(rgb: np.ndarray) -> np.ndarray:
    """Weiche Maske gegen eine einfarbige Hintergrundfläche."""
    h, w = rgb.shape[:2]
    edge = np.concatenate([rgb[:4].reshape(-1, 3), rgb[-4:].reshape(-1, 3),
                           rgb[:, :4].reshape(-1, 3), rgb[:, -4:].reshape(-1, 3)])
    bg = np.median(edge, axis=0)
    dist = np.sqrt(((rgb.astype(np.float32) - bg) ** 2).sum(-1))
    spread = np.percentile(np.sqrt(((edge.astype(np.float32) - bg) ** 2).sum(-1)), 95)
    lo = max(8.0, spread * 1.5)
    hi = lo + 40.0
    a = np.clip((dist - lo) / (hi - lo), 0, 1)
    return a, bg


def unmix(rgb: np.ndarray, a: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """Hintergrundfarbe aus halbtransparenten Kantenpixeln herausrechnen."""
    out = rgb.astype(np.float32)
    m = (a > 0.02) & (a < 0.98)
    aa = a[m][:, None]
    out[m] = np.clip((out[m] - bg * (1 - aa)) / aa, 0, 255)
    return out.astype(np.uint8)


def cut(sheet_path: str, layout_path: str, outdir: str) -> list[dict]:
    lay = json.loads(Path(layout_path).read_text(encoding="utf-8"))
    im = Image.open(sheet_path).convert("RGBA")
    lw, lh = lay["size"]
    sx, sy = im.width / lw, im.height / lh
    arr = np.asarray(im)
    rgb = arr[..., :3]
    if arr[..., 3].min() < 250:
        a = arr[..., 3].astype(np.float32) / 255
        bg = None
    else:
        a, bg = alpha_from_background(rgb)
        rgb = unmix(rgb, a, bg)
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    rects = [[int(round(v * s)) for v, s in zip(it["rect"], (sx, sy, sx, sy))] for it in lay["items"]]
    result = []
    for it, (x, y, w, h) in zip(lay["items"], rects):
        # Suchfenster: Rechteck plus Rand, aber nicht in fremde Rechtecke hinein
        pad = int(28 * max(sx, sy))
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(im.width, x + w + pad), min(im.height, y + h + pad)
        win = a[y0:y1, x0:x1].copy()
        for (ox, oy, ow, oh) in rects:
            if (ox, oy, ow, oh) == (x, y, w, h):
                continue
            ix0, iy0 = max(ox, x0) - x0, max(oy, y0) - y0
            ix1, iy1 = min(ox + ow, x1) - x0, min(oy + oh, y1) - y0
            if ix0 < ix1 and iy0 < iy1:
                win[iy0:iy1, ix0:ix1] = 0
        solid = win > 0.06
        lab, n = ndimage.label(ndimage.binary_dilation(solid, iterations=3))
        if n == 0:
            result.append({"id": it["id"], "ok": False, "grund": "nichts gefunden"})
            continue
        # Komponenten behalten, die das Soll-Rechteck berühren
        inner = np.zeros_like(solid)
        inner[y - y0:y - y0 + h, x - x0:x - x0 + w] = True
        keep_ids = [k for k in range(1, n + 1) if (inner & (lab == k)).any()]
        keep = np.isin(lab, keep_ids) & (win > 0.01)
        ys, xs = np.nonzero(keep)
        if len(ys) == 0:
            result.append({"id": it["id"], "ok": False, "grund": "nichts gefunden"})
            continue
        cy0, cy1, cx0, cx1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        alpha = np.where(keep, win, 0)[cy0:cy1, cx0:cx1]
        part = np.dstack([rgb[y0 + cy0:y0 + cy1, x0 + cx0:x0 + cx1], (alpha * 255).astype(np.uint8)])
        Image.fromarray(part).save(out / f"{it['id']}.png")
        k = part.shape[1] / max(1, w)
        sl = it.get("slice")
        result.append({
            "id": it["id"], "ok": True, "size": [part.shape[1], part.shape[0]],
            "slice": [int(round(v * k)) for v in sl] if sl else None,
            "abweichung_px": [int(x0 + cx0 - x), int(y0 + cy0 - y)],
        })
    (out / "slices.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    _kontrolle(out, result)
    return result


def _kontrolle(out: Path, result: list[dict]) -> None:
    tiles = [(r["id"], Image.open(out / f"{r['id']}.png")) for r in result if r.get("ok")]
    cw, ch = 400, 200
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cw, rows * ch), (120, 110, 100, 255))
    d = ImageDraw.Draw(sheet)
    for i, (name, t) in enumerate(tiles):
        c, r = i % cols, i // cols
        t = t.copy()
        t.thumbnail((cw - 20, ch - 40))
        sheet.alpha_composite(t, (c * cw + 10, r * ch + 10))
        d.text((c * cw + 10, r * ch + ch - 24), name, fill=(255, 255, 255, 255))
    sheet.save(out / "_kontrolle.png")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    res = cut(*sys.argv[1:])
    bad = [r["id"] for r in res if not r.get("ok")]
    print(f"{len(res) - len(bad)} Teile geschnitten" + (f", fehlen: {', '.join(bad)}" if bad else ""))
    sys.exit(1 if bad else 0)
