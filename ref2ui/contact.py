"""Kontaktbögen: alle Zwischenbilder eines Laufs beschriftet auf wenigen Blättern.

`python -m ref2ui contact <lauf> [--out ORDNER] [--prefix NAME]`

Damit die Person jeden Schritt sehen kann, ohne hunderte Einzeldateien zu öffnen:
  uebersicht   Vorlage, zusammengesetzt, gerendert, Abweichung
  bausteine    jede Textur mit Sichtbar-Maske und Form-Maske, Grösse, Anzahl, Treue
  bilder       Icons, Figuren und Texte
`sheet()` setzt beliebige beschriftete Bilder zu einem Bogen zusammen (auch für eigene Analysen).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import components as C

BG = (17, 17, 22)
FG = (232, 232, 238)
DIM = (150, 150, 165)


def _rgba_on_checker(im: Image.Image) -> Image.Image:
    if im.mode != "RGBA":
        return im.convert("RGB")
    a = np.asarray(im, np.float32)
    ck = C._checker(im.width, im.height) * 255.0
    al = a[..., 3:4] / 255.0
    return Image.fromarray((a[..., :3] * al + ck * (1 - al)).astype(np.uint8))


def _thumb(im: Image.Image, w: int, h: int, upscale: float = 3.0) -> Image.Image:
    im = _rgba_on_checker(im)
    s = min(w / im.width, h / im.height, upscale)
    size = (max(1, round(im.width * s)), max(1, round(im.height * s)))
    return im.resize(size, Image.LANCZOS if s < 1 else Image.NEAREST)


def sheet(items, path, title="", cell=(300, 170), cols=None, max_w=2400, note=""):
    """items: Liste (Beschriftung, Bild oder Liste von Bildern, zweite Zeile). Speichert einen Bogen."""
    path = Path(path)
    cw, ch = cell
    cols = cols or max(1, max_w // (cw + 12))
    cols = min(cols, max(1, len(items)))
    rows = -(-len(items) // cols)
    f1, f2, ft = C._font(13), C._font(11), C._font(22)
    top = 44 + (20 if note else 0) if title else 8
    W = cols * (cw + 12) + 12
    H = top + rows * (ch + 44) + 8
    out = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(out)
    if title:
        d.text((12, 10), title, fill=FG, font=ft)
        if note:
            d.text((12, 40), note, fill=DIM, font=f1)
    for i, it in enumerate(items):
        label, ims = it[0], it[1]
        sub = it[2] if len(it) > 2 else ""
        x = 12 + (i % cols) * (cw + 12)
        y = top + (i // cols) * (ch + 44)
        d.text((x, y), str(label)[: cw // 7], fill=FG, font=f1)
        if sub:
            d.text((x, y + 15), str(sub)[: cw // 6], fill=DIM, font=f2)
        ims = ims if isinstance(ims, (list, tuple)) else [ims]
        ims = [m for m in ims if m is not None]
        if not ims:
            continue
        pw = (cw - 4 * (len(ims) - 1)) // len(ims)
        px = x
        for m in ims:
            t = _thumb(m, pw, ch)
            out.paste(t, (px, y + 32))
            px += pw + 4
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in (".jpg", ".jpeg"):
        out.save(path, quality=90)
    else:
        out.save(path)
    return path


def _open(p):
    p = Path(p)
    return Image.open(p) if p.exists() else None


def run_sheets(run, out=None, prefix=None):
    """Erzeugt die Bögen eines components-Laufs. Rückgabe: Liste der Dateien."""
    run = Path(run)
    out = Path(out) if out else run / "kontakt"
    prefix = prefix or run.name
    info = json.loads((run / "components.json").read_text(encoding="utf-8"))
    files = []

    def pct(v):
        v = v.get("fidelity") if isinstance(v, dict) else v
        return f"{100 * v:.1f} %" if isinstance(v, (int, float)) else "–"

    over = [("Vorlage", _open(run / "reference.png")),
            ("Nur aus Bausteinen zusammengesetzt", _open(run / "assembled.png"), pct(info.get("total"))),
            ("Im Renderer (wie Roblox)", _open(run / "rendered.png"),
             pct(info.get("rendered"))),
            ("Abweichung (hell = anders)", _open(run / "assembled-heatmap.png"))]
    over = [o for o in over if o[1] is not None]
    files.append(sheet(over, out / f"{prefix}-uebersicht.jpg", cell=(1180, 664), cols=2,
                       title=f"Lauf {run.name}: Übersicht",
                       note=f"{info.get('layers')} Ebenen, {info.get('textures')} Texturen, Zerlegung {pct(info.get('exact'))}"))

    panels, rest = [], []
    for t in info["texture_list"]:
        tex = _open(run / t["file"])
        if tex is None:
            continue
        sub = f"{t['size'][0]}x{t['size'][1]}  {t.get('instances', 1)}x  {pct(t.get('fidelity'))}"
        if t.get("kind") == "panel" or t.get("mask"):
            panels.append((t["name"], [tex, _open(run / t["mask"]) if t.get("mask") else None,
                                       _open(run / t["shape"]) if t.get("shape") else None],
                           sub + f"  sichtbar {pct(t.get('seen'))}"))
        else:
            rest.append((t["name"], tex, sub))
    per = 40
    for n in range(0, len(panels), per):
        files.append(sheet(panels[n:n + per], out / f"{prefix}-bausteine-{n // per + 1}.png", cell=(560, 150), cols=4,
                           title=f"Lauf {run.name}: Bausteine {n // per + 1}",
                           note="je Baustein: Textur, sichtbare Stellen (weiss = im Bild zu sehen), Form"))
    per = 120
    for n in range(0, len(rest), per):
        files.append(sheet(rest[n:n + per], out / f"{prefix}-bilder-{n // per + 1}.png", cell=(180, 110), cols=12,
                           title=f"Lauf {run.name}: Icons, Figuren, Texte {n // per + 1}"))
    return files


def series_sheet(runs, path, title="Läufe im Verlauf", crop=None):
    """Ein Bogen über mehrere Läufe: zusammengesetztes Bild je Lauf mit Treue. crop = (x, y, w, h) im Vorlagenmass."""
    items = []
    for r in runs:
        r = Path(r)
        j, im = r / "components.json", _open(r / "assembled.png")
        if im is None or not j.exists():
            continue
        info = json.loads(j.read_text(encoding="utf-8"))
        if crop:
            im = im.crop((crop[0], crop[1], crop[0] + crop[2], crop[1] + crop[3]))

        def f(k):
            v = info.get(k)
            v = v.get("fidelity") if isinstance(v, dict) else v
            return f"{100 * v:.1f} %" if isinstance(v, (int, float)) else "–"
        items.append((f"{r.name}: zusammengesetzt {f('total')}", im,
                      f"Zerlegung {f('exact')}, {info.get('textures')} Texturen, {(info.get('shared') or {}).get('textures_shared', '–')} geteilt"))
    return sheet(items, path, title=title, cell=(470, 266), cols=5)
