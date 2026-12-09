"""Wahrnehmungs-Masse je Element: was das Auge sieht, nicht nur "gleiche Pixel".

Je Baustein (Box aus den Fit-Parametern) im Vergleich Referenz gegen Nachbau:
- ssim:    Struktur-Ähnlichkeit (Wang et al. 2004) auf Helligkeit, Gauss-Fenster 1.5 px. 1 = gleich.
- de:      mittlerer Farbabstand dE (CIE76, Lab). Unter ~2 kaum sichtbar, über 8 deutlich.
- edge_f1: Übereinstimmung der Kanten (Sobel-Betrag über Schwelle), F1 mit 1 px Toleranz.
- grain:   Textur-Verhältnis Nachbau/Referenz der Feinstruktur (Hochpass-Energie). 1 = gleich viel Korn,
           0.2 = Nachbau viel glatter (typisch: Stein/Metall im Original, flache Fläche im Nachbau).
- score:   eine Zahl 0..1 aus den vier Massen (Gewichte unten), damit sich Elemente sortieren lassen.

Grenze: ssim und edge_f1 strafen 1 px Versatz an feinen Strichen stark; grain sagt nur "wie viel", nicht
"welches" Korn. Alle Masse sind deterministisch.
"""
from __future__ import annotations

import cv2
import numpy as np

from .imageops import delta_e, srgb_to_lab

WEIGHTS = {"ssim": 0.35, "de": 0.25, "edge_f1": 0.2, "grain": 0.2}
EDGE_THR = 0.08  # Sobel-Betrag (0..~4) über dem eine Kante zählt
DE_SCALE = 20.0  # dE, bei dem der Farbanteil des Scores 0 ist


def _gray(rgb):
    return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32)


def ssim_map(a, b, sigma=1.5):
    C1, C2 = 0.01 ** 2, 0.03 ** 2
    g = lambda x: cv2.GaussianBlur(x, (0, 0), sigma)  # noqa: E731
    mu_a, mu_b = g(a), g(b)
    va, vb, cov = g(a * a) - mu_a ** 2, g(b * b) - mu_b ** 2, g(a * b) - mu_a * mu_b
    return ((2 * mu_a * mu_b + C1) * (2 * cov + C2)) / ((mu_a ** 2 + mu_b ** 2 + C1) * (va + vb + C2))


def edges(g):
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    return np.hypot(gx, gy) > EDGE_THR


def edge_f1(ea, eb):
    if ea.sum() == 0 and eb.sum() == 0:
        return 1.0
    k = np.ones((3, 3), np.uint8)
    da, db = cv2.dilate(ea.astype(np.uint8), k) > 0, cv2.dilate(eb.astype(np.uint8), k) > 0
    p = (eb & da).sum() / max(1, eb.sum())
    r = (ea & db).sum() / max(1, ea.sum())
    return float(2 * p * r / max(p + r, 1e-6))


def grain_energy(g):
    """Feinstruktur: Standardabweichung des Hochpasses (Bild minus Gauss 2 px)."""
    return float((g - cv2.GaussianBlur(g, (0, 0), 2.0)).std())


def compare(ref, img, box, mask=None):
    """Masse für eine Box [x, y, w, h]; mask (gleiche Grösse wie das Bild) schliesst Pixel aus (False = ignorieren)."""
    H, W = ref.shape[:2]
    x, y, w, h = (int(round(v)) for v in box)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return None
    r, i = ref[y0:y1, x0:x1].astype(np.float32), img[y0:y1, x0:x1].astype(np.float32)
    m = np.ones(r.shape[:2], bool) if mask is None else mask[y0:y1, x0:x1]
    if m.sum() < 9:
        return None
    gr, gi = _gray(r), _gray(i)
    s = float(ssim_map(gr, gi)[m].mean())
    de = float(delta_e(srgb_to_lab(r), srgb_to_lab(i))[m].mean())
    ef = edge_f1(edges(gr) & m, edges(gi) & m)
    er, ei = grain_energy(gr), grain_energy(gi)
    grain = float(min(ei, er) / max(ei, er, 1e-4)) if max(ei, er) > 0.004 else 1.0
    score = (WEIGHTS["ssim"] * max(0.0, s) + WEIGHTS["de"] * max(0.0, 1 - de / DE_SCALE)
             + WEIGHTS["edge_f1"] * ef + WEIGHTS["grain"] * grain)
    return {"ssim": round(s, 3), "de": round(de, 2), "edge_f1": round(ef, 3), "grain": round(grain, 3),
            "grain_ref": round(er, 4), "grain_img": round(ei, 4), "score": round(score, 3)}


def per_node(ref, img, scene, params, valid=None):
    out = {}
    for n in scene["nodes"]:
        if n["kind"] == "group" or n["id"] not in params:
            continue
        p = params[n["id"]]
        r = compare(ref, img, [p["x"], p["y"], p["w"], p["h"]], valid)
        if r:
            r["kind"] = n["kind"]
            out[n["id"]] = r
    return out


def summary(nodes: dict) -> dict:
    """Pixelgewichtet wäre hier irreführend (grosse Flächen dominieren): einfacher Mittelwert je Art."""
    by = {}
    for v in nodes.values():
        by.setdefault(v["kind"], []).append(v)
    out = {}
    for k, vs in by.items():
        out[k] = {m: round(float(np.mean([v[m] for v in vs])), 3) for m in ("ssim", "de", "edge_f1", "grain", "score")}
        out[k]["count"] = len(vs)
    allv = list(nodes.values())
    if allv:
        out["alle"] = {m: round(float(np.mean([v[m] for v in allv])), 3) for m in ("ssim", "de", "edge_f1", "grain", "score")}
        out["alle"]["count"] = len(allv)
    return out
