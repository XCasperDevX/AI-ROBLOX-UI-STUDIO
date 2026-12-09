"""Bildauftrag für die Komponenten: Texturen der eigenen Grafik sauber neu zeichnen lassen (z. B. in ChatGPT).

Nur für eigene Grafik (Lauf von `python -m ref2ui components ... --own-assets`).

  sheets <lauf>          Referenz-Blätter (1536x1024, Magenta) mit den herausgerechneten Komponenten in fester Lage,
                         dazu je Blatt ein Layout (für assets/tools/cut_sheet.py) und PROMPT.md.
  place  <lauf> <bild>   Geliefertes Blatt zerschneiden, jedes Teil exakt auf die Grösse und den Umriss der
                         Original-Textur bringen, die UI damit neu zusammensetzen und gegen die Vorlage messen.
                         Jede neue Textur wird einzeln mit ihrem Original verglichen; nichts wird ungeprüft ersetzt.

Der Umriss (Deckung) bleibt immer der gemessene: Die Bild-KI liefert nur Farbe und Textur.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import components as C
from . import config
from .imageops import delta_e, srgb_to_lab

SHEET = (1536, 1024)
MARGIN, GAP = 36, 44
MAX_SCALE = 2.0            # kleine Teile bis doppelt so gross zeichnen lassen (mehr Auflösung)
MAGENTA = (255, 0, 255)
ACCEPT = 0.85              # neue Textur gilt als passend, wenn so viele Pixel dem Original entsprechen (dE < 16)
ACCEPT_DE = 16.0
HIDDEN_DE, HIDDEN_MIN = 24.0, 0.85   # verdeckte Flächen: so viele Pixel müssen nahe an der ruhigen Füllung bleiben


def _load(run: Path):
    res = json.loads((run / "components.json").read_text(encoding="utf8"))
    tex = {}
    for t in res["texture_list"]:
        rgba = np.asarray(Image.open(run / t["file"]).convert("RGBA")).astype(np.float32) / 255
        tex[t["name"]] = dict(t, rgb=rgba[..., :3], a=rgba[..., 3])
        if t.get("shape") and (run / t["shape"]).exists():
            tex[t["name"]]["solid"] = np.asarray(Image.open(run / t["shape"]).convert("L")) > 127
        if t.get("mask") and (run / t["mask"]).exists():
            # gemessen wird nur, was in der Vorlage zu sehen war (mit etwas Abstand zu den verdeckten Stellen)
            seen = (np.asarray(Image.open(run / t["mask"]).convert("L")) > 127).astype(np.uint8)
            tex[t["name"]]["seen_mask"] = cv2.erode(seen, np.ones((3, 3), np.uint8)).astype(bool)
    return res, tex


def _wanted(t, what):
    if t["kind"] == "panel" and t["component"]:
        return "panels" in what
    if t["component"] == "Icon":
        return "icons" in what
    return False


def _pack(items, max_sheets=3):
    """Regalpackung: grösster Massstab (höchstens MAX_SCALE), bei dem alles auf max_sheets Blätter passt."""
    lo, hi, best = 0.3, MAX_SCALE, None
    for _ in range(14):
        mid = (lo + hi) / 2
        r = _pack_at(items, mid)
        if len(r) <= max_sheets:
            lo, best = mid, r
        else:
            hi = mid
    best = best or _pack_at(items, lo)
    # jedes Blatt für sich so gross wie möglich füllen (kleine Teile brauchen Auflösung)
    out = []
    for sh in best:
        its = [t for t, _, _ in sh]
        lo, hi, keep = max(f for _, _, f in sh), 4.0, sh
        for _ in range(10):
            mid = (lo + hi) / 2
            r = _pack_at(its, mid)
            if len(r) == 1:
                lo, keep = mid, r[0]
            else:
                hi = mid
        out.append(keep)
    return out


def _pack_at(items, cap):
    sheets, cur, x, y, row_h = [], [], MARGIN, MARGIN, 0
    for t in sorted(items, key=lambda t: (-t["size"][1], -t["size"][0])):
        w0, h0 = t["size"]
        f = min(cap, (SHEET[0] - 2 * MARGIN) / w0, (SHEET[1] - 2 * MARGIN) / h0)
        w, h = int(w0 * f), int(h0 * f)
        if x + w > SHEET[0] - MARGIN:
            x, y, row_h = MARGIN, y + row_h + GAP, 0
        if y + h > SHEET[1] - MARGIN:
            sheets.append(cur)
            cur, x, y, row_h = [], MARGIN, MARGIN, 0
        cur.append((t, [x, y, w, h], f))
        x += w + GAP
        row_h = max(row_h, h)
    if cur:
        sheets.append(cur)
    return sheets


def _describe(t):
    name = t["component"] + (f", variant {t['variant']}" if t.get("variant") else "")
    extra = " This part is stretched as a 9-slice: keep the middle strip plain and uniform." if t.get("slice") else ""
    if t.get("seen", 1.0) < 0.6:
        extra += (" This is an EMPTY background panel. Its large smooth dark inner areas are places where other elements"
                  " are put on top later in the game: keep them empty and smooth (same dark colour, soft gradient)."
                  " Do NOT draw cards, slots, tiles, buttons, bars, rows, inner frames or boxes inside it."
                  " Only the outer frame, its corners and the visible surface pattern belong to this part.")
    kind = "icon" if t["component"] == "Icon" else "UI container"
    return f"{kind} \"{name}\" ({t['size'][0]}x{t['size'][1]} px in the game).{extra}"


def _shown(t):
    """Textur, wie sie auf dem Blatt steht: verdeckte Flächen ruhig gefüllt. Dort darf die Bild-KI nichts
    erkennen, was sie nachzeichnen könnte."""
    src = t["rgb"]
    if t.get("seen_mask") is None:
        return src
    seen = t["seen_mask"]
    return cv2.GaussianBlur(C._inpaint(src, ~seen), (0, 0), 1.2) * (~seen)[..., None] + src * seen[..., None]


def _solid(a):
    """Feste Form einer Textur: voll deckende Pixel, grösstes zusammenhängendes Stück, Löcher gefüllt."""
    m = cv2.morphologyEx((a >= 0.995).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    k, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if k <= 1:
        return a > 0.5
    return C._fill_holes((lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8))


def sheets(run, out=None, what=("panels",)):
    run = Path(run)
    out = Path(out or run / "bildauftrag-komponenten")
    out.mkdir(parents=True, exist_ok=True)
    res, tex = _load(run)
    items = [t for t in tex.values() if _wanted(t, what)]
    made = []
    md = ["# Bildauftrag: Komponenten sauber neu zeichnen\n",
          "Die Blätter zeigen die aus deiner Grafik herausgerechneten Komponenten in fester Lage auf Magenta.\n",
          "1. In ChatGPT ein neues Bild anfangen, **ein** Blatt `blatt-N.ref.png` hochladen und den Prompt darunter einfügen"
          " (Querformat 1536x1024).",
          "2. Ergebnis als `blatt-N.png` speichern.",
          "3. Einbauen und messen: `python -m ref2ui component-place <lauf> blatt-N.png --sheet N`\n",
          "Jede neue Textur wird einzeln gegen ihr Original gemessen. Was nicht passt, bleibt beim Original.\n"]
    for k, sh in enumerate(_pack(items), 1):
        ref = Image.new("RGB", SHEET, MAGENTA)
        d = ImageDraw.Draw(ref)
        layout = {"sheet": f"blatt-{k}", "size": list(SHEET), "items": []}
        lines = []
        for j, (t, (x, y, w, h), f) in enumerate(sh, 1):
            rgb = cv2.resize(_shown(t), (w, h), interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
            # harte Form (ohne den halbdurchsichtigen Hof): sonst zeichnet die Bild-KI ausgefranste Ränder
            solid = t["solid"] if t.get("solid") is not None else _solid(t["a"])
            hard = cv2.GaussianBlur(solid.astype(np.float32), (0, 0), 0.6)
            a = np.clip(cv2.resize(hard, (w, h), interpolation=cv2.INTER_LINEAR), 0, 1)[..., None]
            bg = np.asarray(ref.crop((x, y, x + w, y + h))).astype(np.float32) / 255
            ref.paste(Image.fromarray((np.clip(a * rgb + (1 - a) * bg, 0, 1) * 255).astype(np.uint8)), (x, y))
            d.text((x, y - 16), str(j), fill=(255, 255, 255))
            sl = t.get("slice")
            layout["items"].append({"id": t["name"], "rect": [x, y, w, h], "scale": round(f, 4),
                                    "slice": [int(sl["left"] * f), int(sl["top"] * f), int((t["size"][0] - sl["right"]) * f),
                                              int((t["size"][1] - sl["bottom"]) * f)] if sl else None,
                                    "desc": _describe(t)})
            lines.append(f"{j}. {_describe(t)}")
        ref.save(out / f"blatt-{k}.ref.png")
        (out / f"blatt-{k}.layout.json").write_text(json.dumps(layout, indent=1, ensure_ascii=False), encoding="utf8")
        prompt = (
            "Recreate this game UI sprite sheet, landscape 1536x1024. The attached image shows finished UI parts on a flat"
            " magenta background. Redraw every part at exactly the same position, the same size and with the same outline"
            " (cut corners, slanted edges, borders). Keep the colours, gradients, glow lines, borders and halftone dot"
            " patterns of each part as they are, but make everything clean and crisp: remove blur, compression noise and"
            " smears. Some parts have a soft blurry patch in the middle where text or an icon was removed: fill that area"
            " by continuing the surrounding surface (same gradient, same dot pattern), so the part is an empty, clean"
            " container. Do not add anything new: no text, letters, numbers, icons, characters, ornaments or extra frames."
            " Never turn a blurry or dark area into a new element: a smooth area stays a smooth area."
            " Do not draw the small white index numbers. Keep all parts separated; nothing may touch or overlap."
            " Background: fully transparent (if not possible: the same flat pure magenta #FF00FF, no gradient, no shadow"
            " on it).\n\nParts, top to bottom, left to right:\n" + "\n".join(lines))
        md += [f"\n## Blatt {k}: `blatt-{k}.ref.png` ({len(sh)} Teile)\n", "```", prompt, "```"]
        made.append({"sheet": k, "items": len(sh), "ref": str(out / f"blatt-{k}.ref.png")})
    (out / "PROMPT.md").write_text("\n".join(md) + "\n", encoding="utf8")
    return {"out": str(out), "sheets": made, "items": len(items)}


def _fit(part_rgba, t):
    """Geliefertes Teil auf die Original-Textur legen: Inhalt auf den Umriss des Originals skalieren,
    Deckung vom Original, Farbe vom neuen Teil."""
    h, w = t["a"].shape
    # dieselbe Form, mit der das Teil auf dem Blatt stand (feste Form ohne Hof)
    ys, xs = np.nonzero(t["solid"] if t.get("solid") is not None else _solid(t["a"]))
    if not len(ys):
        return None
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    pa = part_rgba[..., 3]
    pys, pxs = np.nonzero(pa > 0.5)
    if not len(pys):
        return None
    part = part_rgba[pys.min():pys.max() + 1, pxs.min():pxs.max() + 1].copy()
    # Randpixel sind mit dem Magenta des Blatts vermischt: zwei Pixel am Rand aus dem Inneren fortsetzen
    inner = cv2.erode((part[..., 3] > 0.5).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    if inner.sum() > 0.3 * inner.size:
        part[..., :3] = C._inpaint(part[..., :3], ~inner)
    fit = cv2.resize(part, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA if part.shape[1] > x1 - x0 else cv2.INTER_CUBIC)
    rgb = t["rgb"].copy()
    m = (fit[..., 3:4] > 0.5)
    rgb[y0:y1, x0:x1] = np.where(m, np.clip(fit[..., :3], 0, 1), rgb[y0:y1, x0:x1])
    return rgb


def _register(rgb, orig, m, reach=3):
    """Neues Teil um wenige ganze Pixel verschieben, bis es am besten auf dem Original liegt (die Bild-KI trifft
    die Lage nie pixelgenau). Gemessen wird danach mit einem Pixel Spielraum: dünne Linien dürfen um einen Pixel
    versetzt sein, die endgültige Treue misst ohnehin die zusammengesetzte UI ohne Spielraum."""
    lab_o = srgb_to_lab(orig)
    best = None
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            sh = np.roll(rgb, (dy, dx), axis=(0, 1))
            e = float(np.minimum(delta_e(srgb_to_lab(sh), lab_o)[m], 40).mean())
            if best is None or e < best[0]:
                best = (e, dx, dy)
    _, dx, dy = best
    out = np.roll(rgb, (dy, dx), axis=(0, 1))
    # leicht weichgezeichnet vergleichen: neu gezeichnete Linien sind nie pixelgleich scharf wie das Original
    soft_o = srgb_to_lab(cv2.GaussianBlur(orig, (0, 0), 1.0))
    soft_n = cv2.GaussianBlur(out, (0, 0), 1.0)
    de = np.full(m.shape, 1e9, np.float32)
    for sy in (-1, 0, 1):
        for sx in (-1, 0, 1):
            de = np.minimum(de, delta_e(srgb_to_lab(np.roll(soft_n, (sy, sx), axis=(0, 1))), soft_o))
    return out, de


def place(run, sheet_png, sheet_no=1, layout=None, accept=ACCEPT):
    run = Path(run)
    base = run / "bildauftrag-komponenten"
    layout = Path(layout or base / f"blatt-{sheet_no}.layout.json")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "assets" / "tools"))
    from cut_sheet import cut  # noqa: E402
    tmp = base / f"teile-{sheet_no}"
    cut(str(sheet_png), str(layout), str(tmp))
    res, tex = _load(run)
    gen_dir = run / "assets" / "components-gen"
    gen_dir.mkdir(parents=True, exist_ok=True)
    report, rows = [], []
    for it in json.loads(layout.read_text(encoding="utf8"))["items"]:
        src = tmp / f"{it['id']}.png"
        t = tex.get(it["id"])
        if t is None or not src.exists():
            report.append({"id": it["id"], "ok": False, "grund": "im Blatt nicht gefunden"})
            continue
        part = np.asarray(Image.open(src).convert("RGBA")).astype(np.float32) / 255
        rgb = _fit(part, t)
        if rgb is None:
            report.append({"id": it["id"], "ok": False, "grund": "leer"})
            continue
        m = t["solid"] if t.get("solid") is not None else t["a"] > 0.5
        hidden = None
        if t.get("seen_mask") is not None and (m & t["seen_mask"]).sum() >= 200:
            hidden = m & ~cv2.dilate(t["seen_mask"].astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
            m &= t["seen_mask"]
        rgb, de = _register(rgb, t["rgb"], m)
        fid = float((de[m] < ACCEPT_DE).mean())
        ok = fid >= accept
        entry = {"id": it["id"], "match": round(fid, 4), "mean_de": round(float(de[m].mean()), 2)}
        if hidden is not None and hidden.sum() >= 200:
            # verdeckte Flächen (dort liegen später andere Bausteine): sie müssen leer und ruhig bleiben
            calm = float((delta_e(srgb_to_lab(rgb), srgb_to_lab(_shown(t)))[hidden] < HIDDEN_DE).mean())
            entry["hidden_calm"] = round(calm, 4)
            if calm < HIDDEN_MIN:
                ok = False
                entry["grund"] = "in den verdeckten Flächen wurde etwas hineingezeichnet"
        entry["ok"] = ok
        Image.fromarray((np.dstack([rgb, t["a"]]) * 255).round().astype(np.uint8), "RGBA").save(gen_dir / f"{it['id']}.png")
        report.append(entry)
        t["orig"] = t["rgb"]
        rows.append((it["id"], t, rgb, de, fid, ok))
        if ok:
            t["rgb"] = rgb
    # neu zusammensetzen: nur angenommene Texturen ersetzt
    ref = np.asarray(Image.open(run / "reference.png").convert("RGB")).astype(np.float32) / 255
    plate = np.asarray(Image.open(run / "assets/components/Background.png").convert("RGB")).astype(np.float32) / 255
    by_id = {p["id"]: p for p in res["placement"]}
    # einmalige Flächen gleichen wieder aus, was unter den weichen Rändern der anderen Bausteine liegt
    uses = {}
    for p_ in res["placement"]:
        uses.setdefault(p_["texture"], []).append(p_)
    for name, t in tex.items():
        t["uses"] = uses.get(name, [])
    order = [{"id": nid} for nid in res["order"]]
    C.compensate(ref, order, [t for t in tex.values() if t["uses"]], plate)
    img = plate.copy()
    for nid in res["order"]:
        p = by_id[nid]
        t = tex[p["texture"]]
        rgb, a = C.expand(t, p["w"], p["h"])
        C._over(img, rgb, a, int(round(p["x"])), int(round(p["y"])), p.get("clip"))
    Image.fromarray((np.clip(img, 0, 1) * 255).round().astype(np.uint8)).save(run / "assembled-gen.png")
    out = {"sheet": sheet_no, "accepted": sum(1 for r in report if r.get("ok")), "items": report,
           "before": res["total"], "after": C.fidelity(ref, img)}
    (run / f"components-gen-{sheet_no}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf8")
    _compare(rows, run / f"components-gen-{sheet_no}.png")
    return out


def _compare(rows, path):
    """Je Teil: Original, neu, Abweichung, mit Messwert."""
    if not rows:
        return
    f = C._font(15)
    cells = []
    for name, t, rgb, de, fid, ok in rows:
        h, w = t["a"].shape
        sc = min(1.0, 380 / w, 240 / h)
        size = (max(1, int(w * sc)), max(1, int(h * sc)))
        bg = C._checker(w, h)
        a = t["a"][..., None]
        o = a * t["orig"] + (1 - a) * bg if "orig" in t else None
        cells.append((name, size, [Image.fromarray((np.clip(a * x + (1 - a) * bg, 0, 1) * 255).astype(np.uint8)).resize(size, Image.LANCZOS)
                                   for x in (t.get("orig", t["rgb"]), rgb)]
                      + [Image.fromarray((np.clip(de / 32, 0, 1) * 255).astype(np.uint8)).convert("RGB").resize(size)], fid, ok))
    W = 3 * 390 + 24
    H = sum(c[1][1] + 34 for c in cells) + 12
    S = Image.new("RGB", (W, H), (18, 18, 22))
    d = ImageDraw.Draw(S)
    y = 8
    for name, size, ims, fid, ok in cells:
        d.text((10, y), f"{name}: {fid * 100:.1f} % wie das Original" + ("  (übernommen)" if ok else "  (verworfen, Original bleibt)"),
               font=f, fill=(140, 230, 150) if ok else (250, 130, 110))
        for i, im in enumerate(ims):
            S.paste(im, (10 + i * 390, y + 22))
        y += size[1] + 34
    S.save(path)
