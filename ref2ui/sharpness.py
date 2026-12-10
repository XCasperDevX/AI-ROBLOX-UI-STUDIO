"""Schärfe der Vorlage messen und das Rendering vor dem Vergleich angleichen.

Viele Vorlagen sind Videobilder oder hochskalierte Screenshots: ihre Kanten sind weicher als ein frisches
Rendering. Ein pixelweiser Vergleich bestraft dann jede Kante, obwohl Lage, Farbe und Form stimmen, und die
Diff-Schleife stellt Konturen und Schriftgrössen falsch ein.

Gemessen wird an den geraden Kanten der Flächen (Panels, Balken): quer zu jeder Kante ein Helligkeits-Profil,
gemittelt entlang der Kante (das unterdrückt Textur und Rauschen). Aus dem steilsten Sprung und der Höhe des
Übergangs folgt die Unschärfe der Kante als Gauss-Sigma in Pixeln; der Median über alle Kanten gilt für das Bild.
Dieselbe Messung am Rendering ergibt dessen Schärfe, die Differenz fehlt dem Rendering. Text bleibt aussen vor:
eine falsche Schrift soll nicht als "Unschärfe" durchgehen.

Angeglichen wird nur das Rendering für den Vergleich; das Dokument bleibt scharf. Der Bericht nennt beide
Werte: Treue roh (scharfes Rendering) und Treue bei der Schärfe der Vorlage.
"""
from __future__ import annotations

import cv2
import numpy as np

HALF = 9                # Profil reicht 9 px auf jede Seite der Kante
MIN_CONTRAST = 14.0     # L*-Sprung im Vorlagen-Profil, ab dem eine Kante zählt
MAX_SIGMA = 3.0
MIN_SIGMA = 0.6         # darunter gilt die Vorlage als scharf
MIN_EDGES = 6


def _profiles(L, box, W, H):
    """Vier Querprofile (links, rechts, oben, unten) einer Box: Mittel über die mittleren 60 % der Kante."""
    x, y, w, h = (int(round(v)) for v in box)
    out = []
    if w < 24 or h < 24:
        return out
    ys = slice(max(0, y + h // 5), min(H, y + h - h // 5))
    xs = slice(max(0, x + w // 5), min(W, x + w - w // 5))
    for c in (x, x + w):
        if HALF <= c < W - HALF:
            out.append(L[ys, c - HALF:c + HALF].mean(0))
    for r in (y, y + h):
        if HALF <= r < H - HALF:
            out.append(L[r - HALF:r + HALF, xs].mean(1))
    return out


def _erfinv(y):
    # Winitzki-Näherung, für 0 <= y < 1 auf 2e-3 genau
    a = 0.147
    ln = np.log(1 - y * y)
    t = 2 / (np.pi * a) + ln / 2
    return float(np.sqrt(np.sqrt(t * t - ln / a) - t))


def edge_sigma(profile):
    """Unschärfe einer Kante aus ihrem Querprofil: steilster Sprung zwischen Nachbarpixeln geteilt durch die Höhe
    des ganzen (monotonen) Übergangs. Ein scharfer Sprung (ein Pixel) ergibt ~0.3, ein weicher entsprechend mehr."""
    d = np.diff(profile)
    i = int(np.argmax(np.abs(d)))
    sg = np.sign(d[i])
    lo = i
    while lo > 0 and d[lo - 1] * sg > 0.02 * abs(d[i]):
        lo -= 1
    hi = i
    while hi < len(d) - 1 and d[hi + 1] * sg > 0.02 * abs(d[i]):
        hi += 1
    height = abs(float(profile[hi + 1] - profile[lo]))
    if height < MIN_CONTRAST:
        return None
    r = min(0.985, abs(float(d[i])) / height)
    return 1.0 / (2.0 * np.sqrt(2.0) * _erfinv(r))


def image_sigma(img, scene, params):
    """Kantenunschärfe eines Bildes an den Flächen-Kanten der Szene: (Median-Sigma, Anzahl Kanten)."""
    H, W = img.shape[:2]
    L = cv2.cvtColor(np.clip(img, 0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)[..., 0]
    vals = []
    for n in scene["nodes"]:
        if n["kind"] not in ("panel", "bar") or n["id"] not in params:
            continue
        p = params[n["id"]]
        for prof in _profiles(L, [p["x"], p["y"], p["w"], p["h"]], W, H):
            v = edge_sigma(prof)
            if v is not None:
                vals.append(v)
    if len(vals) < MIN_EDGES:
        return None, len(vals)
    return float(np.median(vals)), len(vals)


def estimate(ref, render, scene, params):
    """-> {"sigma": Unschärfe, die dem Rendering fehlt (0 = Vorlage ist scharf), "ref", "render", "edges"}"""
    sr, n = image_sigma(ref, scene, params)
    sm, _ = image_sigma(render, scene, params)
    out = {"sigma": 0.0, "ref": sr and round(sr, 2), "render": sm and round(sm, 2), "edges": n}
    if sr is None:
        return out
    sm = sm if sm is not None else 0.35
    if sr > sm:
        v = float(np.sqrt(sr ** 2 - sm ** 2))
        out["sigma"] = round(min(v, MAX_SIGMA), 2) if v >= MIN_SIGMA else 0.0
    return out


def apply(img, sigma):
    return cv2.GaussianBlur(img, (0, 0), sigma) if sigma and sigma > 0 else img
