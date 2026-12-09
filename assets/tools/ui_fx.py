"""Eigene UI-Effekt-Texturen zeichnen (Glow, Sonnenstrahlen, Funkeln, Ring, Speedlines, Halbton, Schimmer).

Alles prozedural mit numpy ueber vfxtex (roclicks-skills/roblox-vfx, MIT, third_party/roclicks-skills/roblox-vfx/).
Die Bilder gehoeren damit uns und duerfen ins Open-Source-Repo. Weisse Formen auf Transparenz: in Roblox ueber
ImageColor3 einfaerben; mode additive (auf Schwarz) fuer leuchtende Ebenen.

  python assets/tools/ui_fx.py [--out assets/fx] [--size 512] [--only sunburst,glow] [--review]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "third_party", "roclicks-skills", "roblox-vfx", "scripts"))
import vfxtex as vt  # noqa: E402
import numpy as np  # noqa: E402


def glow(size):
    x, y = vt.tex_coords(size)
    r = np.sqrt(x * x + y * y)
    return np.clip(1 - r, 0, 1) ** 2.2


def sunburst(size, rays=16):
    x, y = vt.tex_coords(size)
    r, a = vt.tex_polar(x, y)
    band = (np.cos(a * rays) * 0.5 + 0.5) ** 2.5
    fade = np.clip(1 - r, 0, 1) ** 1.4
    return band * fade


def sparkle(size):
    x, y = vt.tex_coords(size)
    r = np.sqrt(x * x + y * y)
    star = np.maximum(np.clip(1 - np.abs(x) * 14 - np.abs(y) * 1.05, 0, 1), np.clip(1 - np.abs(y) * 14 - np.abs(x) * 1.05, 0, 1))
    diag = np.maximum(np.clip(1 - np.abs(x - y) * 10 - np.abs(x + y) * 2.2, 0, 1),
                      np.clip(1 - np.abs(x + y) * 10 - np.abs(x - y) * 2.2, 0, 1)) * 0.5
    core = np.clip(1 - r * 5, 0, 1) ** 1.5
    return np.clip(star ** 2 + diag ** 2 + core, 0, 1)


def ring(size):
    x, y = vt.tex_coords(size)
    r = np.sqrt(x * x + y * y)
    return np.exp(-((r - 0.78) / 0.07) ** 2) * np.clip((1 - r) * 8, 0, 1)


def speedlines(size):
    x, y = vt.tex_coords(size)
    r, a = vt.tex_polar(x, y)
    rng = np.random.default_rng(7)
    n = 72
    widths = rng.uniform(0.004, 0.02, n)
    angles = np.sort(rng.uniform(-np.pi, np.pi, n))
    starts = rng.uniform(0.45, 0.8, n)
    out = np.zeros_like(r)
    for ang, w, st in zip(angles, widths, starts):
        d = np.abs(np.angle(np.exp(1j * (a - ang))))
        line = np.clip(1 - d / w, 0, 1) * np.clip((r - st) / (1.0 - st), 0, 1)
        out = np.maximum(out, line)
    return out * np.clip((1.42 - r) * 4, 0, 1)


def halftone(size, cells=16):
    x, y = vt.tex_coords(size)
    u, v = (x + 1) / 2 * cells, (y + 1) / 2 * cells
    fx, fy = u - np.floor(u) - 0.5, v - np.floor(v) - 0.5
    radius = 0.08 + 0.38 * np.clip((x + 1) / 2, 0, 1)  # Verlauf links klein, rechts gross
    return vt.tex_edge(radius - np.sqrt(fx * fx + fy * fy), 0.0, 0.03)


def shine(size):
    x, y = vt.tex_coords(size)
    d = np.abs(x * 0.8 + y * 0.6)
    return np.exp(-(d / 0.08) ** 2) * 0.9 + np.exp(-((x * 0.8 + y * 0.6 - 0.28) / 0.03) ** 2) * 0.6


EFFECTS = {"glow": glow, "sunburst": sunburst, "sparkle": sparkle, "ring": ring,
           "speedlines": speedlines, "halftone": halftone, "shine": shine}


def build(out=None, size=512, only=None):
    vt.OUTPUT_DIR = out or os.path.join(ROOT, "assets", "fx")
    paths = []
    for name, fn in EFFECTS.items():
        if only and name not in only:
            continue
        paths.append(vt.draw_texture("fx-" + name, fn, size=size))
    return paths


def main(argv):
    opt = {}
    flags = {"review"}
    i = 0
    while i < len(argv):
        k = argv[i].lstrip("-")
        if k in flags:
            opt[k] = True
            i += 1
        else:
            opt[k] = argv[i + 1]
            i += 2
    paths = build(opt.get("out"), int(opt.get("size", 512)), opt["only"].split(",") if opt.get("only") else None)
    for p in paths:
        print(p)
    if opt.get("review"):
        print(vt.review(paths, out=os.path.join(ROOT, "out", "fx-review.png")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
