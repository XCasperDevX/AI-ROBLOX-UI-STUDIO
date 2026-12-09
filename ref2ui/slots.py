"""Stufe "slots": gemalte Bildbereiche.

Zwei Modi, fest im Code entschieden:
- own_assets=True  (die Person besitzt die Grafik): Ausschnitt mit Alpha-Maske (GrabCut) wird
  direkt zum Asset -> 1:1.
- own_assets=False (fremdes Spiel, Standard): nichts aus dem Bild wird übernommen. Jeder Slot
  bekommt ein eigenes Ersatzbild im gleichen Stil:
    icon       eigene Vektor-Icons aus der Icon-Bibliothek (icons.py), Farbe aus dem Bild gemessen
    portrait   generische Roblox-Block-Büste (eigene Zeichnung) im Kartenausschnitt; im Spiel ersetzt
               durch einen Avatar-Render (Skill roblox-figure-render)
    figure     ViewportFrame + Ersatz-Silhouette; Avatar-Render per Studio (Skill roblox-figure-render)
    background Farbfeld 32x18 (nur Farbverteilung) + prozedurale Sterne, gebacken als PNG
    effect     gebackene Glows (effects.py)
  protected=True (bekannte Figuren, Logos, Marken) wird nie ausgeschnitten, auch nicht mit own_assets.
  Der Slot-Manifest (slots.json) enthält für jeden Slot Box, Maske, Palette und Prompt, damit ein
  Bildgenerator (generators.py) die Slots später füllen kann.

Im Fit-Modus (nur intern, nie exportiert) zeigen Slots den Referenz-Ausschnitt, damit die Diff-Schleife
die UI rund um die Bilder misst und nicht die fehlenden Bilder.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter

from . import config, icons
from .imageops import clip_box, color_field, rgb_of


def file_url(p: Path) -> str:
    """file://-URL mit Inhalts-Hash: der Browser lädt eine neu geschriebene Datei sonst aus dem Cache."""
    import hashlib
    p = Path(p).resolve()
    v = hashlib.sha1(p.read_bytes()).hexdigest()[:10] if p.exists() else "0"
    return p.as_uri() + "?v=" + v


def fit_assets(ref_rgb, scene, outdir: Path, params=None, overlays=None):
    """Referenz-Ausschnitte je Slot (nur Messmodus)."""
    outdir.mkdir(parents=True, exist_ok=True)
    H, W = ref_rgb.shape[:2]
    slots = {}
    u8 = (ref_rgb * 255).astype(np.uint8)
    order = draw_order(scene)
    pos = {nid: i for i, nid in enumerate(order)}
    nodes = {n["id"]: n for n in scene["nodes"]}

    def subtree(root_id):
        out, stack = set(), [root_id]
        while stack:
            c = stack.pop()
            out.add(c)
            stack.extend(m["id"] for m in scene["nodes"] if m["parent"] == c)
        return out

    for n in scene["nodes"]:
        if n["kind"] != "slot":
            continue
        x0, y0, x1, y1 = clip_box(n["box"], W, H)
        if x1 <= x0 or y1 <= y0:
            continue
        p = outdir / f"{n['id']}.png"
        crop = u8[y0:y1, x0:x1].copy()
        alpha = np.full(crop.shape[:2], 255, np.uint8)
        # Texte, die über dem Bild liegen, aus dem Mess-Ausschnitt entfernen (Inpainting): sonst steht der
        # Referenz-Text schon im Bild und die Diff-Schleife kann die Textfarbe beliebig wählen
        tmask = np.zeros(crop.shape[:2], np.uint8)
        for m in scene["nodes"]:
            if m["kind"] == "text" and pos[m["id"]] > pos[n["id"]]:
                bx0, by0, bx1, by1 = clip_box((m["box"][0] - 3, m["box"][1] - 3, m["box"][2] + 6, m["box"][3] + 6), W, H)
                if bx1 > x0 and bx0 < x1 and by1 > y0 and by0 < y1:
                    tmask[max(0, by0 - y0):max(0, by1 - y0), max(0, bx0 - x0):max(0, bx1 - x0)] = 255
        if tmask.any():
            crop = cv2.inpaint(np.ascontiguousarray(crop), tmask, 6, cv2.INPAINT_TELEA)
        # Bereiche, die später gezeichnete fremde Panels (z. B. Tooltip) überdecken, frei lassen,
        # sonst würde die Überdeckung im Messmodus doppelt wirken
        # Ist das Overlay gemessen (overlay.py), wird die Mischung stattdessen rückgerechnet.
        same = subtree(n["parent"]) if n["parent"] else set()
        unmixed = {}
        for m in scene["nodes"]:
            if m["kind"] == "panel" and pos[m["id"]] > pos[n["id"]] and m["id"] not in same:
                if overlays and (overlays.get(m["id"]) or {}).get("applied"):
                    unmixed[m["id"]] = overlays[m["id"]]
                    continue
                bx0, by0, bx1, by1 = clip_box(m["box"], W, H)
                alpha[max(0, by0 - y0):max(0, by1 - y0), max(0, bx0 - x0):max(0, bx1 - x0)] = 0
        if unmixed:
            from .overlay import unmix
            crop, alpha = unmix(crop, (x0, y0), unmixed, alpha)
        Image.fromarray(np.dstack([crop, alpha])).save(p)
        aid = "fit-" + n["id"]
        slots[n["id"]] = {"fit_asset": aid, "assets": {aid: {"file": str(p), "preview": file_url(p), "name": "Mess-" + n["id"]}}}
    return slots


def draw_order(scene):
    """Zeichenreihenfolge wie im Dokument: Baum in Szenen-Reihenfolge, Geschwister nach z."""
    kids = {}
    for i, n in enumerate(scene["nodes"]):
        kids.setdefault(n["parent"], []).append((n.get("z", 1), i, n["id"]))
    out = []

    def walk(pid):
        for _, _, nid in sorted(kids.get(pid, [])):
            out.append(nid)
            walk(nid)
    walk(None)
    return out


# ---------------------------------------------------------------- Ersatzbilder (Export)
def _portrait_placeholder(w, h, palette, path):
    """Generische Roblox-Block-Büste (eigene Zeichnung): Kopf + Schultern, Farben aus der Palette."""
    S = 4
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    skin = (246, 215, 186, 255)
    shirt = tuple(int(c * 255) for c in rgb_of(palette[0] if palette else "#8B5CF6")) + (255,)
    hair = tuple(int(c * 255) for c in rgb_of(palette[1] if len(palette) > 1 else "#3B2A20")) + (255,)
    cx = w * S / 2
    head = w * S * 0.34
    top = h * S * 0.10
    d.rounded_rectangle([cx - head / 2, top, cx + head / 2, top + head], radius=head * 0.18, fill=skin)
    d.rounded_rectangle([cx - head / 2 - 4 * S, top - 4 * S, cx + head / 2 + 4 * S, top + head * 0.35], radius=head * 0.2, fill=hair)
    tw = w * S * 0.86
    ty = top + head * 1.02
    d.rounded_rectangle([cx - tw / 2, ty, cx + tw / 2, h * S + 20 * S], radius=12 * S, fill=shirt)
    ew = head * 0.12
    for ex in (cx - head * 0.2, cx + head * 0.2):
        d.ellipse([ex - ew / 2, top + head * 0.5, ex + ew / 2, top + head * 0.5 + ew * 1.4], fill=(40, 30, 40, 255))
    im = im.resize((w, h), Image.LANCZOS)
    im.save(path)


def _figure_placeholder(w, h, palette, path):
    """Ganzkörper-Silhouette im Roblox-Block-Stil (eigene Zeichnung)."""
    S = 2
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = tuple(int(c * 255) for c in rgb_of(palette[0] if palette else "#C4B5FD")) + (235,)
    leg = tuple(int(c * 255 * 0.8) for c in rgb_of(palette[1] if len(palette) > 1 else "#8B5CF6")) + (235,)
    W2, H2 = w * S, h * S
    cx = W2 / 2
    u = min(W2 / 4.2, H2 / 5.6)
    head = u * 1.2
    y = H2 * 0.04
    d.rounded_rectangle([cx - head / 2, y, cx + head / 2, y + head], radius=head * 0.25, fill=col)
    y += head * 1.02
    d.rounded_rectangle([cx - u, y, cx + u, y + u * 2], radius=u * 0.12, fill=col)
    d.rounded_rectangle([cx - u * 2.05, y, cx - u * 1.05, y + u * 2], radius=u * 0.12, fill=col)
    d.rounded_rectangle([cx + u * 1.05, y, cx + u * 2.05, y + u * 2], radius=u * 0.12, fill=col)
    y += u * 2.02
    d.rounded_rectangle([cx - u, y, cx - u * 0.02, y + u * 2], radius=u * 0.12, fill=leg)
    d.rounded_rectangle([cx + u * 0.02, y, cx + u, y + u * 2], radius=u * 0.12, fill=leg)
    im = im.resize((w, h), Image.LANCZOS)
    im.save(path)


STAR_WORDS = ("stern", "star", "weltraum", "space", "nebel", "galax")


def _background(ref_rgb, ui_ignore_mask, plate_rgb, path, seed=config.FIT_SEED, description=""):
    """Farbfeld aus der Hintergrund-Platte (32x18, nur Verlauf) + prozedurale Struktur:
    Sterne bei Weltraum-Motiven, sonst Korn und Kratzer (Stein, Leder, Metall). Kein Motiv aus dem Bild."""
    H, W = plate_rgb.shape[:2]
    field = color_field(plate_rgb, (32, 18))
    big = cv2.resize(field, (W, H), interpolation=cv2.INTER_CUBIC)
    big = cv2.GaussianBlur(big, (0, 0), 18)
    if not any(w in (description or "").lower() for w in STAR_WORDS):
        _grain(big, plate_rgb, seed).save(path)
        return "colorfield+grain"
    img = Image.fromarray((np.clip(big, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    # Sterne: Dichte und Helligkeit aus kleinen hellen Punkten der Platte geschätzt, Positionen zufällig (Seed)
    L = cv2.cvtColor((plate_rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    tophat = L - cv2.GaussianBlur(L, (0, 0), 4)
    n_stars = int(min(160, max(10, (tophat > 40).sum() / 25)))
    rng = np.random.default_rng(seed)
    d = ImageDraw.Draw(img)
    for _ in range(n_stars):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.choice([0.8, 1.2, 1.8, 2.5], p=[0.5, 0.3, 0.15, 0.05])
        a = int(rng.uniform(120, 255))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 240, 255, a))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img.convert("RGB").save(path)
    return "colorfield+stars"


def _grain(big, plate_rgb, seed):
    """Korn + feine Kratzer, Stärke aus der Feinstruktur der Platte (Standardabweichung), Muster zufällig (Seed)."""
    H, W = big.shape[:2]
    L = cv2.cvtColor((np.clip(plate_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    hf = L - cv2.GaussianBlur(L, (0, 0), 6)
    amp = float(np.clip(np.percentile(np.abs(hf), 90), 0.004, 0.06))
    rng = np.random.default_rng(seed)
    fine = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), 1.0)
    coarse = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), 8.0)
    # Kratzer: gerichtetes Rauschen (Bewegungsunschärfe schräg)
    k = np.zeros((31, 31), np.float32)
    cv2.line(k, (0, 24), (30, 6), 1.0, 1)
    k /= k.sum()
    streak = cv2.filter2D(rng.standard_normal((H, W)).astype(np.float32), -1, k)
    n = 0.5 * fine / (fine.std() + 1e-6) + 0.3 * coarse / (coarse.std() + 1e-6) + 0.6 * streak / (streak.std() + 1e-6)
    n = n / (n.std() + 1e-6) * amp
    out = np.clip(big * (1.0 + 2.2 * n[..., None]), 0, 1)
    return Image.fromarray((out * 255).astype(np.uint8))


def export_assets(ref_rgb, plate_rgb, scene, meas, params, outdir: Path, own_assets=False, renderer=None):
    outdir.mkdir(parents=True, exist_ok=True)
    H, W = ref_rgb.shape[:2]
    slots, manifest = {}, []
    u8 = (ref_rgb * 255).astype(np.uint8)
    for n in scene["nodes"]:
        if n["kind"] != "slot":
            continue
        sid, sk = n["id"], n["slot_kind"]
        m = meas.get(sid, {})
        pal = m.get("palette", [])
        x0, y0, x1, y1 = clip_box(n["box"], W, H)
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        p = outdir / f"{sid}.png"
        method = None
        if own_assets and not n.get("protected"):
            _cutout(u8, (x0, y0, x1, y1), p, kind=sk)
            method = "cutout"
        elif sk == "icon":
            sw = icons.stroke_width(ref_rgb, plate_rgb, (x0, y0, w, h))
            method = icons.render_icon(n.get("description", ""), pal, w, h, p, renderer, stroke=sw)
        elif sk == "portrait":
            _portrait_placeholder(w, h, pal, p)
            method = "placeholder-bust"
        elif sk == "figure":
            _figure_placeholder(w, h, pal, p)
            method = "placeholder-figure"
        elif sk == "decor" and (method := _decor_line(ref_rgb, plate_rgb, (x0, y0, x1, y1), n.get("description", ""), p)):
            pass
        elif sk == "decor":
            # gemalte Flächen (Reiter, Pinselstriche, Texturen): nur Farbverteilung + eigenes Korn, kein Motiv
            sub = ref_rgb[y0:y1, x0:x1]
            gw, gh = max(2, min(12, w // 24)), max(2, min(6, h // 24))
            big = cv2.GaussianBlur(cv2.resize(color_field(sub, (gw, gh)), (w, h), interpolation=cv2.INTER_CUBIC), (0, 0), max(2.0, min(w, h) / 12))
            _grain(big, sub, config.FIT_SEED).save(p)
            method = "colorfield+grain"
        else:
            Image.new("RGBA", (w, h), (255, 255, 255, 40)).save(p)
            method = "placeholder"
        aid = "img-" + sid
        slots[sid] = {"asset": aid, "assets": {aid: {"file": f"assets/{p.name}", "preview": file_url(p), "name": sid,
                                                      "generatedBy": f"ref2ui/{method}", "prompt": n.get("description", "")}}}
        if sk in ("figure", "portrait"):
            slots[sid]["figure"] = {"rig": "R15", "fov": 30 if sk == "figure" else 20}
        manifest.append({"id": sid, "kind": sk, "box": [x0, y0, w, h], "protected": bool(n.get("protected")),
                         "method": method, "palette": pal, "prompt": n.get("description", ""), "file": f"assets/{p.name}"})
    bgp = outdir / "background.png"
    if own_assets and not scene["background"].get("protected"):
        # eigene Grafik: Hintergrund = Referenz ohne UI (Inpainting-Platte)
        Image.fromarray((np.clip(plate_rgb, 0, 1) * 255).astype(np.uint8)).save(bgp)
        bg_method = "plate"
    else:
        bg_method = _background(ref_rgb, None, plate_rgb, bgp, description=scene["background"].get("description", ""))
    slots["__background__"] = {"asset": "img-background", "assets": {"img-background": {
        "file": "assets/background.png", "preview": file_url(bgp), "name": "Background",
        "generatedBy": f"ref2ui/{bg_method}", "prompt": scene["background"]["description"]}}}
    manifest.append({"id": "background", "kind": "background", "box": [0, 0, W, H], "protected": scene["background"]["protected"],
                     "method": bg_method, "prompt": scene["background"]["description"], "file": "assets/background.png"})
    (outdir / "slots.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf8")
    return slots, manifest


LINE_WORDS = ("linie", "strich", "line")
LINE_CTRL = 24  # Stützpunkte des Verlaufs entlang der Linie (glatt, keine Pixel-Kopie)


def _decor_line(ref_rgb, plate_rgb, box, description, path):
    """Geometrische Zierlinie per Code statt Bild-KI (Linien, Striche). Gezeichnet wird eine eigene Linie aus
    gemessenen Parametern: Querschnitt (Dicke, weicher Rand) als Mittel aller Spalten, Helligkeit und Farbe entlang
    der Linie aus LINE_CTRL geglätteten Stützpunkten. So bleiben Lage, Dicke und Auslaufen exakt, ohne Ausschnitt."""
    d = (description or "").lower()
    if not any(w in d for w in LINE_WORDS) or any(w in d for w in ("textur", "pinsel", "reiter", "rahmen")):
        return None
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    vertical = h > w * 2
    if (w if not vertical else h) < 12:
        return None
    sub = ref_rgb[y0:y1, x0:x1].astype(np.float32)
    bg = plate_rgb[y0:y1, x0:x1].astype(np.float32)
    if vertical:
        sub, bg = sub.transpose(1, 0, 2), bg.transpose(1, 0, 2)
    diff = np.clip((sub - bg).max(axis=2), 0, 1)  # Leuchten über dem Hintergrund
    if diff.max() < 0.08:
        return None
    L = diff.shape[1]
    # Querschnitt: Mittel über die hellsten Spalten, normiert
    strong = diff.max(axis=0) >= np.percentile(diff.max(axis=0), 60)
    cross = diff[:, strong].mean(axis=1)
    cross = cross / max(cross.max(), 1e-4)
    # Verlauf entlang: Spaltenmaximum, auf LINE_CTRL Stützpunkte gemittelt und linear interpoliert
    along = diff.max(axis=0)
    ctrl_x = (np.arange(LINE_CTRL) + 0.5) * L / LINE_CTRL
    ctrl = np.array([along[int(i * L / LINE_CTRL):max(int((i + 1) * L / LINE_CTRL), int(i * L / LINE_CTRL) + 1)].mean() for i in range(LINE_CTRL)])
    amp = np.interp(np.arange(L), ctrl_x, ctrl) / max(ctrl.max(), 1e-4)
    # Farbe entlang: Median der hellen Pixel je Stützpunkt
    cols = []
    for i in range(LINE_CTRL):
        a0, a1 = int(i * L / LINE_CTRL), max(int((i + 1) * L / LINE_CTRL), int(i * L / LINE_CTRL) + 1)
        seg, m = sub[:, a0:a1], diff[:, a0:a1] > 0.5 * diff[:, a0:a1].max() if diff[:, a0:a1].max() > 0 else None
        cols.append(np.median(seg[m], axis=0) if m is not None and m.sum() >= 2 else np.array([1.0, 0.85, 0.5]))
    cols = np.array(cols)
    col = np.stack([np.interp(np.arange(L), ctrl_x, cols[:, c]) for c in range(3)], 1)
    alpha = np.clip(cross[:, None] * amp[None, :], 0, 1)
    rgba = np.zeros((alpha.shape[0], L, 4), np.float32)
    rgba[..., :3] = col[None, :, :]
    rgba[..., 3] = alpha
    if vertical:
        rgba = rgba.transpose(1, 0, 2)
    Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8)).save(path)
    return "code-line"


def fit_sprite(src, size, out, pad=0):
    """Generiertes Sprite freistellen (Alpha-Bounding-Box) und exakt in die Slot-Box einpassen:
    seitentreu skaliert, zentriert, transparenter Rand. Die Masse kommen so aus der Szene, die Bild-KI
    liefert nur die Textur."""
    im = Image.open(src).convert("RGBA")
    bb = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox() or (0, 0, im.width, im.height)
    im = im.crop(bb)
    W, H = int(size[0]), int(size[1])
    f = min((W - 2 * pad) / im.width, (H - 2 * pad) / im.height)
    nw, nh = max(1, round(im.width * f)), max(1, round(im.height * f))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    canvas.paste(im.resize((nw, nh), Image.LANCZOS), ((W - nw) // 2, (H - nh) // 2))
    canvas.save(out)
    return {"crop": list(bb), "scale": round(f, 4), "size": [nw, nh]}


CUT_RING = 3          # Pixel um die Box, aus denen die Hintergrundfarbe geschätzt wird
CUT_T0, CUT_T1 = 0.04, 0.16   # Farbabstand zum Hintergrund: darunter durchsichtig, darüber deckend


def _cutout(u8, box, path, kind="icon"):
    """Eigene Grafik 1:1 ausschneiden.

    Flächen (decor, background, ...) bleiben deckend: die Box enthält genau die Pixel des Originals.
    Icons werden vom Hintergrund freigestellt: Hintergrundfarbe aus einem Ring um die Box, Deckung aus dem
    Farbabstand (weiche Kante), Farbe entmischt (pix = a*fg + (1-a)*bg), damit kein Hintergrund-Saum bleibt."""
    x0, y0, x1, y1 = box
    sub = u8[y0:y1, x0:x1].copy()
    h, w = sub.shape[:2]
    if kind != "icon" or w < 4 or h < 4:
        alpha = np.full((h, w), 255, np.uint8)
        Image.fromarray(np.dstack([sub, alpha])).save(path)
        return
    H, W = u8.shape[:2]
    X0, Y0, X1, Y1 = max(0, x0 - CUT_RING), max(0, y0 - CUT_RING), min(W, x1 + CUT_RING), min(H, y1 + CUT_RING)
    big = u8[Y0:Y1, X0:X1].astype(np.float32) / 255
    ring = np.ones(big.shape[:2], bool)
    ring[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
    edge = np.concatenate([sub[:1].reshape(-1, 3), sub[-1:].reshape(-1, 3), sub[:, :1].reshape(-1, 3), sub[:, -1:].reshape(-1, 3)]).astype(np.float32) / 255
    samples = np.concatenate([big[ring], edge]) if ring.any() else edge
    bg = np.median(samples, axis=0)
    f = sub.astype(np.float32) / 255
    dist = np.sqrt(((f - bg) ** 2).sum(axis=2))
    a = np.clip((dist - CUT_T0) / (CUT_T1 - CUT_T0), 0, 1)
    fg = np.where(a[..., None] > 0.02, (f - (1 - a[..., None]) * bg) / np.maximum(a[..., None], 0.02), f)
    out = np.dstack([np.clip(fg, 0, 1) * 255, a * 255]).round().astype(np.uint8)
    Image.fromarray(out, "RGBA").save(path)
