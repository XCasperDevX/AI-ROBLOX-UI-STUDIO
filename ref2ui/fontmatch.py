"""Schrift-Erkennung über alle Roblox-Schriften (config.font_table: eingebaute und Creator-Store-Familien).

Jede Schrift-Rolle der Szene (font_role, sonst "default") bekommt den Schnitt, dessen Glyphenform den Texten der
Vorlage am nächsten kommt. Damit das für mehrere hundert Schnitte schnell geht, werden die Kandidaten nicht in der
UI gerendert, sondern als Raster: ein Dokument voller TextLabels (weiss auf schwarz), je Zelle ein Schnitt mit einem
Probe-Text der Vorlage. Ein Rendering prüft so hunderte Schnitte.

Zwei Stufen, fest:
  1. Vorauswahl: je Familie 2 bis 3 Vertreter (mittel, fett, kursiv) mit den 2 längsten Probe-Texten.
  2. Feinwahl: die besten Familien mit allen Schnitten und bis zu 4 Probe-Texten.

Mass je Text: 1 - IoU der weichen Tinten-Masken (auf gleiche Grösse gebracht, mit mehreren Unschärfen verglichen)
+ Strafe für anderes Seitenverhältnis. Hat die Vorlage eine Kontur, zählt nur die Füllung der Buchstaben (sonst
gewinnen zu fette Schnitte).
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import config
from .imageops import srgb_to_lab, delta_e, rgb_of, clip_box

PAGE_W, PAGE_H = 1920, 4000
STAGE1_SAMPLES = 2
STAGE2_SAMPLES = 4
STAGE2_FAMILIES = 6
MIN_CHARS = 2


def _seg_dist(lab, a, b):
    """Abstand jedes Pixels (Lab) zur Strecke a-b (Verlaufs-Füllung) bzw. zum Punkt a."""
    if b is None or np.allclose(a, b):
        return np.sqrt(((lab - a) ** 2).sum(-1))
    ab = b - a
    t = np.clip(((lab - a) * ab).sum(-1) / max(float((ab * ab).sum()), 1e-6), 0, 1)
    return np.sqrt(((lab - (a + t[..., None] * ab)) ** 2).sum(-1))


def _lab1(hexs):
    return srgb_to_lab(rgb_of(hexs).reshape(1, 1, 3))[0, 0]


def ref_ink(ref, m, pad=2, with_box=False):
    """Weiche Füll-Maske (0..1) eines Vorlagen-Texts aus seiner Messung: Nähe zur Füllfarbe, 0 bei Kontur- bzw.
    Hintergrundfarbe. -> zugeschnittene Maske oder None; mit with_box zusätzlich ihre Box [x, y, w, h] im Bild."""
    ink = (m or {}).get("ink")
    if not ink or not m.get("color"):
        return None
    H, W = ref.shape[:2]
    x0, y0, x1, y1 = clip_box((ink[0] - pad, ink[1] - pad, ink[2] + 2 * pad, ink[3] + 2 * pad), W, H)
    sub = ref[y0:y1, x0:x1]
    if sub.shape[0] < 6 or sub.shape[1] < 6:
        return None
    lab = srgb_to_lab(sub)
    g = m.get("gradient")
    a = _lab1(g["c0"]) if g else _lab1(m["color"])
    b = _lab1(g["c1"]) if g else None
    d_fill = _seg_dist(lab, a, b)
    ring = np.ones(sub.shape[:2], bool)
    ring[2:-2, 2:-2] = False
    bg = np.median(lab[ring], 0)
    mid = a if b is None else (a + b) / 2
    others = [float(np.linalg.norm(mid - bg))]
    st = m.get("stroke")
    if st and not st.get("halo"):
        others.append(float(np.linalg.norm(mid - _lab1(st["color"]))))
    D = min(others)
    if D < 10:
        return None
    soft = np.clip(1.0 - d_fill / D, 0, 1)
    ys, xs = np.nonzero(soft > 0.3)
    if len(xs) < 8:
        return None
    if with_box:
        return soft[ys.min():ys.max() + 1, xs.min():xs.max() + 1], [x0 + int(xs.min()), y0 + int(ys.min()),
                                                                 int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]
    return soft[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def shape_err(a, b):
    """1 - IoU (b auf die Grösse von a gebracht, mehrere Unschärfen) + Strafe für anderes Seitenverhältnis."""
    if a is None or b is None or min(a.shape) < 3 or min(b.shape) < 3:
        return None
    bb = cv2.resize(b.astype(np.float32), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    aa = a.astype(np.float32)
    aa = aa / (aa.max() + 1e-6)
    iou = 0.0
    for sg in (0.0, 0.7, 1.2, 1.8):
        bf = cv2.GaussianBlur(bb, (0, 0), sg) if sg else bb
        bf = bf / (bf.max() + 1e-6)
        inter, union = np.minimum(aa, bf).sum(), np.maximum(aa, bf).sum()
        iou = max(iou, inter / union if union else 0.0)
    asp = abs(np.log((b.shape[1] / b.shape[0]) / (a.shape[1] / a.shape[0])))
    return float(1 - iou + 0.5 * asp)


def _face_key(f):
    return config.font_label(f)


def _representatives(fam):
    """Vertreter einer Familie für die Vorauswahl: Gewicht nahe 500 und nahe 800 (aufrecht), dazu kursiv nahe 700."""
    faces = config.font_variants(fam)
    up = [f for f in faces if f.get("style") != "Italic"]
    it = [f for f in faces if f.get("style") == "Italic"]
    out = []

    def near(lst, w):
        return min(lst, key=lambda f: abs(config.WEIGHT_VALUES[f["weight"]] - w)) if lst else None
    for cand in (near(up, 500), near(up, 800), near(it, 700)):
        if cand and cand not in out:
            out.append(cand)
    return out


class Grid:
    """Rendert viele (Schnitt, Text, TextSize) als Raster und liefert je Zelle die weiche Tinten-Maske."""

    def __init__(self, renderer, workdir: Path):
        from .build import font_value
        self.r, self.dir, self.font_value = renderer, Path(workdir), font_value
        self.renders = 0
        self.boxes = {}

    def run(self, cells):
        """cells: [(key, font, text, ts)] -> {key: maske|None}"""
        out = {}
        pages, cur, x, y, rowh = [], [], 8, 8, 0
        for key, font, text, ts in cells:
            ts = float(max(8, min(ts, 220)))
            cw = int(min(PAGE_W - 16, max(48, len(text) * ts * 1.0 + 48)))
            ch = int(ts * 1.5 + 10)
            if x + cw > PAGE_W - 8:
                x, y, rowh = 8, y + rowh + 6, 0
            if y + ch > PAGE_H - 8:
                pages.append(cur)
                cur, x, y, rowh = [], 8, 8, 0
            cur.append((key, font, text, ts, (x, y, cw, ch)))
            x, rowh = x + cw + 6, max(rowh, ch)
        if cur:
            pages.append(cur)
        for pi, page in enumerate(pages):
            kids = []
            for i, (key, font, text, ts, (cx, cy, cw, ch)) in enumerate(page):
                kids.append({"id": f"c{i}", "name": f"C{i}", "className": "TextLabel", "properties": {
                    "Position": {"$type": "UDim2", "value": [0, cx, 0, cy]}, "Size": {"$type": "UDim2", "value": [0, cw, 0, ch]},
                    "BackgroundTransparency": 1, "BorderSizePixel": 0, "Text": text, "FontFace": self.font_value(font),
                    "TextSize": round(ts, 1), "TextColor3": {"$type": "Color3", "value": "#FFFFFF"},
                    "TextXAlignment": {"$type": "Enum", "enum": "TextXAlignment", "value": "Center"},
                    "TextYAlignment": {"$type": "Enum", "enum": "TextYAlignment", "value": "Center"}}})
            doc = {"schemaVersion": 2, "target": "roblox", "meta": {"name": "FontGrid"}, "stylesheets": [], "assets": [],
                   "root": {"id": "grid", "className": "ScreenGui", "name": "FontGrid", "properties": {"IgnoreGuiInset": True}, "children": [
                       {"id": "bg", "name": "Bg", "className": "Frame", "properties": {
                           "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "BackgroundColor3": {"$type": "Color3", "value": "#000000"},
                           "BorderSizePixel": 0}, "children": kids}]}}
            dp, op = self.dir / "fontgrid.json", self.dir / f"fontgrid-{pi % 4}.png"
            dp.write_text(json.dumps(doc), encoding="utf8")
            self.r.render(dp, op, PAGE_W, PAGE_H)
            self.renders += 1
            with Image.open(op) as im:
                g = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
            for key, font, text, ts, (cx, cy, cw, ch) in page:
                sub = g[cy:cy + ch, cx:cx + cw]
                ys, xs = np.nonzero(sub > 0.3)
                out[key] = sub[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(xs) >= 8 else None
                if len(xs) >= 8:
                    # Lage der Tinte relativ zur Zellenmitte (Text steht mittig in der Zelle)
                    self.boxes[key] = [float(xs.min() + xs.max() + 1) / 2 - cw / 2, float(ys.min() + ys.max() + 1) / 2 - ch / 2,
                                       int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]
        return out


def match(renderer, workdir, ref, scene, meas, params, log=print):
    """-> (font, tabelle, info). font = {"family","weight"[,"style"]} der Standard-Rolle, bei mehreren Rollen mit
    "roles": {rolle: schnitt}. tabelle: Rangliste je Rolle (für den Bericht)."""
    texts = [n for n in scene["nodes"] if n["kind"] == "text" and len((n.get("text") or "").strip()) >= 1]
    roles = {}
    for n in texts:
        roles.setdefault(n.get("font_role") or config.FONT_ROLE_DEFAULT, []).append(n)
    inks = {n["id"]: ref_ink(ref, meas.get(n["id"])) for n in texts}
    samples = {}
    for r, ns in roles.items():
        ok = [n for n in ns if inks[n["id"]] is not None and len(n["text"].strip()) >= MIN_CHARS]
        ok.sort(key=lambda n: (-len(n["text"].strip()) * inks[n["id"]].shape[0], n["id"]))
        samples[r] = ok[:STAGE2_SAMPLES]
    # Hinweise der Szene: Familie(n) je Rolle
    hints = {}
    for r, f in (scene.get("font_hints") or {}).items():
        fl = [k for k in (config.font_key(x) for x in ([f] if isinstance(f, str) else f)) if k]
        if r in roles and fl:
            hints[r] = fl
    usable = config.font_candidates()
    grid = Grid(renderer, workdir)

    def ts_of(n):
        return params[n["id"]]["ts"]

    def score(faces_by_role, nsamp, tag):
        cells = []
        for r, faces in faces_by_role.items():
            for f in faces:
                for n in samples[r][:nsamp]:
                    cells.append(((r, _face_key(f), n["id"]), f, n["text"].strip(), ts_of(n)))
        masks = grid.run(cells)
        res = {}
        for r, faces in faces_by_role.items():
            for f in faces:
                errs = [shape_err(inks[n["id"]], masks.get((r, _face_key(f), n["id"]))) for n in samples[r][:nsamp]]
                errs = [e if e is not None else 1.5 for e in errs]
                if errs:
                    res.setdefault(r, []).append((float(np.mean(errs)), _face_key(f), f))
        for r in res:
            res[r].sort(key=lambda t: (round(t[0], 4), config.font_table()[t[2]["family"]]["source"] != "builtin", t[1]))
        return res

    active = [r for r in roles if samples[r]]
    stage1 = {}
    for r in active:
        fams = [f for f in hints[r] if f in usable] if r in hints else usable
        stage1[r] = [f for fam in (fams or usable) for f in _representatives(fam)]
    res1 = score(stage1, STAGE1_SAMPLES, "vorauswahl") if stage1 else {}
    stage2 = {}
    for r, lst in res1.items():
        fams = []
        for _, _, f in lst:
            if f["family"] not in fams:
                fams.append(f["family"])
            if len(fams) >= STAGE2_FAMILIES:
                break
        stage2[r] = [f for fam in fams for f in config.font_variants(fam)]
    res2 = score(stage2, STAGE2_SAMPLES, "feinwahl") if stage2 else {}
    best, table = {}, []
    fallback = {"family": config.font_key(scene.get("font_family")) or "FredokaOne", "weight": "Regular"}
    if fallback["family"] not in usable:
        fallback["family"] = "FredokaOne"
    fb_faces = config.font_variants(fallback["family"])
    if fallback not in fb_faces:
        fallback = fb_faces[0]
    for r in roles:
        lst = res2.get(r)
        best[r] = dict(lst[0][2]) if lst else dict(fallback)
        for e, _, f in (lst or [])[:6]:
            row = dict(f, mean_de=round(e, 3))
            if r != config.FONT_ROLE_DEFAULT or len(roles) > 1:
                row["role"] = r
            table.append(row)
    calib = calibrate(grid, ref, texts, meas, params, best)
    dflt = best.get(config.FONT_ROLE_DEFAULT) or next(iter(best.values()), dict(fallback))
    font = dict(dflt)
    if len(best) > 1 or (best and config.FONT_ROLE_DEFAULT not in best):
        font["roles"] = best
    info = {"families": len(usable), "faces": sum(len(config.font_variants(f)) for f in usable), "renders": grid.renders,
            "samples": {r: [n["id"] for n in samples[r]] for r in roles}, "calibrated": calib,
            "stage1": {r: [[k, round(e, 3)] for e, k, _ in lst[:8]] for r, lst in res1.items()}}
    # Rangliste: Standard-Rolle zuerst ohne "role" (Berichtsformat), dann die übrigen
    table.sort(key=lambda t: (t.get("role") is not None, t.get("role") or "", t["mean_de"]))
    return font, table, info


def calibrate(grid, ref, texts, meas, params, best):
    """Grösse, Lage und Konturdicke jedes Texts mit der gewählten Schrift einmessen (verändert params).

    Jeder Text wird mit seinem Schnitt gerendert; das Verhältnis der Füll-Höhen Vorlage/Rendering ergibt die
    TextSize, die Lage der Tinte in der Zeile die Position des Labels. Die Kontur folgt aus dem Unterschied zwischen
    der ganzen Tinte (mit Kontur) und der Füllung. Die Diff-Schleife stellt danach nur noch fein nach."""
    cells, refs = [], {}
    for n in texts:
        m = meas.get(n["id"]) or {}
        r = ref_ink(ref, m, with_box=True)
        if r is None or n["id"] not in params:
            continue
        refs[n["id"]] = r[1]
        f = best.get(n.get("font_role") or config.FONT_ROLE_DEFAULT)
        cells.append((("cal", n["id"]), f, n["text"].strip(), params[n["id"]]["ts"]))
    if not cells:
        return 0
    grid.run(cells)
    done = 0
    for n in texts:
        nid = n["id"]
        cb = grid.boxes.get(("cal", nid))
        if nid not in refs or cb is None:
            continue
        fx, fy, fw, fh = refs[nid]
        dx, dy, cw, ch = cb
        if ch < 4 or fh < 4:
            continue
        p = params[nid]
        # Höhe bestimmt die Grösse; bei langen Texten prüft die Breite mit (schützt vor abgeschnittener Tinte)
        sc = fh / ch
        if len(n["text"].strip()) >= 4 and cw > 0:
            scw = fw / cw
            if abs(np.log(scw / sc)) > 0.18:      # Höhe und Breite widersprechen sich: Mittel nehmen
                sc = float(np.sqrt(sc * scw))
        sc = float(np.clip(sc, 0.5, 2.2))
        ts = float(np.clip(p["ts"] * sc, 6, 220))
        m = meas[nid]
        st = m.get("stroke")
        if st and not st.get("halo") and m.get("ink"):
            ix, iy, iw, ih = m["ink"]
            est = ((ih - fh) + (iw - fw)) / 4.0
            st["thickness"] = int(np.clip(round(est), 1, 14))
            p["stroke"] = st["thickness"]
        sw = p.get("stroke", 0) or 0
        w = max(n["box"][2], fw + 2 * sw + 8)
        al = n.get("align", "left")
        if al == "left":
            x = fx - sw - 1
        elif al == "right":
            x = fx + fw + sw + 1 - w
        else:
            x = fx + fw / 2 - dx * sc - w / 2
        y = fy + fh / 2 - dy * sc - ts / 2
        p.update(ts=round(ts, 1), x=round(x, 1), y=round(y, 1), w=w, h=round(ts, 1))
        done += 1
    return done
