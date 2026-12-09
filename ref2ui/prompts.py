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


def collect(run: Path, only=None):
    slots = json.loads((run / "assets" / "slots.json").read_text(encoding="utf8"))
    meas = json.loads((run / "work" / "measure.json").read_text(encoding="utf8"))
    import numpy as np
    from . import material
    with Image.open(run / "reference.png") as im:
        ref = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    gray = ref.mean(axis=2)
    items = []
    for s in slots:
        if s["kind"] not in PAINTED or s["id"] == "background" or s.get("protected") or s.get("method") == "code-line":
            continue
        if only and s["id"] not in only:
            continue
        m = meas.get(s["id"]) or {}
        items.append({"id": s["id"], "box": s["box"], "desc": s.get("prompt", ""), "palette": s.get("palette") or m.get("palette") or [],
                      "material": material.grain(ref, material._region(ref.shape, s["box"])), "edge": edge_words(gray, s["box"]),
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
        ref.paste(Image.alpha_composite(bg, tile).convert("RGB"), (x, y))
        d.rectangle([x - 1, y - 1, x + w, y + h], outline=(255, 255, 255))
        d.text((x + 4, y + 4), str(i), fill=(255, 255, 0))
        layout["items"].append({"id": it["id"], "rect": r, "slice": None, "desc": it["desc"]})
        pal = ", ".join(it["palette"][:4]) or "as in the placeholder"
        lines.append(f"{i}. {it['desc']}. Size on the sheet {w}x{h} px (aspect {it['box'][2] / max(1, it['box'][3]):.2f}:1, "
                     f"final in game {it['box'][2]}x{it['box'][3]} px). Colours {pal}. Surface: {_surface_words(it['material'])}."
                     + (f" Edge: {it['edge']['words']}." if it.get("edge", {}).get("words") else ""))
    ref.save(out / "sheet.ref.png")
    (out / "sheet.layout.json").write_text(json.dumps(layout, indent=1, ensure_ascii=False), encoding="utf8")
    prompt = (
        "Create a game UI sprite sheet, landscape 1536x1024. The attached image is a layout reference: every numbered"
        " placeholder marks the exact position, size and outline of one asset, filled with its measured colour"
        " distribution. Replace each placeholder with a finished, hand-painted version at the same place and size,"
        " keeping its colours and brightness. Keep all assets separated; nothing may touch or overlap."
        " Fully transparent background (if not possible: one flat pure magenta #FF00FF, no gradient, no shadow on it)."
        " No text, letters, numbers, logos or characters."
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
        fit_sprite(src, (w * 2, h * 2), run / "assets" / f"{it['id']}.png")
        done.append(it["id"])
    return done
