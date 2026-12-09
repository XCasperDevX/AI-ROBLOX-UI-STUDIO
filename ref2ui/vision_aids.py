"""Hilfen für die Vision-Stufe: Bildgrösse wie Claude sie sieht, Mark-Grid, Zoom und Teilbereiche.

1. Grösse (resized_size): Claude verkleinert grosse Bilder intern. Wir senden das Bild schon in
   dieser Grösse und rechnen die Boxen danach auf das Original zurück (Faktor `scale`). Opus 5.5
   gehört zur High-Res-Stufe (Kante 2576 px, 4784 Bild-Token): 1920x1080 passt unverändert
   (2691 Token), erst grössere Bilder werden verkleinert. Die Standard-Stufe (1568/1568) gälte
   für ältere Modelle und verkleinert 1920x1080 auf 1456x819.
2. Mark-Grid (arxiv 2509.11548): Kopie des Bildes mit Raster, Achsenbeschriftung in
   Original-Pixeln und Zellnummern. Das Modell liest Koordinaten ab, statt sie zu schätzen.
3. Zoom: Ausschnitt [x, y, w, h] in Original-Pixeln, hochskaliert und mit eigenem Raster
   (Achsen weiterhin in Original-Pixeln). Wird als Werkzeug `zoom` angeboten.
4. Teilbereiche (DCGen, arxiv 2406.16386): nach dem Grob-Layout wird jede Gruppe einzeln
   zerlegt; die Boxen im Ausschnitt werden mit dem Versatz zurückgerechnet und zusammengeführt.
"""
from __future__ import annotations

import io
import math

from PIL import Image, ImageDraw, ImageFont

# (max. Kante, max. Bild-Token) je Stufe, Quelle: platform.claude.com/docs/en/build-with-claude/vision-coordinates
TIERS = {"high": (2576, 4784), "standard": (1568, 1568)}
HIGH_RES_MODELS = ("claude-opus-5", "claude-sonnet-5", "claude-fable-5", "claude-opus-4-7", "claude-opus-4-8")


def tier_for(model: str) -> str:
    return "high" if model.startswith(HIGH_RES_MODELS) else "standard"


def resized_size(width: int, height: int, max_edge: int, max_tokens: int) -> tuple[int, int]:
    """Grösse, auf die Claude ein Bild verkleinert (vor dem Auffüllen auf Vielfache von 28)."""
    def fits(w, h):
        return (math.ceil(w / 28) * 28 <= max_edge and math.ceil(h / 28) * 28 <= max_edge
                and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens)
    if fits(width, height):
        return width, height
    if height > width:
        h, w = resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


def fit_for_model(im: Image.Image, model: str) -> tuple[Image.Image, float]:
    """Bild in der Grösse, die das Modell ohne eigenes Verkleinern verarbeitet, und Faktor Original/gesendet."""
    w, h = im.size
    nw, nh = resized_size(w, h, *TIERS[tier_for(model)])
    if (nw, nh) == (w, h):
        return im, 1.0
    return im.resize((nw, nh), Image.LANCZOS), w / nw


def scale_scene(scene: dict, f: float, W: int, H: int) -> dict:
    """Boxen (gesendete Pixel) mit Faktor f auf Original-Pixel zurückrechnen und ins Bild klemmen."""
    def sb(b):
        x, y, w, h = (int(round(v * f)) for v in b)
        x, y = max(0, min(x, W - 1)), max(0, min(y, H - 1))
        return [x, y, max(1, min(w, W - x)), max(1, min(h, H - y))]
    out = dict(scene)
    out["image"] = {"width": W, "height": H}
    out["ignore"] = [dict(i, box=sb(i["box"])) for i in scene.get("ignore", [])]
    out["nodes"] = [dict(n, box=sb(n["box"])) for n in scene.get("nodes", [])]
    return out


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _label(d: ImageDraw.ImageDraw, xy, text, font, fill=(255, 235, 0)):
    x, y = xy
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        d.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0))
    d.text((x, y), text, font=font, fill=fill)


def mark_grid(im: Image.Image, step: int = 100, origin=(0, 0), zoom: float = 1.0, cells: bool = True) -> Image.Image:
    """Raster mit Achsen in Original-Pixeln. origin = Original-Koordinate der linken oberen Ecke,
    zoom = Bildpixel je Original-Pixel. Zellnummern Zeile-Spalte (z. B. C4) in jeder Zelle."""
    out = im.convert("RGB").copy()
    d = ImageDraw.Draw(out, "RGBA")
    W, H = out.size
    ox, oy = origin
    f = _font(max(11, int(13 * max(1.0, min(zoom, 2.0)))))
    x0 = math.ceil(ox / step) * step
    xs = list(range(x0, int(ox + W / zoom) + 1, step))
    y0 = math.ceil(oy / step) * step
    ys = list(range(y0, int(oy + H / zoom) + 1, step))
    for gx in xs:
        px = (gx - ox) * zoom
        d.line([(px, 0), (px, H)], fill=(255, 0, 255, 150), width=1)
        _label(d, (px + 2, 1), str(gx), f)
    for gy in ys:
        py = (gy - oy) * zoom
        d.line([(0, py), (W, py)], fill=(255, 0, 255, 150), width=1)
        _label(d, (1, py + 2), str(gy), f)
    if cells:
        for j, gy in enumerate(ys):
            for i, gx in enumerate(xs):
                name = f"{_col(gy // step)}{gx // step}"
                _label(d, ((gx - ox) * zoom + 3, (gy - oy) * zoom + 16), name, f, fill=(0, 230, 255))
    return out


def _col(n: int) -> str:
    s = ""
    n = int(n)
    while True:
        s = chr(65 + n % 26) + s
        n = n // 26 - 1
        if n < 0:
            return s


def zoom_crop(im: Image.Image, box, max_side: int = 1024, step: int | None = None) -> Image.Image:
    """Ausschnitt [x, y, w, h] (Original-Pixel), hochskaliert bis max_side, mit Raster in Original-Pixeln."""
    W, H = im.size
    x, y, w, h = (int(v) for v in box)
    x, y = max(0, min(x, W - 1)), max(0, min(y, H - 1))
    w, h = max(4, min(w, W - x)), max(4, min(h, H - y))
    crop = im.crop((x, y, x + w, y + h))
    z = max(1.0, min(8.0, max_side / max(w, h)))
    crop = crop.resize((int(round(w * z)), int(round(h * z))), Image.LANCZOS if z < 2 else Image.NEAREST)
    if step is None:
        step = next(s for s in (5, 10, 25, 50, 100, 200) if max(w, h) / s <= 12)
    return mark_grid(crop, step=step, origin=(x, y), zoom=z, cells=False)


def png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def regions(scene: dict, W: int, H: int, pad: int = 12, min_area: int = 120 * 80) -> list[dict]:
    """Teilbereiche für DCGen: oberste Gruppen (parent None) mit Rand; zu kleine werden übersprungen."""
    out = []
    for n in scene.get("nodes", []):
        if n["kind"] != "group" or n.get("parent") is not None:
            continue
        x, y, w, h = n["box"]
        if w * h < min_area:
            continue
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
        out.append({"id": n["id"], "box": [x0, y0, x1 - x0, y1 - y0]})
    return out


def merge_region(base: dict, part: dict, region: dict) -> dict:
    """Knoten eines Teilbereichs (Boxen relativ zum Ausschnitt) in die Gesamtszene übernehmen.
    Knoten mit gleicher id ersetzen die bisherigen; parent None wird zur Gruppe des Bereichs."""
    ox, oy = region["box"][0], region["box"][1]
    nodes = {n["id"]: n for n in base["nodes"]}
    order = [n["id"] for n in base["nodes"]]
    for n in part.get("nodes", []):
        m = dict(n)
        x, y, w, h = m["box"]
        m["box"] = [x + ox, y + oy, w, h]
        if m["id"] == region["id"]:
            m["parent"] = nodes.get(region["id"], m).get("parent")
            m["box"] = nodes.get(region["id"], m)["box"]
        elif m.get("parent") is None:
            m["parent"] = region["id"]
        if m["id"] not in nodes:
            order.append(m["id"])
        nodes[m["id"]] = m
    out = dict(base)
    out["nodes"] = [nodes[i] for i in order]
    for k in ("font_hints",):
        if part.get(k):
            out[k] = {**base.get(k, {}), **part[k]}
    return out
