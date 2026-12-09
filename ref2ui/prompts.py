"""Bild-Aufträge aus den Messprofilen: Spritesheet-Referenz, Layout und Prompt für die gemalten Flächen.

    python -m ref2ui prompts <lauf-ordner> [--out <ordner>] [--only tab1,tab3]
    python -m ref2ui place <lauf-ordner> <sheet.png> [--layout <layout.json>]

prompts: sammelt alle gemalten Bild-Slots (decor, background-artige Flächen, Figuren nur als Stil) eines Laufs,
packt sie massstabsgetreu auf ein 1536x1024-Blatt (Magenta-Hintergrund, Lücken zwischen den Teilen) und schreibt
- <out>/sheet.ref.png    Referenz zum Hochladen in ChatGPT: jedes Teil als Platzhalter in der gemessenen Farbverteilung
                          (eigene Farbfläche von ref2ui, nie ein Ausschnitt aus dem Original)
- <out>/sheet.layout.json Lage jedes Teils (für assets/tools/cut_sheet.py)
- <out>/PROMPT.md         Prompt mit Mass, Seitenverhältnis, Palette (Hex), Oberfläche (aus dem Korn-Profil)
place: zerschneidet das gelieferte Blatt und passt jedes Teil exakt in die Slot-Box (fit_sprite), schreibt es nach
<lauf>/assets/<id>.png. Danach den Lauf erneut bewerten (run mit gleicher Szene nutzt den Fit-Cache).
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

SHEET = (1536, 1024)
GAP = 36
MARGIN = 40
PAINTED = ("decor", "background", "figure", "portrait")


def _surface_words(g):
    if not g:
        return "smooth painted surface"
    a = g.get("amp", 0)
    rough = "very fine grain" if a < 0.02 else "visible fine grain and scratches" if a < 0.05 else "rough, strongly textured stone/metal surface"
    spark = ", small bright scratches and highlights" if g.get("bright", 0.5) > 0.6 else ""
    return rough + spark


RIM_MIN = 0.04      # Rand heller als das Innere -> echter Rahmen
FADE_MIN = 0.08     # Rand deutlich dunkler -> weich auslaufend
LOW_CONTRAST = 0.08 # Inneres kaum heller als die Umgebung -> halbtransparent


def edge_words(gray, box):
    """Rand und Kontrast aus dem Bild gemessen, damit der Generator keine Rahmen, Fasen oder Nieten erfindet."""
    import numpy as np
    x, y, w, h = box
    H, W = gray.shape
    a = gray[max(0, y):y + h, max(0, x):x + w]
    if a.shape[0] < 16 or a.shape[1] < 16:
        return {"rim": False, "fade": False, "low_contrast": False, "words": ""}
    sides = [a[:3].mean() - a[6:12].mean(), a[-3:].mean() - a[-12:-6].mean(),
             a[:, :3].mean() - a[:, 6:12].mean(), a[:, -3:].mean() - a[:, -12:-6].mean()]
    rim = sum(d > RIM_MIN for d in sides) >= 3
    fade = sum(d < -FADE_MIN for d in sides) >= 2
    ring = np.concatenate([gray[max(0, y - 6):max(0, y - 2), x:x + w].ravel(), gray[min(H, y + h + 2):min(H, y + h + 6), x:x + w].ravel()])
    inner = a[10:-10, 10:-10].mean()
    low = ring.size > 0 and abs(inner - ring.mean()) < LOW_CONTRAST
    words = []
    words.append("thin raised rim along the edge" if rim else "NO frame, NO border, NO bevel, NO metal rim: the texture simply ends at a clean edge")
    if fade:
        words.append("edges fade softly into darkness")
    if low:
        words.append("low contrast, almost blends into a dark background (like a semi-transparent overlay)")
    return {"rim": bool(rim), "fade": bool(fade), "low_contrast": bool(low), "words": "; ".join(words)}


SIL_MIN = 0.15      # Mindestkontrast Fläche/Umgebung, damit der Umriss sicher messbar ist
SIL_PAD = 8
HEAT = (24, 8)      # grobe Helligkeitskarte (Spalten, Zeilen): nur Verteilung, keine Details aus dem Original
OUTLINE = (0, 255, 255)


def silhouette(gray, box, ink_boxes=()):
    """Umriss des Teils (Kerben, Fransen, Schrägen) als vereinfachtes Polygon relativ zur Box, sonst None.

    Texte im Teil werden vorher mit der Flächenhelligkeit übermalt, damit sie den Umriss nicht stören."""
    import numpy as np
    try:
        import cv2
    except ImportError:
        return None
    x, y, w, h = box
    P = SIL_PAD
    H, W = gray.shape
    if x - P < 0 or y - P < 0 or x + w + P > W or y + h + P > H or w < 24 or h < 24:
        return None
    a = gray[y - P:y + h + P, x - P:x + w + P].copy()
    inner = float(np.median(a[P + 8:-P - 8, P + 8:-P - 8]))
    for ix, iy, iw, ih in ink_boxes:
        if ix < x or iy < y or ix + iw > x + w or iy + ih > y + h:
            continue  # nur Texte, die ganz im Teil liegen
        x0, y0 = max(0, ix - x + P - 2), max(0, iy - y + P - 2)
        a[y0:max(y0, iy - y + P + ih + 2), x0:max(x0, ix - x + P + iw + 2)] = inner
    bg = float(np.median(np.concatenate([a[:4].ravel(), a[-4:].ravel(), a[:, :4].ravel(), a[:, -4:].ravel()])))
    if abs(inner - bg) < SIL_MIN:
        return None
    a = cv2.medianBlur((a * 255).astype(np.uint8), 5).astype(np.float32) / 255
    thr = bg + 0.3 * (inner - bg)  # nah an der Umgebung: dunkle Zonen im Muster gehören noch zur Fläche
    m = ((a > thr) if inner > bg else (a < thr)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    m = (lab == 1 + int(np.argmax(st[1:, 4]))).astype(np.uint8)
    if m.mean() < 0.3:
        return None
    c = max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
    poly = cv2.approxPolyDP(c, 0.006 * cv2.arcLength(c, True), True)[:, 0, :]
    return [[float(px - P) / w, float(py - P) / h] for px, py in poly]


def heat(gray, box):
    """Grobe Helligkeitsverteilung (HEAT Zellen), weich hochskaliert: zeigt wo es hell/dunkel ist, keine Details."""
    import numpy as np
    x, y, w, h = box
    a = gray[max(0, y):y + h, max(0, x):x + w]
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return im.resize(HEAT, Image.BOX)


FLOW_CELLS = (6, 2)   # Zellen für Strichrichtungs-Pfeile
FLOW_MIN = 0.25       # Mindest-Kohärenz, sonst kein Pfeil (keine klare Richtung)
SPOTS_MAX = 10        # höchstens so viele Licht-Punkte je Teil
SPOT_Z = 4.0          # Licht-Punkt: Hochpass > SPOT_Z * MAD
FLOW_COL = (255, 230, 0)
SPOT_COL = (255, 120, 0)


def texture_map(gray, box, ink_boxes=()):
    """Gemessene Textur als Zeichnung: Strichrichtung je Zelle (Strukturtensor) und die hellsten Lichtpunkte.

    Nur Richtungen und Lagen, keine Pixel aus dem Original. Koordinaten relativ zur Box (0..1)."""
    import numpy as np
    try:
        import cv2
    except ImportError:
        return {"flow": [], "spots": [], "angle": None}
    x, y, w, h = box
    a = gray[max(0, y):y + h, max(0, x):x + w].astype(np.float32)
    if a.shape[0] < 16 or a.shape[1] < 16:
        return {"flow": [], "spots": [], "angle": None}
    hp = a - cv2.GaussianBlur(a, (0, 0), 3)
    keep = np.ones_like(hp, bool)
    B = 5
    keep[:B], keep[-B:], keep[:, :B], keep[:, -B:] = False, False, False, False
    for ix, iy, iw, ih in ink_boxes:  # Schrift zählt nicht zur Textur
        if ix + iw < x or iy + ih < y or ix > x + w or iy > y + h:
            continue
        keep[max(0, iy - y - 6):max(0, iy - y + ih + 6), max(0, ix - x - 6):max(0, ix - x + iw + 6)] = False
    hp = np.where(keep, hp, 0).astype(np.float32)
    gx = cv2.Sobel(hp, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(hp, cv2.CV_32F, 0, 1, ksize=3)
    flow, angles = [], []
    cx_n, cy_n = FLOW_CELLS
    for j in range(cy_n):
        for i in range(cx_n):
            ys, xs = slice(j * h // cy_n, (j + 1) * h // cy_n), slice(i * w // cx_n, (i + 1) * w // cx_n)
            if keep[ys, xs].mean() < 0.5:
                continue
            jxx, jyy, jxy = (gx[ys, xs] ** 2).sum(), (gy[ys, xs] ** 2).sum(), (gx[ys, xs] * gy[ys, xs]).sum()
            coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / max(jxx + jyy, 1e-9)
            if coh < FLOW_MIN:
                continue
            # Gradient-Hauptrichtung + 90° = Strichrichtung; Bildkoordinaten (y nach unten)
            ang = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
            angles.append((ang, coh))
            flow.append([(i + 0.5) / cx_n, (j + 0.5) / cy_n, float(ang), float(coh)])
    angle = None
    if len(angles) >= 3:  # Gesamtrichtung nur, wenn mehrere Zellen übereinstimmend messbar sind
        c = sum(np.cos(2 * t) * k for t, k in angles); s_ = sum(np.sin(2 * t) * k for t, k in angles)
        angle = float(np.degrees(-0.5 * np.arctan2(s_, c))) % 180  # 0 = waagrecht, 45 = nach rechts oben
    v = hp[keep]
    mad = float(np.median(np.abs(v - np.median(v)))) * 1.4826 + 1e-6 if v.size else 1.0
    loc = (hp == cv2.dilate(hp, np.ones((9, 9), np.uint8))) & (hp > SPOT_Z * mad)
    ys, xs = np.nonzero(loc)
    order = np.argsort(-hp[ys, xs])[:SPOTS_MAX]
    spots = [[float(xs[k]) / w, float(ys[k]) / h] for k in order]
    return {"flow": flow, "spots": spots, "angle": angle}


def _angle_words(a):
    if a is None:
        return ""
    if a < 15 or a > 165:
        return "texture strokes run horizontally"
    if 75 < a < 105:
        return "texture strokes run vertically"
    return f"texture strokes run diagonally at about {round(a / 5) * 5:.0f} degrees, " + ("rising to the right" if a < 90 else "falling to the right")


def collect(run: Path, only=None):
    slots = json.loads((run / "assets" / "slots.json").read_text(encoding="utf8"))
    meas = json.loads((run / "work" / "measure.json").read_text(encoding="utf8"))
    import numpy as np
    from . import material
    with Image.open(run / "reference.png") as im:
        ref = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    gray = ref.mean(axis=2)
    inks = [v["ink"] for v in meas.values() if isinstance(v, dict) and v.get("ink")]
    items = []
    for s in slots:
        if s["kind"] not in PAINTED or s["id"] == "background" or s.get("protected") or s.get("method") == "code-line":
            continue
        if only and s["id"] not in only:
            continue
        m = meas.get(s["id"]) or {}
        items.append({"id": s["id"], "box": s["box"], "desc": s.get("prompt", ""), "palette": s.get("palette") or m.get("palette") or [],
                      "material": material.grain(ref, material._region(ref.shape, s["box"])), "edge": edge_words(gray, s["box"]),
                      "shape": silhouette(gray, s["box"], inks), "heat": heat(gray, s["box"]),
                      "texture": texture_map(gray, s["box"], inks),
                      "placeholder": run / s["file"]})
    return items


def pack(items):
    """Regalpackung: grösster gemeinsamer Massstab, bei dem alle Teile mit Lücken auf das Blatt passen."""
    def try_scale(f):
        x, y, row_h, out = MARGIN, MARGIN, 0, []
        for it in sorted(items, key=lambda i: -i["box"][3]):
            w, h = int(it["box"][2] * f), int(it["box"][3] * f)
            if x + w > SHEET[0] - MARGIN:
                x, y, row_h = MARGIN, y + row_h + GAP, 0
            if w > SHEET[0] - 2 * MARGIN or y + h > SHEET[1] - MARGIN:
                return None
            out.append((it, [x, y, w, h]))
            x += w + GAP
            row_h = max(row_h, h)
        return out
    lo, hi = 0.05, 6.0
    best = try_scale(lo)
    for _ in range(30):
        mid = (lo + hi) / 2
        r = try_scale(mid)
        if r:
            lo, best = mid, r
        else:
            hi = mid
    return best, lo


def write(run, out=None, only=None):
    run = Path(run)
    out = Path(out or run / "bildauftrag")
    out.mkdir(parents=True, exist_ok=True)
    items = collect(run, only)
    if not items:
        raise SystemExit("Keine gemalten Bild-Slots im Lauf (decor/background/figure).")
    placed, f = pack(items)
    ref = Image.new("RGB", SHEET, (255, 0, 255))
    d = ImageDraw.Draw(ref)
    layout = {"sheet": "sheet", "size": list(SHEET), "items": []}
    lines = []
    for i, (it, r) in enumerate(placed, 1):
        x, y, w, h = r
        with Image.open(it["placeholder"]) as ph:
            tile = ph.convert("RGBA").resize((w, h), Image.LANCZOS)
        bg = Image.new("RGBA", (w, h), (40, 40, 40, 255))
        tile = Image.alpha_composite(bg, tile).convert("RGB")
        if it.get("heat") is not None:
            # Textur des Platzhalters mit der gemessenen Hell-Dunkel-Verteilung färben (Heatmap)
            from PIL import ImageChops
            hm = it["heat"].resize((w, h), Image.BICUBIC).convert("RGB")
            tile = ImageChops.blend(tile, ImageChops.multiply(tile, hm).point(lambda v: min(255, v * 2)), 0.6)
        mask = Image.new("L", (w, h), 255)
        pts = None
        if it.get("shape"):
            pts = [(x + px * w, y + py * h) for px, py in it["shape"]]
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).polygon([(px - x, py - y) for px, py in pts], fill=255)
        ref.paste(tile, (x, y), mask)
        d.rectangle([x - 1, y - 1, x + w, y + h], outline=(255, 255, 255))
        if pts:
            d.line(pts + pts[:1], fill=OUTLINE, width=3)
        tex = it.get("texture") or {}
        import math
        for fx, fy, ang, coh in tex.get("flow", []):
            cx, cy = x + fx * w, y + fy * h
            L = min(w / FLOW_CELLS[0], h / FLOW_CELLS[1]) * 0.35 * (0.6 + 0.4 * coh)
            dx, dy = math.cos(ang) * L, math.sin(ang) * L
            if dx < 0:
                dx, dy = -dx, -dy
            d.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=FLOW_COL, width=2)
            hx, hy = cx + dx, cy + dy
            for t in (2.6, -2.6):
                d.line([(hx, hy), (hx + math.cos(math.atan2(dy, dx) + t) * 8, hy + math.sin(math.atan2(dy, dx) + t) * 8)], fill=FLOW_COL, width=2)
        for fx, fy in tex.get("spots", []):
            cx, cy = x + fx * w, y + fy * h
            d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], outline=SPOT_COL, width=2)
        d.text((x + 4, y + 4), str(i), fill=(255, 255, 0))
        layout["items"].append({"id": it["id"], "rect": r, "slice": None, "desc": it["desc"], "shape": it.get("shape")})
        pal = ", ".join(it["palette"][:4]) or "as in the placeholder"
        lines.append(f"{i}. {it['desc']}. Size on the sheet {w}x{h} px (aspect {it['box'][2] / max(1, it['box'][3]):.2f}:1, "
                     f"final in game {it['box'][2]}x{it['box'][3]} px). Colours {pal}. Surface: {_surface_words(it['material'])}."
                     + (f" Edge: {it['edge']['words']}." if it.get("edge", {}).get("words") else "")
                     + (f" Texture: {_angle_words((it.get('texture') or {}).get('angle'))}." if (it.get("texture") or {}).get("angle") is not None else "")
                     + ("" if it.get("shape") else " Shape: plain rectangle filling the white box unless the description names notches."))
    ref.save(out / "sheet.ref.png")
    (out / "sheet.layout.json").write_text(json.dumps(layout, indent=1, ensure_ascii=False), encoding="utf8")
    prompt = (
        "Create a game UI sprite sheet, landscape 1536x1024. The attached image is a layout reference: every numbered"
        " placeholder marks the exact position, size and outline of one asset, filled with its measured colour"
        " distribution. Replace each placeholder with a finished, hand-painted version at the same place and size,"
        " keeping its colours and brightness. Keep all assets separated; nothing may touch or overlap."
        " Fully transparent background (if not possible: one flat pure magenta #FF00FF, no gradient, no shadow on it)."
        " No text, letters, numbers, logos or characters."
        " Cyan outlines mark the exact silhouette of an asset (notches, cut corners, frayed or torn sides): follow them"
        " precisely, but do not draw the cyan line itself; the white rectangle is only the bounding box. Inside each"
        " placeholder the brightness distribution is measured: keep the bright and dark zones where they are."
        " Yellow arrows show the measured direction of the texture strokes, orange circles the brightest scratches and"
        " highlights: paint the texture following them, but do not draw the arrows or circles."
        " Keep the style restrained, flat and matte like the placeholders: do NOT add frames, borders, bevels, chamfered"
        " corners, rivets, gems, ornaments or emblems unless an asset below asks for them, and keep any listed emblem as"
        " faint as described.\n\nAssets:\n" + "\n".join(lines))
    (out / "PROMPT.md").write_text(
        "# Bildauftrag aus den Messprofilen\n\n1. In ChatGPT `sheet.ref.png` hochladen, den Prompt unten einfügen, 1536x1024.\n"
        "2. Ergebnis speichern und einbauen: `python -m ref2ui place <lauf> <bild.png>`\n\n```\n" + prompt + "\n```\n",
        encoding="utf8")
    return {"out": str(out), "items": len(placed), "scale": round(f, 3)}


def place(run, sheet, layout=None):
    import sys
    run = Path(run)
    layout = Path(layout or run / "bildauftrag" / "sheet.layout.json")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets" / "tools"))
    from cut_sheet import cut  # noqa: E402
    from .slots import fit_sprite
    tmp = run / "bildauftrag" / "teile"
    cut(str(sheet), str(layout), str(tmp))
    slots = {s["id"]: s for s in json.loads((run / "assets" / "slots.json").read_text(encoding="utf8"))}
    done = []
    for it in json.loads(layout.read_text(encoding="utf8"))["items"]:
        src = tmp / f"{it['id']}.png"
        if not src.exists() or it["id"] not in slots:
            continue
        _, _, w, h = slots[it["id"]]["box"]
        dst = run / "assets" / f"{it['id']}.png"
        fit_sprite(src, (w * 2, h * 2), dst)
        if it.get("shape"):
            clip(dst, it["shape"])
        done.append(it["id"])
    return done


def clip(path, shape):
    """Gemessenen Umriss erzwingen: alles ausserhalb des Polygons wird durchsichtig (Kante 1 px weich)."""
    from PIL import ImageFilter
    with Image.open(path) as im:
        im = im.convert("RGBA")
    w, h = im.size
    m = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m).polygon([(px * w * 4, py * h * 4) for px, py in shape], fill=255)
    m = m.resize((w, h), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.5))
    from PIL import ImageChops
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    im.save(path)
    return path
