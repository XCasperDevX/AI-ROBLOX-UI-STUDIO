"""Analyse eines Komponenten-Laufs als eigenes Ergebnis: spec.json, SPEC.md und Annotationsbögen.

Eingabe ist ein Lauf der Stufe components (herausgelöste Texturen dienen nur als Messobjekt). Ausgabe:

  spec.json                 jede Komponente nur als Zahlen (ref2ui/spec.py), alle Instanzen mit Lage, Texte, Bild-Slots
  SPEC.md                   dasselbe als lesbare Bauanleitung
  annotation-karte.jpg      die ganze UI mit nummerierten Kästen (was beschrieben ist, was offen ist)
  annotation-<n>.png        je Komponente: Vorlage mit Messlinien, neu allein aus der Spez, Abweichung, Farbfelder
  annotation-icons.png      je Icon: Vorlage, neu allein aus den Vielecken der Spez, beides übereinander
  spez-vorschau.png         die ganze UI allein aus spec.json gezeichnet (kein Pixel der Vorlage; Bilder als Platzhalter)
  spez-vergleich.jpg        Vorlage und Vorschau nebeneinander

Der Nachbau (z. B. React-Luau) arbeitet nur mit spec.json. Die Gegenprobe hier zeichnet allein aus der Spez.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import components as C
from . import contact
from . import icon_spec
from . import layers as L
from . import spec as S

SPEC_OK = 0.90                               # ab dieser Treue (weich) gilt eine Komponente als beschrieben


def _load(run, t):
    tex = np.asarray(Image.open(run / t["file"]).convert("RGBA")).astype(np.float32)
    mp = run / t["mask"] if t.get("mask") else None
    seen = (np.asarray(Image.open(mp).convert("L")) > 127) if mp and mp.exists() else np.ones(tex.shape[:2], bool)
    return tex, seen


def _edge_depth(lum, ok, body, rows, side, far):
    """Dunkler Saum über (side -1) oder unter (+1) den Zeichen: Helligkeit je Abstand 1..9 von der Tintenkante,
    nur in Spalten, in denen ein Zeichen bis an die Kante reicht. far = Helligkeit der Fläche dahinter.
    Liefert (Dicke, Pixelmaske): Dicke = wie weit der Saum dunkler bleibt als die Mitte zwischen Saum und Fläche."""
    edge = rows[0] if side < 0 else rows[-1]
    near = body[max(edge - 2, 0):edge + 3].any(0)
    prof, masks = [], []
    for d in range(1, 10):
        y = edge + side * d
        if y < 0 or y >= lum.shape[0]:
            break
        m = near & ok[y]
        if m.sum() < 4:
            break
        prof.append(float(np.median(lum[y][m])))
        row = np.zeros(lum.shape, bool)
        row[y] = m
        masks.append(row)
    if len(prof) < 3:
        return 0, None
    low = min(prof[:4])
    if low > far - 18:
        return 0, None
    half = (low + far) / 2.0
    thick = 0
    for d, p in enumerate(prof):
        if p > half and d > 0:
            break
        if p <= half:
            thick = d + 1
    return thick, (np.any(masks[:thick], 0) if thick else None)


def text_measure(a, box):
    """Schrift in einem Bild vermessen (a: RGBA 0..255, box: Kasten des Textes darin).

    Die Zeichen sind die Helligkeitsklasse (Otsu), von der im Inneren mehr übrig bleibt, wenn alles wegfällt, was am
    Rand des Kastens hängt. Daraus: Kasten der Tinte (ohne Kontur), Farbe (oben/unten, falls Verlauf), Kontur (Farbe,
    Dicke aus dem Saum über den Zeichen) und Schatten (Saum unten dicker als oben).
    """
    H, W = a.shape[:2]
    pad = 10                                                     # Umfeld für Kontur und Hintergrund
    x0, y0 = max(0, int(box[0]) - pad), max(0, int(box[1]) - pad)
    x1, y1 = min(W, int(math.ceil(box[0] + box[2])) + pad), min(H, int(math.ceil(box[1] + box[3])) + pad)
    sub = a[y0:y1, x0:x1]
    ok = sub[..., 3] > 200
    inner = np.zeros(ok.shape, bool)                             # der Kasten selbst (+2 px)
    inner[max(int(box[1]) - 2 - y0, 0):int(math.ceil(box[1] + box[3])) + 2 - y0, max(int(box[0]) - 2 - x0, 0):int(math.ceil(box[0] + box[2])) + 2 - x0] = True
    if (ok & inner).sum() < 16:
        return {}
    lum = sub[..., 0] * 0.299 + sub[..., 1] * 0.587 + sub[..., 2] * 0.114
    thr, _ = cv2.threshold(lum[ok & inner].astype(np.uint8).reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    def glyphs(cls):
        """Teile einer Klasse, die ganz im Kasten liegen (Zeichen), ohne Krümel."""
        n, lab, st, _ = cv2.connectedComponentsWithStats((cls & ok).astype(np.uint8), connectivity=8)
        if n < 2:
            return np.zeros(ok.shape, bool)
        keep = np.zeros(n, bool)
        for i in range(1, n):
            comp = lab == i
            keep[i] = st[i, cv2.CC_STAT_AREA] >= 3 and (comp & inner).sum() >= 0.9 * comp.sum()
        out = keep[lab]
        if out.any():                                            # Krümel weit unter der Grösse der Zeichen fallen weg
            big = max(st[i, cv2.CC_STAT_AREA] for i in range(1, n) if keep[i])
            for i in range(1, n):
                if keep[i] and st[i, cv2.CC_STAT_AREA] < 0.03 * big:
                    out[lab == i] = False
        return out
    light, dark = glyphs(lum > thr), glyphs(lum <= thr)
    light_text = light.sum() >= dark.sum()
    body = light if light_text else dark
    if body.sum() < 8:
        return {}
    ring = None
    if not light_text:
        # helle Zeichen mit dunkler Kontur auf heller Fläche: das Dunkle ist nur der Saum, die Zeichen sind sein Inneres
        ff = (~dark).astype(np.uint8)
        canvas = np.pad(ff, 1, constant_values=1)
        cv2.floodFill(canvas, np.zeros((canvas.shape[0] + 2, canvas.shape[1] + 2), np.uint8), (0, 0), 2)
        holes = (canvas[1:-1, 1:-1] == 1) & ok
        if holes.sum() >= 0.6 * dark.sum() and float(np.median(lum[holes])) > thr:
            ring, body, light_text = dark, holes, True
    rows, cols = np.where(body.any(1))[0], np.where(body.any(0))[0]
    core = cv2.erode(body.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    core = core if core.sum() >= 12 else body
    rgb = sub[..., :3]
    out = {"color": S._hex(np.median(rgb[core], 0)), "ink_height": int(rows[-1] - rows[0] + 1),
           "ink_box": [int(x0 + cols[0]), int(y0 + rows[0]), int(cols[-1] - cols[0] + 1), int(rows[-1] - rows[0] + 1)]}
    yy = np.where(core)[0]
    if yy.max() - yy.min() >= 8:                                 # Verlauf von oben nach unten?
        cut = np.percentile(yy, [30, 70])
        ys = np.arange(core.shape[0])[:, None]
        top, bot = np.median(rgb[core & (ys <= cut[0])], 0), np.median(rgb[core & (ys >= cut[1])], 0)
        if float(np.abs(top - bot).max()) >= 22:
            out["gradient"] = {"top": S._hex(top), "bottom": S._hex(bot)}
    if ring is not None:
        edge = (cv2.dilate(body.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & ~body
        out["outline"] = {"color": S._hex(np.median(rgb[ring], 0)), "thickness": int(max(1, round(ring.sum() / max(edge.sum(), 1))))}
        out["outline_color"] = out["outline"]["color"]
    elif light_text:
        dist = cv2.distanceTransform((~body).astype(np.uint8), cv2.DIST_L2, 3)
        away = ok & (dist > 5.0)
        if away.sum() >= 20:
            far = float(np.median(lum[away]))                    # fast schwarze Fläche dahinter: eine Kontur wäre nicht zu unterscheiden
            up, m_up = _edge_depth(lum, ok, body, rows, -1, far)
            down, m_dn = _edge_depth(lum, ok, body, rows, +1, far)
            if up and far >= 35 and up <= max(3, round(0.25 * out["ink_height"])) and float(np.median(lum[core])) - far >= 40:
                out["outline"] = {"color": S._hex(np.median(rgb[m_up], 0)), "thickness": int(up)}
                out["outline_color"] = out["outline"]["color"]
                if 2 <= down - up <= 6:
                    out["shadow"] = {"dy": int(down - up), "color": S._hex(np.median(rgb[m_dn], 0))}
    return out


def _text_info(run, tid, place=None, box=None):
    """Text vermessen: am Bild der Vorlage im Kasten der Szene (die Text-Textur des Laufs trägt Reste der Umgebung)."""
    ref = run / "reference.png"
    if ref.exists() and box:
        a = _ref_rgba(ref)
        return text_measure(a, box)
    f = run / "assets" / "components" / f"text-{tid}.png"
    if not f.exists() or not place:
        return {}
    a = np.asarray(Image.open(f).convert("RGBA")).astype(np.float32)
    box = box or [place["x"], place["y"], place["w"], place["h"]]
    out = text_measure(a, [box[0] - place["x"], box[1] - place["y"], box[2], box[3]])
    if out.get("ink_box"):
        out["ink_box"][0] += int(place["x"])
        out["ink_box"][1] += int(place["y"])
    return out


_REF = {}


def _ref_rgba(path):
    key = str(path)
    if key not in _REF:
        _REF.clear()
        _REF[key] = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    return _REF[key]


def _share_icons(images, measured):
    """Icons benennen und teilen: gleiche Komponente, Variante und Grösse = ein Icon (die am besten getroffene Messung).
    Setzt bei den Bild-Einträgen das Feld icon (Name in doc["icons"]) und gibt die Icons zurück."""
    groups = {}
    for im in images:
        if im["id"] not in measured:
            continue
        key = ((im["component"], im.get("variant") or "", im["box"][2], im["box"][3]) if im.get("component") else (im["id"],))
        groups.setdefault(key, []).append(im)
    out = {}
    for key, members in groups.items():
        best = max(members, key=lambda m: measured[m["id"]]["check"]["fidelity"])
        name = "-".join(str(k) for k in key[:2] if k) if len(key) > 1 else key[0]
        while name in out:
            name += "-b"
        out[name] = {**measured[best["id"]], "measured_at": best["id"]}
        for m in members:
            m["icon"] = name
            m["note"] = "Icon: als Vielecke beschrieben (icons), per Code zeichenbar"
    return out


def _icon_sheet(doc, ref, path):
    """Bogen der Icons: Vorlage | allein aus den Vielecken gezeichnet | über der Vorlage (zum Prüfen der Lage)."""
    k, tiles = 4, []
    f = C._font(13)
    for im in doc["images"]:
        ic = doc["icons"].get(im.get("icon") or "")
        if not ic:
            continue
        x, y, w, h = [int(round(v)) for v in im["box"]]
        if x < 0 or y < 0 or y + h > ref.shape[0] or x + w > ref.shape[1]:
            continue
        orig = ref[y:y + h, x:x + w]
        a = cv2.resize(icon_spec.draw(ic), (w, h), interpolation=cv2.INTER_AREA) if list(ic["size"]) != [w, h] else icon_spec.draw(ic)
        al = a[..., 3:4] / 255.0
        t = Image.new("RGB", (max(3 * w * k + 8, 400), h * k + 34), (25, 25, 28))
        for j, img in enumerate((orig, a[..., :3] * al + 18.0 * (1 - al), a[..., :3] * al + orig * (1 - al))):
            t.paste(Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((w * k, h * k), Image.NEAREST), (j * (w * k + 4), 34))
        d = ImageDraw.Draw(t)
        d.text((2, 1), f"{im['id']}  ->  {im['icon']}", fill=(240, 240, 245), font=f)
        d.text((2, 17), f"{len(ic['layers'])} Schicht(en), {sum(len(l['polygons']) for l in ic['layers'])} Vielecke, "
                        f"{sum(len(p) for l in ic['layers'] for p in l['polygons'])} Punkte, Treue {ic['check']['fidelity'] * 100:.0f} %",
               fill=(170, 170, 180), font=f)
        tiles.append(t)
    cols = 3
    cw = max(t.width for t in tiles) + 8
    ys, pos = [0] * cols, []
    for t in tiles:
        c = int(np.argmin(ys))
        pos.append((c * cw, ys[c]))
        ys[c] += t.height + 8
    sheet = Image.new("RGB", (cw * cols, max(ys)), (0, 0, 0))
    for t, p_ in zip(tiles, pos):
        sheet.paste(t, p_)
    sheet.save(path)
    return path


def analyze(run, scene_path, out=None, log=print):
    run = Path(run)
    out = Path(out) if out else run / "spec"
    out.mkdir(parents=True, exist_ok=True)
    info = json.loads((run / "components.json").read_text())
    scene = json.loads(Path(scene_path).read_text())
    nodes = {n["id"]: n for n in scene["nodes"]}
    place = {p["id"]: p for p in info["placement"]}
    comps, cards = {}, []
    for t in info["texture_list"]:
        if t["kind"] not in ("panel", "bar"):
            continue
        entry = {"component": t.get("component") or ("ProgressBar" if t["kind"] == "bar" else t["name"]), "variant": t.get("variant") or "",
                 "size": t["size"], "seen": t.get("seen", 1.0)}
        tex, seen = _load(run, t)
        try:
            sp = S.measure(tex, seen, t["kind"], symbols=True)   # Läufe der Stufe components sind eigene Grafik (--own-assets)
            res, img, de = S.check(sp, tex, seen)
            entry.update({"spec": sp, "check": res, "status": "beschrieben" if res["soft"] >= SPEC_OK else "unvollständig"})
            cards.append([t["name"], entry, tex, seen, img, de])
        except Exception as e:                                   # Form passt nicht ins Modell: offen, ehrlich benannt
            entry.update({"status": "offen", "reason": f"{type(e).__name__}: {str(e)[:80]}"})
        comps[t["name"]] = entry
    _share_plates(cards)
    inst, texts, images, icons = [], [], [], {}
    ref_img = _ref_rgba(run / "reference.png")[..., :3] if (run / "reference.png").exists() else None
    tex_by = {t["name"]: t for t in info["texture_list"]}
    for order, n in enumerate(scene["nodes"]):
        p = place.get(n["id"])
        box = [p["x"], p["y"], p["w"], p["h"]] if p else [int(round(v)) for v in n["box"]]
        base = {"id": n["id"], "parent": n.get("parent"), "z": n.get("z"), "order": order, "box": box}
        if n["kind"] == "text":
            texts.append({**base, "box": [int(round(v)) for v in n["box"]], "text": n.get("text", ""), "align": n.get("align"),
                          "font": {"family": scene.get("font_hints", {}).get(n.get("font_role"), scene.get("font_family")), "role": n.get("font_role")},
                          **_text_info(run, n["id"], p, n["box"])})
        elif n["kind"] == "slot" and p and (tex_by.get(p["texture"]) or {}).get("veil"):
            v = tex_by[p["texture"]]["veil"]                     # Schleier über dem Scroll-Bereich: reiner Verlauf, also Zahlen
            inst.append({**base, "component": "Veil", "status": "beschrieben",
                         "veil": {"color": S._hex(np.array(v["color"]) * 255.0), "direction": v["direction"],
                                  "alpha_0_at": v["ramp"][0], "alpha_1_at": v["ramp"][1],
                                  "note": "eine Farbe, Deckung steigt linear von 0 (bei alpha_0_at px ab oberer Kante) auf 1 (bei alpha_1_at)"}})
        elif n["kind"] == "slot":
            images.append({**base, "slot": n.get("slot_kind"), "description": n.get("description", ""), "component": n.get("component"),
                           "variant": n.get("variant"), "note": "Bild oder Icon: nicht aus Zahlen baubar, eigenes Bild oder Vektor nötig"})
            if n.get("slot_kind") == "icon" and ref_img is not None and not n.get("protected"):
                ic = icon_spec.measure(ref_img, box)             # eigene Grafik: Icon als Vielecke beschreiben
                if ic:
                    icons[n["id"]] = ic
        elif p:
            e = comps.get(p["texture"], {})
            inst.append({**base, "component": e.get("component", n.get("component")), "variant": e.get("variant", n.get("variant", "")),
                         "spec": p["texture"], "value": (e.get("spec") or {}).get("value"), "status": e.get("status", "offen")})
        else:
            inst.append({**base, "component": n.get("component") or n["kind"], "status": "Gruppe" if n["kind"] == "group" else "offen",
                         **({"layout": n["layout"], "clip": n.get("clip", False)} if n.get("layout") else {})})
    doc = {"version": S.SPEC_VERSION, "source": {"size": [scene["image"]["width"], scene["image"]["height"]]},
           "note": "Alle Masse in px der Vorlage. Kein Pixel der Vorlage ist enthalten; `check` ist die Treue einer Fassung, "
                   "die allein aus `spec` gezeichnet wurde, gemessen im Bereich der Komponente.",
           "components": comps, "instances": inst, "texts": texts, "images": images}
    doc["icons"] = _share_icons(images, icons)
    (out / "spec.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    (out / "SPEC.md").write_text(markdown(doc))
    files = [out / "spec.json", out / "SPEC.md", _map(run, doc, out / "annotation-karte.jpg")]
    files += _cards(cards, out)
    ref = run / "reference.png"
    if doc["icons"] and ref_img is not None:
        files.append(_icon_sheet(doc, ref_img, out / "annotation-icons.png"))
    pv = preview(doc, out, ref if ref.exists() else None)
    files += pv["files"]
    n_ok = sum(1 for e in comps.values() if e["status"] == "beschrieben")
    n_ic = sum(1 for i in images if i.get("icon"))
    log(f"[analyze] {n_ok} von {len(comps)} Komponenten-Texturen beschrieben, {len(texts)} Texte, {len(images)} Bilder/Icons "
        f"({n_ic} Icons als Vielecke, {len(doc['icons'])} verschiedene) -> {out}")
    if pv.get("fidelity") is not None:
        log(f"[analyze] Vorschau allein aus der Spez: {pv['fidelity'] * 100:.1f} % der gemessenen Fläche treffen die Vorlage "
            f"(ohne Texte und Bilder, {pv['covered'] * 100:.0f} % des Bildes)")
    return {"out": str(out), "files": [str(f) for f in files], "preview": {k: v for k, v in pv.items() if k not in ("files", "mask")},
            "components": {k: {"status": e["status"], **(e.get("check") or {})} for k, e in comps.items()}}


def _share_plates(cards):
    """Varianten einer Komponente (gleiche Grösse, Tafel) bekommen dieselbe Form: Median von Kanten und Eckschrägen,
    Ecken nur aus Varianten, in denen dort etwas gemessen wurde. Rahmen und Fläche werden damit neu gemessen."""
    groups = {}
    for c in cards:
        e = c[1]
        if e["spec"]["kind"] == "plate":
            groups.setdefault((e["component"], tuple(e["size"])), []).append(c)
    for members in groups.values():
        if len(members) < 2:
            continue
        box = [float(np.median([m[1]["spec"]["box"][i] for m in members])) for i in range(4)]
        ch = []
        for key in ("tl", "tr", "br", "bl"):
            vals = [m[1]["spec"]["chamfer"][key] for m in members]
            pos = [v for v in vals if v >= 3.0]
            ch.append(float(np.median(pos)) if len(pos) * 2 >= len(vals) else 0.0)
        for m in members:
            name, e, tex, seen = m[:4]
            sp = S.plate_spec(tex, seen, {"box": box, "chamfer": ch})
            sp["shared_shape"] = True
            res, img, de = S.check(sp, tex, seen)
            e.update({"spec": sp, "check": res, "status": "beschrieben" if res["soft"] >= SPEC_OK else "unvollständig"})
            m[4], m[5] = img, de


# ---------------------------------------------------------------- Vorschau allein aus spec.json

def _text_font(size, heavy=True):
    d = os.environ.get("ROBLOX_FONTS_DIR", "")
    for p in ((Path(d) / ("Montserrat-Black.ttf" if heavy else "Montserrat-Bold.ttf")) if d else None,
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            if p:
                return ImageFont.truetype(str(p), size)
        except OSError:
            continue
    return ImageFont.load_default()


def preview(doc, out, reference=None):
    """Die ganze UI nur aus spec.json: Komponenten aus ihren Zahlen gezeichnet, Texte grob gesetzt, Bilder als Platzhalter.
    Reihenfolge nach z und Lage im Baum, Kinder eines Scroll-Bereichs werden auf ihn zugeschnitten.
    Mit reference: Vergleichsbild und Treue auf der Fläche der Komponenten (ohne Text- und Bild-Kästen)."""
    out = Path(out)
    W, H = doc["source"]["size"]
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    covered = np.zeros((H, W), bool)
    holes = np.zeros((H, W), bool)
    cache = {}
    every = [(0, i) for i in doc["instances"]] + [(1, i) for i in doc["images"]] + [(2, t) for t in doc["texts"]]
    by_id = {it["id"]: it for _, it in every}

    def clip_of(it):
        """Kasten des nächsten Vorfahren mit clip (Scroll-Bereich) oder das ganze Bild."""
        p, guard = by_id.get(it.get("parent")), 0
        while p is not None and guard < 20:
            if p.get("clip"):
                x, y, w, h = p["box"]
                return max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
            p, guard = by_id.get(p.get("parent")), guard + 1
        return 0, 0, W, H

    def put(rgba, x, y, clip):
        """RGBA-Feld (float 0..255) an (x, y) über die Leinwand legen, auf clip beschnitten: liefert den Ausschnitt."""
        x0, y0, x1, y1 = max(x, clip[0]), max(y, clip[1]), min(x + rgba.shape[1], clip[2]), min(y + rgba.shape[0], clip[3])
        if x1 <= x0 or y1 <= y0:
            return None
        part = np.clip(rgba[y0 - y:y1 - y, x0 - x:x1 - x], 0, 255).astype(np.uint8)
        canvas.alpha_composite(Image.fromarray(part, "RGBA"), (x0, y0))
        return x0, y0, x1, y1

    for kind, it in sorted(every, key=lambda q: (q[1].get("z") or 0, q[1].get("order") or 0)):
        x, y, w, h = [int(v) for v in it["box"]]
        clip = clip_of(it)
        if kind == 0 and it.get("veil"):
            v = it["veil"]
            ys = np.arange(h) + 0.5
            al = np.clip((ys - v["alpha_0_at"]) / (v["alpha_1_at"] - v["alpha_0_at"]), 0, 1)
            rgba = np.concatenate([np.broadcast_to(np.array(S._rgb(v["color"]), float), (h, w, 3)),
                                   np.broadcast_to((al * 255.0)[:, None, None], (h, w, 1))], -1)
            put(rgba, x, y, clip)
        elif kind == 0:
            e = doc["components"].get(it.get("spec") or "")
            if not e or not e.get("spec"):
                continue
            if it["spec"] not in cache:
                cache[it["spec"]] = (S.draw(e["spec"]), S.region(e["spec"]))
            img, reg = cache[it["spec"]]
            r = put(img, x, y, clip)
            if r:
                x0, y0, x1, y1 = r
                covered[y0:y1, x0:x1] |= reg[y0 - y:y1 - y, x0 - x:x1 - x] & (img[y0 - y:y1 - y, x0 - x:x1 - x, 3] > 250)
        else:
            x0, y0, x1, y1 = max(x, clip[0]), max(y, clip[1]), min(x + w, clip[2]), min(y + h, clip[3])
            if x1 <= x0 or y1 <= y0:
                continue
            holes[max(y0 - 3, 0):y1 + 3, max(x0 - 3, 0):x1 + 3] = True
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            ic = (doc.get("icons") or {}).get(it.get("icon") or "") if kind == 1 else None
            if ic:                                               # Icon: allein aus den Vielecken der Spez
                a = icon_spec.draw(ic)
                if a.shape[:2] != (h, w):
                    a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
                layer.alpha_composite(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA"), (x, y))
            elif kind == 1:                                      # Bild: Platzhalter, kein Inhalt aus der Vorlage
                d.rectangle([x, y, x + w - 1, y + h - 1], fill=(150, 150, 170, 46), outline=(215, 215, 230, 150))
                d.line([x, y, x + w - 1, y + h - 1], fill=(215, 215, 230, 80))
                d.line([x, y + h - 1, x + w - 1, y], fill=(215, 215, 230, 80))
            else:
                txt = it.get("text") or ""
                heavy = it["font"].get("role") not in ("soft", "plain", "caps")
                size = max(6, int(h * 1.05))
                f = _text_font(size, heavy)
                bb = d.textbbox((0, 0), txt, font=f)
                while size > 6 and (bb[2] - bb[0] > w or bb[3] - bb[1] > h):
                    size -= 1
                    f = _text_font(size, heavy)
                    bb = d.textbbox((0, 0), txt, font=f)
                tx = x if it.get("align") == "left" else x + w - (bb[2] - bb[0]) if it.get("align") == "right" else x + (w - (bb[2] - bb[0])) // 2
                oc = it.get("outline_color")
                d.text((tx - bb[0], y + (h - (bb[3] - bb[1])) // 2 - bb[1]), txt, font=f, fill=it.get("color") or "#FFFFFF",
                       stroke_width=2 if oc and size >= 18 else 0, stroke_fill=oc)
            canvas.alpha_composite(layer.crop((x0, y0, x1, y1)), (x0, y0))
    f1 = out / "spez-vorschau.png"
    canvas.save(f1)
    res = {"files": [f1], "fidelity": None}
    if reference is not None:
        ref = np.asarray(Image.open(reference).convert("RGB").resize((W, H))).astype(np.float32)
        bg = Image.new("RGB", (W, H), (12, 10, 18))
        bg.paste(canvas, (0, 0), canvas)
        pv = np.asarray(bg).astype(np.float32)
        m = covered & ~holes
        de = L.delta_e(L.srgb_to_lab(pv / 255.0), L.srgb_to_lab(ref / 255.0))
        res.update({"fidelity": round(float((de[m] < 8).mean()), 4) if m.any() else None, "covered": round(float(m.mean()), 3)})
        res["mask"] = m
        side = Image.new("RGB", (W, H * 2 + 60), (10, 10, 14))
        dd = ImageDraw.Draw(side)
        dd.text((10, 6), "Vorlage", fill=(235, 235, 240), font=C._font(16))
        side.paste(Image.fromarray(ref.astype(np.uint8)), (0, 28))
        dd.text((10, H + 34), "Vorschau allein aus spec.json (kein Pixel der Vorlage; Bilder und Icons als Platzhalter, Texte grob gesetzt)",
                fill=(235, 235, 240), font=C._font(16))
        side.paste(bg, (0, H + 58))
        f2 = out / "spez-vergleich.jpg"
        side.save(f2, quality=88)
        res["files"].append(f2)
    return res


# ---------------------------------------------------------------- lesbare Bauanleitung

def _md_gradient(g):
    return ", ".join(f"{k['c']} bei {k['t'] * 100:.0f} %" for k in g)


def _md_extras(sp):
    o = []
    sh = sp.get("shade")
    if sh:
        g = sh["delta"]
        o.append(f"- Farbfeld über der Fläche (Wolken, schräge Verläufe): Raster alle {sh['step']} px, {len(g[0])} x {len(g)} Punkte, "
                 f"Abweichung bis {max(abs(v) for r in g for c in r for v in c)} Farbstufen (Werte in spec.json, `shade.delta`).")
    sy = sp.get("symbol")
    if sy:
        for ly in sy["layers"]:
            for pl in ly["polygons"]:
                o.append(f"- Symbol, Vieleck in {ly['c']}: " + " ".join(f"{x},{y}" for x, y in pl) + ".")
    return o


def markdown(doc):
    o = ["# Bauanleitung aus der Analyse", "",
         "Alle Masse in px der Vorlage. Diese Datei und `spec.json` enthalten nur gemessene Zahlen, keine Bildausschnitte.",
         "Treue = Anteil der Pixel mit Farbabstand unter 8, wenn die Komponente allein aus diesen Zahlen gezeichnet wird.", ""]
    o += ["## Übersicht", "", "| Komponente | Variante | Grösse | Stand | Treue streng | Treue weich |", "|---|---|---|---|---|---|"]
    for name, e in doc["components"].items():
        c = e.get("check") or {}
        o.append(f"| {e['component']} | {e['variant'] or name} | {e['size'][0]}x{e['size'][1]} | {e['status']} | "
                 f"{c.get('strict', 0) * 100:.1f} % | {c.get('soft', 0) * 100:.1f} % |" if c else
                 f"| {e['component']} | {e['variant'] or name} | {e['size'][0]}x{e['size'][1]} | {e['status']} | – | – |")
    for name, e in doc["components"].items():
        sp = e.get("spec")
        if not sp:
            continue
        o += ["", f"## {name}", ""]
        o += _md_extras(sp)
        if sp["kind"] == "bar":
            c = sp["capsule"]
            o += [f"- Form: Kapsel von x {c['x0']} bis {c['x1']}, Mitte y {c['yc']}, Radius {c['radius']} (Höhe {2 * c['radius']:.1f}).",
                  f"- Wert: {sp['value']} (Füllung endet bei x0 + Wert * Länge).",
                  "- Schiene quer (v = -1 oben, +1 unten): " + ", ".join(f"{p['c']} bei {p['v']}" for p in sp["track"]["across"]) + ".",
                  "- Füllung längs (UIGradient): " + _md_gradient(sp["fill"]["columns"]) + ".",
                  "- Füllung quer (Helligkeit R,G,B und Deckung): " + ", ".join(f"{p['f']} / {p['a']} bei {p['v']}" for p in sp["fill"]["across"]) + "."]
            g = sp.get("glint")
            if g and g["kind"] == "bead":
                o.append(f"- Knauf am Ende der Füllung: {g['width']}x{g['height']} px, Rundung {g['radius']}, Farbe von oben nach unten "
                         + ", ".join(r["c"] for r in g["rows"]) + ".")
            elif g and g["kind"] == "star":
                o.append(f"- Glanzpunkt am Ende der Füllung: vierzackiger Stern, Farbe {g['c']}, Deckung {g['a']}, Zacken links {g['left']}, "
                         f"rechts {g['right']}, oben {g['up']}, unten {g['down']} px, Einzug p {g['p']}, voller Kern bis {g['core']}; "
                         f"Versatz zur Füllgrenze {g['dx']}/{g['dy']}. Formel: {g['note']}.")
            elif g:
                o.append(f"- Glanzpunkt am Ende der Füllung: Farbe {g['c']}, Deckung {g['a']}, läuft aus nach links {g['left']}, rechts {g['right']}, "
                         f"oben {g['up']}, unten {g['down']} px (Gauss-Breite); Versatz {g['dx']}/{g['dy']}.")
            if sp.get("lower_half_mirrored"):
                o.append("- Hinweis: die untere Hälfte ist in der Vorlage verdeckt und wurde aus der oberen gespiegelt.")
            o.append(f"- Füllgrenze: {sp['fill']['end_softness']} px weich.")
            continue
        if sp["kind"] == "plate":
            b, c = sp["box"], sp["chamfer"]
            o += [f"- Form: Tafel von x {b[0]} bis {b[2]}, y {b[1]} bis {b[3]}; Eckschrägen (Kathete in px): oben links {c['tl']}, oben rechts {c['tr']}, "
                  f"unten rechts {c['br']}, unten links {c['bl']}." + (" Form gilt für alle Varianten." if sp.get("shared_shape") else ""),
                  "- Gemessene Seiten: " + ", ".join(n for n, m_ in sp["sides_measured"].items() if m_) + " (übrige: Mittel der gemessenen)."]
            for s_, pts in sp["border"]["sides"].items():
                if sp["sides_measured"][s_]:
                    o.append(f"- Rahmen {s_} (Abstand zur Kante, innen positiv): " + ", ".join(f"{k['c']} mit Deckung {k['a']} bei {k['d']}" for k in pts) + ".")
                    al = sp["border"]["along"][s_]
                    if max(abs(q["k"] - 1) for q in al) > 0.06:
                        o.append(f"- Rahmen {s_}, Helligkeit entlang der Seite: " + ", ".join(f"{q['k']} bei {q['u']}" for q in al) + ".")
            it = sp["interior"]
            o.append(f"- Fläche (zu {it['measured'] * 100:.0f} % sichtbar), Zeilenfarbe: " + ", ".join(f"{r['c']} bei y {r['y']}" for r in it["rows"]) + "."
                     + (f" Hinweis: {it['estimated']}." if it.get("estimated") else ""))
            if any(max(abs(v) for v in r["dc"]) > 3 for r in it["columns"]):
                o.append("- Fläche, Abweichung je Spalte (R,G,B): " + ", ".join(f"{r['dc']} bei x {r['x']}" for r in it["columns"]) + ".")
            continue
        ed = sp["edges"]
        o.append(f"- Form: Viereck, oben y {ed['top']['at']}, unten y {ed['bottom']['at']}, links x {ed['left']['at']} (Schräge {ed['left']['slope']} px je px), "
                 f"rechts x {ed['right']['at']} (Schräge {ed['right']['slope']}).")
        for reg, label in (("ground", "Grund"), ("fill", "Füllung")):
            if reg in sp:
                o.append(f"- {label} waagrecht (UIGradient): {_md_gradient(sp[reg]['columns'])}.")
                o.append(f"- {label} senkrecht (Helligkeit je Zeile): " + ", ".join(f"{r['f']} bei y {r['y']}" for r in sp[reg]["rows"]) + ".")
        if sp.get("boundary"):
            b = sp["boundary"]
            o.append(f"- Füllgrenze: x {b['x_mid']} in der Mitte der Höhe, Schräge {b['slope']}, Wert {sp['value']}.")
        p = sp.get("pattern")
        if p and p["kind"] == "dots":
            d = p["dot"]
            o.append(f"- Punktraster: Periode {p['period'][0]} x {p['period'][1]} px, {'jede zweite Reihe versetzt' if d['staggered'] else 'Reihen übereinander'}, "
                     f"Punktradius {d['radius']} px (Kante {d['softness']} px weich), von x {p['rect'][0]} bis {p['rect'][2]}; Deckung "
                     + ", ".join(f"{k['a']} bei x {k['x']}" for k in p["opacity"]) + "; Farbe " + ", ".join(f"{k['c']} bei x {k['x']}" for k in p["color"]) + ".")
        elif p:
            o.append(f"- Punktraster: Periode {p['period']}, noch nicht vollständig beschrieben.")
        for s_, pts in sp["frame"]["sides"].items():
            vis = [k for k in pts if k["a"] > 0.03]
            if vis:
                o.append(f"- Rahmen {s_} (Abstand zur Kante, innen positiv): " + ", ".join(f"{k['c']} mit Deckung {k['a']} bei {k['d']}" for k in vis) + ".")
    o += ["", "## Texte", "", "Tinte = Kasten der Zeichen ohne Kontur (x, y, Breite, Höhe). Kontur = Farbe und Dicke in px. Schatten = Versatz nach unten.",
          "", "| id | Text | Tinte x,y,b,h | Schrift | Farbe | Kontur | Schatten |", "|---|---|---|---|---|---|---|"]
    for t in doc["texts"]:
        g, ol, sh = t.get("gradient"), t.get("outline"), t.get("shadow")
        o.append(f"| {t['id']} | {t['text']} | {t.get('ink_box') or t['box']} | {t['font']['family']} ({t['font']['role']}) | "
                 f"{(g['top'] + ' → ' + g['bottom'] + ' (oben → unten)') if g else t.get('color', '–')} | "
                 f"{(ol['color'] + ', ' + str(ol['thickness']) + ' px') if ol else '–'} | {(str(sh['dy']) + ' px, ' + sh['color']) if sh else '–'} |")
    icons = doc.get("icons") or {}
    if icons:
        o += ["", "## Icons (als Vielecke beschrieben)", "",
              "Jedes Icon besteht aus Schichten in einer Farbe; die Vielecke je Schicht stehen in `spec.json` unter `icons` (px des Kastens, "
              "Füllregel gerade/ungerade). Plakette = gefüllte Fläche hinter der Zeichnung. Treue: neu gezeichnet über der Vorlage, "
              "Farbabstand unter 12 dort, wo das Icon zeichnet.", "",
              "| Icon | Grösse | Schichten (Rolle, Farbe, Vielecke) | Treue | verwendet von |", "|---|---|---|---|---|"]
        for name, ic in icons.items():
            used = [i["id"] for i in doc["images"] if i.get("icon") == name]
            o.append(f"| {name} | {ic['size'][0]}x{ic['size'][1]} | "
                     + "; ".join(f"{'Plakette' if l['role'] == 'plate' else 'Zeichnung'} {l['c']}, {len(l['polygons'])}" for l in ic["layers"])
                     + f" | {ic['check']['fidelity'] * 100:.0f} % | {', '.join(used)} |")
    o += ["", "## Bilder (nicht aus Zahlen baubar)", ""]
    for i in doc["images"]:
        if not i.get("icon"):
            o.append(f"- {i['id']}: {i['box']}, {i['description'] or i.get('component') or i['slot']}")
    return "\n".join(o) + "\n"


# ---------------------------------------------------------------- Annotationsbögen

COL = {"beschrieben": (80, 230, 140), "unvollständig": (255, 200, 60), "offen": (255, 90, 90), "Gruppe": (150, 150, 160)}


def _map(run, doc, path):
    ref = Image.open(run / "reference.png").convert("RGB")
    k = 2
    im = Image.blend(ref, Image.new("RGB", ref.size, (10, 10, 14)), 0.55).resize((ref.width * k, ref.height * k), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    f = C._font(15)
    for i, n in enumerate(doc["instances"], 1):
        x, y, w, h = n["box"]
        c = COL.get(n["status"], (255, 90, 90))
        d.rectangle([x * k, y * k, (x + w) * k - 1, (y + h) * k - 1], outline=c, width=2)
        d.text((x * k + 3, y * k + 2), f"{i} {n.get('component') or ''}", fill=c, font=f)
    for t in doc["texts"]:
        x, y, w, h = t["box"]
        d.rectangle([x * k, y * k, (x + w) * k - 1, (y + h) * k - 1], outline=(110, 170, 255), width=1)
    for s in doc["images"]:
        x, y, w, h = s["box"]
        d.rectangle([x * k, y * k, (x + w) * k - 1, (y + h) * k - 1], outline=(200, 130, 255), width=1)
    legend = [("beschrieben (nur Zahlen)", COL["beschrieben"]), ("unvollständig beschrieben", COL["unvollständig"]), ("noch offen", COL["offen"]),
              ("Text (Schrift, Farbe, Grösse)", (110, 170, 255)), ("Bild oder Icon", (200, 130, 255))]
    d.rectangle([10, 10, 330, 22 + 24 * len(legend)], fill=(12, 12, 18))
    for j, (t, c) in enumerate(legend):
        d.rectangle([20, 20 + 24 * j, 36, 36 + 24 * j], outline=c, width=3)
        d.text((46, 19 + 24 * j), t, fill=(235, 235, 240), font=f)
    im.save(path, quality=88)
    return path


def _strip(colors, w=360, h=16):
    a = np.asarray(colors, np.float32)
    a = cv2.resize(a[None], (w, 1), interpolation=cv2.INTER_LINEAR)
    return np.repeat(a, h, 0)


def _card(name, e, tex, seen, img, de):
    """Eine Karte: Vorlage mit Messlinien | allein aus der Spez | Abweichung, darunter Farbfelder und Zahlen."""
    sp = e["spec"]
    h, w = tex.shape[:2]
    k = 3 if w <= 340 else 2 if w <= 700 else 1
    ck = C._checker(w, h) * 255.0

    def over(rgba):
        a = rgba[..., 3:4] / 255.0
        return rgba[..., :3] * a + ck * (1 - a)

    up = lambda a: cv2.resize(np.clip(a, 0, 255).astype(np.uint8), None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
    A = Image.fromarray(up(over(tex) * np.where(seen, 1.0, 0.45)[..., None]))      # Verdecktes abgedunkelt: dort wird nicht gemessen
    d = ImageDraw.Draw(A)
    if sp["kind"] == "bar":
        c = sp["capsule"]
        d.rounded_rectangle([c["x0"] * k, (c["yc"] - c["radius"]) * k, c["x1"] * k, (c["yc"] + c["radius"]) * k], radius=c["radius"] * k, outline=(0, 255, 255), width=1)
        xb = c["x0"] + sp["value"] * (c["x1"] - c["x0"])
        d.line([xb * k, 0, xb * k, h * k], fill=(255, 235, 60), width=1)
    elif sp["kind"] == "plate":
        (x0, y0, x1, y1), c = sp["box"], sp["chamfer"]
        pts = [(x0 + c["tl"], y0), (x1 - c["tr"], y0), (x1, y0 + c["tr"]), (x1, y1 - c["br"]), (x1 - c["br"], y1), (x0 + c["bl"], y1),
               (x0, y1 - c["bl"]), (x0, y0 + c["tl"])]
        d.polygon([(px * k, py * k) for px, py in pts], outline=(0, 255, 255))
    else:
        ed = sp["edges"]
        yt, yb = ed["top"]["at"], ed["bottom"]["at"]
        xl = lambda y: ed["left"]["at"] + ed["left"]["slope"] * y
        xr = lambda y: ed["right"]["at"] + ed["right"]["slope"] * y
        d.polygon([(xl(yt) * k, yt * k), (xr(yt) * k, yt * k), (xr(yb) * k, yb * k), (xl(yb) * k, yb * k)], outline=(0, 255, 255))
        if sp.get("boundary"):
            b = sp["boundary"]
            x0, x1 = b["x_mid"] + b["slope"] * (yt - h / 2), b["x_mid"] + b["slope"] * (yb - h / 2)
            d.line([x0 * k, yt * k, x1 * k, yb * k], fill=(255, 235, 60), width=1)
        if sp.get("pattern") and sp["pattern"].get("rect"):
            r = sp["pattern"]["rect"]
            d.rectangle([r[0] * k, r[1] * k, r[2] * k, r[3] * k], outline=(255, 120, 220))
    region = S.region(sp)
    heat = np.clip(de * 12, 0, 255)[..., None].repeat(3, -1)
    heat[~(seen & region)] = [40, 0, 60]
    drawn = S.draw(sp)
    parts = [np.asarray(A), up(over(drawn)), up(heat)]
    lines = [f"{name}: {e['status']}, Treue streng {e['check']['strict'] * 100:.1f} %, weich {e['check']['soft'] * 100:.1f} %"]
    strips = []
    if sp["kind"] == "bar":
        c = sp["capsule"]
        lines.append(f"Kapsel x {c['x0']}..{c['x1']}, Mitte y {c['yc']}, Radius {c['radius']}, Wert {sp['value']}")
        strips.append(("Füllung längs", S._gradient_at(sp["fill"]["columns"], 64)))
        strips.append(("Schiene quer", np.array([S._rgb(p["c"]) for p in sp["track"]["across"]], float)))
        g = sp.get("glint")
        if g:
            lines.append("Knauf %dx%d px" % (g["width"], g["height"]) if g["kind"] == "bead" else
                         ("Stern" if g["kind"] == "star" else "Glanzpunkt") + f" {g['c']}, links {g['left']} rechts {g['right']} oben {g['up']} unten {g['down']} px")
    elif sp["kind"] == "plate":
        b, c = sp["box"], sp["chamfer"]
        lines.append(f"Tafel x {b[0]}..{b[2]}, y {b[1]}..{b[3]}, Eckschrägen ol {c['tl']} or {c['tr']} ur {c['br']} ul {c['bl']}"
                     + (" (Form aller Varianten)" if sp.get("shared_shape") else ""))
        lines.append("gemessene Seiten: " + ", ".join(n for n, m_ in sp["sides_measured"].items() if m_) + f"; Fläche zu {sp['interior']['measured'] * 100:.0f} % sichtbar")
        for s_ in ("top", "left"):
            if sp["sides_measured"][s_]:
                strips.append((f"Rahmen {s_} (aussen -> innen)", np.array([[v * q["a"] + 40 * (1 - q["a"]) for v in S._rgb(q["c"])] for q in sp["border"]["sides"][s_]], float)))
        strips.append(("Fläche oben -> unten", np.array([S._rgb(r["c"]) for r in sp["interior"]["rows"]], float)))
    else:
        ed = sp["edges"]
        lines.append(f"Kanten: oben {ed['top']['at']}, unten {ed['bottom']['at']}, links {ed['left']['at']} (Schräge {ed['left']['slope']}), rechts {ed['right']['at']}"
                     + (f", Wert {sp['value']}" if sp.get("value") is not None else ""))
        for reg, label in (("ground", "Grund waagrecht"), ("fill", "Füllung waagrecht")):
            if reg in sp:
                strips.append((label, S._gradient_at(sp[reg]["columns"], 64)))
        p = sp.get("pattern")
        if p and p["kind"] == "dots":
            lines.append(f"Punktraster {p['period'][0]} x {p['period'][1]} px, Radius {p['dot']['radius']}, {'versetzt' if p['dot']['staggered'] else 'gerade'}")
        top = sp["frame"]["sides"].get("top")
        if top:
            strips.append(("Rahmen oben (aussen -> innen)", np.array([[v * k_["a"] + 40 * (1 - k_["a"]) for v in S._rgb(k_["c"])] for k_ in top], float)))
    if sp.get("shade"):
        g = sp["shade"]["delta"]
        lines.append(f"Farbfeld {len(g[0])} x {len(g)} Punkte (alle {sp['shade']['step']} px)")
    if sp.get("symbol"):
        lines.append("Symbol als Vieleck: " + ", ".join(f"{ly['c']} ({sum(len(p_) for p_ in ly['polygons'])} Ecken)" for ly in sp["symbol"]["layers"]))
    W = max(p.shape[1] for p in parts)
    f = C._font(14)
    H = sum(p.shape[0] + 4 for p in parts) + 20 * len(lines) + 34 * len(strips) + 10
    card = Image.new("RGB", (max(W, 760), H), (17, 17, 22))
    d = ImageDraw.Draw(card)
    y = 4
    for t in lines:
        d.text((4, y), t, fill=(235, 235, 240), font=f)
        y += 20
    for p in parts:
        card.paste(Image.fromarray(p), (0, y))
        y += p.shape[0] + 4
    for label, cols in strips:
        d.text((4, y), label, fill=(170, 170, 185), font=f)
        card.paste(Image.fromarray(_strip(cols).astype(np.uint8)), (250, y))
        y += 34
    return card


def _cards(cards, out, max_h=3400):
    """Karten auf Bögen verteilen: zwei Spalten, jede Karte in die kürzere, neuer Bogen ab max_h px Höhe."""
    made = sorted((_card(*c) for c in cards), key=lambda c: -c.width)
    sheets, cols = [], [[], []]
    hgt = lambda col: sum(c.height + 14 for c in col)
    for c in made:
        j = 0 if hgt(cols[0]) <= hgt(cols[1]) else 1
        if cols[j] and hgt(cols[j]) + c.height > max_h:
            sheets.append(cols)
            cols, j = [[], []], 0
        cols[j].append(c)
    if cols[0] or cols[1]:
        sheets.append(cols)
    files = []
    for n, cols in enumerate(sheets):
        cw = [max([c.width for c in col] or [0]) for col in cols]
        im = Image.new("RGB", (cw[0] + cw[1] + 30, max(hgt(col) for col in cols) + 44), (10, 10, 14))
        d = ImageDraw.Draw(im)
        d.text((10, 8), "Je Komponente: Vorlage mit Messlinien (cyan Form, gelb Füllgrenze, rosa Punktraster; Verdecktes abgedunkelt) | "
                        "allein aus der Spez gezeichnet | Abweichung", fill=(235, 235, 240), font=C._font(15))
        for j, col in enumerate(cols):
            y = 40
            for c in col:
                im.paste(c, (10 + j * (cw[0] + 10), y))
                y += c.height + 14
        f = out / f"annotation-{n + 1}.png"
        im.save(f)
        files.append(f)
    return files
