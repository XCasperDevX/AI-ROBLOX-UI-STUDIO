"""Spez: eine Komponente nur als Zahlen beschreiben und allein daraus neu zeichnen.

Die Analyse (layers.fit, layers.fit_bar) misst an der Vorlage. Diese Stufe schreibt das Ergebnis als reine
Bauanleitung auf: Kanten und Schrägen, Farbverläufe als Stützpunkte, Zeilenprofile, Randprofil je Seite,
Punktraster als Periode + Punktform, Wert. In der Spez steht kein Pixel der Vorlage. `draw(spec)` zeichnet
ausschliesslich aus diesen Zahlen; das Ergebnis wird wie jede andere Fassung gegen die Vorlage gemessen.

Damit ist die Analyse ein eigenes Ergebnis (spec.json, SPEC.md, Annotationsbögen), getrennt vom Nachbau:
ein Nachbau (z. B. React-Luau-Komponenten) braucht nur die Spez, nie den Screenshot.
"""
from __future__ import annotations

import math
import warnings

import cv2
import numpy as np

from . import layers as L

SPEC_VERSION = 1


# ---------------------------------------------------------------- Stützpunkte

def _hex(c):
    return "#%02X%02X%02X" % tuple(int(round(min(255.0, max(0.0, float(v))))) for v in c)


def _rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def _kp(pos, vals, tol, max_n=16):
    """Wenige Stützpunkte (linear dazwischen) für vals (n, C) über pos (n), Abweichung <= tol."""
    vals = np.asarray(vals, float).reshape(len(pos), -1)
    pos = np.asarray(pos, float)
    pick = [0, len(pos) - 1]
    while True:
        idx = sorted(set(pick))
        est = np.stack([np.interp(pos, pos[idx], vals[idx, c]) for c in range(vals.shape[1])], 1)
        err = np.abs(est - vals).max(1)
        i = int(np.argmax(err))
        if err[i] <= tol or len(idx) >= max_n or i in idx:
            return idx
        pick.append(i)


def _lin(pos, kpos, kval):
    kval = np.asarray(kval, float).reshape(len(kpos), -1)
    return np.stack([np.interp(pos, kpos, kval[:, c]) for c in range(kval.shape[1])], 1)


def _gradient(g):
    """Farbverlauf über die Breite wie ein UIGradient: [{t, c}] (t an Pixelmitten, 0..1)."""
    return [{"t": round(t, 4), "c": _hex(v)} for t, v in L.keypoints(np.asarray(g, float))]


def _gradient_at(grad, n):
    t = (np.arange(n) + 0.5) / n
    return L._gamma_interp(t, [k["t"] for k in grad], np.array([_rgb(k["c"]) for k in grad], float))


def _rows(s, y0=0):
    """Zeilenprofil (Helligkeit je Kanal, 0..1) als Stützpunkte über y."""
    s = np.asarray(s, float)
    y = np.arange(len(s), dtype=float)
    return [{"y": int(i + y0), "f": [round(float(v), 3) for v in s[i]]} for i in _kp(y, s, 0.012, 14)]


def _rows_at(rows, h):
    return _lin(np.arange(h, dtype=float), [r["y"] for r in rows], [r["f"] for r in rows])


# ---------------------------------------------------------------- Viereckige Bausteine

def _dot_params(tile, px, py):
    """Punktform aus der gemessenen Kachel: Lage, Radius, Weichheit, versetzt ja/nein, Restfehler."""
    M, K = tile.shape
    big = cv2.GaussianBlur(np.tile(tile.astype(np.float32), (3, 3)), (0, 0), 0.8)[M:2 * M, K:2 * K]   # periodisch geglättet
    j, i = np.unravel_index(int(np.argmax(big)), tile.shape)
    cx, cy = (i + 0.5) / K * px, (j + 0.5) / M * py
    u, v = (np.arange(K) + 0.5) / K * px, (np.arange(M) + 0.5) / M * py
    U, V = np.meshgrid(u, v)

    def rad(ox, oy):
        du = (U - ox + px / 2) % px - px / 2
        dv = (V - oy + py / 2) % py - py / 2
        return np.hypot(du, dv)

    r1, r2 = rad(cx, cy), rad(cx + px / 2, cy + py / 2)
    best = None
    for stag in (False, True):
        r = np.minimum(r1, r2) if stag else r1
        for R in np.arange(0.4, min(px, py) / 2 + 0.01, 0.1):
            for S in (0.4, 0.7, 1.0, 1.5, 2.0, 3.0):
                p = np.clip((R - r) / S + 0.5, 0, 1)
                A = float((p * tile).sum() / max(float((p * p).sum()), 1e-6))
                e = float(((A * p - tile) ** 2).mean())
                if best is None or e < best[0]:
                    best = (e, stag, float(R), float(S), min(A, 1.0))
    e, stag, R, S, A = best
    sx, sy = px / K, py / M                                   # Mitte auf Bruchteile eines Fachs nachführen
    for oy in np.linspace(-0.5, 0.5, 5) * sy:
        for ox in np.linspace(-0.5, 0.5, 5) * sx:
            r = rad(cx + ox, cy + oy)
            if stag:
                r = np.minimum(r, rad(cx + ox + px / 2, cy + oy + py / 2))
            p = np.clip((R - r) / S + 0.5, 0, 1)
            a = float((p * tile).sum() / max(float((p * p).sum()), 1e-6))
            err = float(((a * p - tile) ** 2).mean())
            if err < e:
                e, A, best = err, min(a, 1.0), (ox, oy)
    if len(best) == 2:
        cx, cy = cx + best[0], cy + best[1]
    return {"center": [round(cx, 2), round(cy, 2)], "radius": round(R, 2), "softness": round(S, 2), "peak": round(A, 3),
            "staggered": bool(stag), "rms": round(math.sqrt(e), 3)}


def _dot_tile(dot, px, py):
    K, M = max(2, int(round(px * L.PAT_BINS))), max(2, int(round(py * L.PAT_BINS)))
    U, V = np.meshgrid((np.arange(K) + 0.5) / K * px, (np.arange(M) + 0.5) / M * py)

    def rad(ox, oy):
        return np.hypot((U - ox + px / 2) % px - px / 2, (V - oy + py / 2) % py - py / 2)

    cx, cy = dot["center"]
    r = rad(cx, cy)
    if dot["staggered"]:
        r = np.minimum(r, rad(cx + px / 2, cy + py / 2))
    return dot["peak"] * np.clip((dot["radius"] - r) / dot["softness"] + 0.5, 0, 1)


def quad_spec(model):
    """Reine Zahlen eines viereckigen Bausteins (Ergebnis von layers.fit)."""
    w, h = model["size"]
    q = model["quad"]
    sp = {"kind": "quad", "size": [w, h],
          "edges": {s: {"at": round(q[s][0], 2), "slope": round(q[s][1], 4)} for s in L.SIDES},
          "value": None if L.value_of(model) is None else round(L.value_of(model), 4)}
    for name, reg in model["regions"].items():
        sp[name] = {"columns": _gradient(reg["g"][:w]), "rows": _rows(reg["s"][:h])}
    if model.get("boundary"):
        a, k = model["boundary"]
        dd = np.arange(-4.0, 4.0 + 1e-6, L.D_STEP)
        e = model.get("edge", (dd > 0).astype(float))
        idx = _kp(dd, e, 0.03, 8)
        sp["boundary"] = {"x_mid": round(a + k * h / 2, 2), "slope": round(k, 4),
                          "blend": [{"d": round(float(dd[i]), 2), "ground": round(float(e[i]), 3)} for i in idx]}
    pat = model.get("pattern")
    if pat and pat.get("mode") != "baked":
        px, py = pat["period"]
        a, col = L.pattern_gradient(model)
        rect = L.pattern_rect(model)
        if rect:
            xs = np.arange(rect[0], rect[2], dtype=float)
            ia = _kp(xs, a[rect[0]:rect[2]], 0.012, 14)
            ic = _kp(xs, col[rect[0]:rect[2]], 3.0, 10)
            sp["pattern"] = {"kind": "dots", "period": [round(px, 3), round(py, 3)], "origin": [round(float(v), 2) for v in pat["origin"]],
                             "dot": _dot_params(pat["tile"], px, py), "rect": [int(v) for v in rect],
                             "opacity": [{"x": int(xs[i]), "a": round(float(a[int(xs[i])]), 3)} for i in ia],
                             "color": [{"x": int(xs[i]), "c": _hex(col[int(xs[i])])} for i in ic]}
    elif pat:
        sp["pattern"] = {"kind": "dots-2d", "period": [round(v, 3) for v in pat["period"]], "shear": round(pat.get("shear", 0.0), 4),
                         "note": "Stärke ändert sich in zwei Richtungen: noch nicht als Zahlen beschrieben"}
    dd = -L.D_OUT + np.arange(int(round((L.D_OUT + L.D_IN) / L.D_STEP)) + 1) * L.D_STEP
    fr = {}
    for s in L.SIDES:
        f = model["frame"].get(s)
        if f is None:
            continue
        both = np.concatenate([f["rgb"] * f["a"][:, None] / 255.0 * 60.0, f["a"][:, None] * 60.0], 1)   # Farbe zählt nur, wo sie deckt
        idx = _kp(dd, both, 1.5, 14)
        fr[s] = [{"d": round(float(dd[i]), 2), "c": _hex(f["rgb"][i]), "a": round(float(f["a"][i]), 3)} for i in idx]
    sp["frame"] = {"note": "d = Abstand zur Kante in px, innen positiv", "sides": fr}
    return sp


def quad_model(sp):
    """Modell (Felder wie layers.fit) allein aus der Spez."""
    w, h = sp["size"]
    q = {s: (sp["edges"][s]["at"], sp["edges"][s]["slope"]) for s in L.SIDES}
    q["size"] = [w, h]
    model = {"size": [w, h], "quad": q, "boundary": None, "box": L.inner_box(q), "regions": {}}
    for name in ("ground", "fill"):
        if name in sp:
            model["regions"][name] = {"g": _gradient_at(sp[name]["columns"], w), "s": _rows_at(sp[name]["rows"], h)}
    if sp.get("boundary"):
        b = sp["boundary"]
        model["boundary"] = (b["x_mid"] - b["slope"] * h / 2, b["slope"])
        dd = np.arange(-4.0, 4.0 + 1e-6, L.D_STEP)
        model["edge"] = np.interp(dd, [p["d"] for p in b["blend"]], [p["ground"] for p in b["blend"]])
    p = sp.get("pattern")
    if p and p["kind"] == "dots":
        px, py = p["period"]
        tile = _dot_tile(p["dot"], px, py)
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        xs = np.arange(w, dtype=float)
        a = np.interp(xs, [k["x"] for k in p["opacity"]], [k["a"] for k in p["opacity"]], left=0.0, right=0.0)
        col = _lin(xs, [k["x"] for k in p["color"]], [_rgb(k["c"]) for k in p["color"]])
        model["pattern"] = {"period": [px, py], "shear": 0.0, "tile": tile, "origin": p["origin"], "grad": (a, col),
                            "P": L._tile_at(tile, x - p["origin"][0], y - p["origin"][1], px, py)}
    dd = -L.D_OUT + np.arange(int(round((L.D_OUT + L.D_IN) / L.D_STEP)) + 1) * L.D_STEP
    model["frame"] = {}
    for s, pts in sp["frame"]["sides"].items():
        d = [k["d"] for k in pts]
        model["frame"][s] = {"a": np.interp(dd, d, [k["a"] for k in pts]), "rgb": _lin(dd, d, [_rgb(k["c"]) for k in pts])}
    return model


# ---------------------------------------------------------------- Balken mit runden Enden

def _capsule(w, h, x0, x1, yc, R):
    """Für jede Pixelmitte: v = Lage quer zur Kapsel in Radien (oben negativ), an den Enden entlang des Kreises."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    x, y = x + 0.5, y + 0.5
    cx = np.clip(x, x0 + R, max(x0 + R, x1 - R))
    dx, dy = x - cx, y - yc
    rho = np.hypot(dx, dy)
    sin = np.where(rho > 1e-6, dy / np.maximum(rho, 1e-6), 0.0)
    return rho / R, sin, rho


def _across(profile, v, sin):
    """Querprofil auf die Kapsel legen: oben das Profil bei -rho, unten bei +rho, dazwischen nach Winkel gemischt."""
    pos = [p["v"] for p in profile]
    val = np.array([p["f"] for p in profile], float)
    top = np.stack([np.interp(-v, pos, val[:, c]) for c in range(val.shape[1])], -1)
    bot = np.stack([np.interp(v, pos, val[:, c]) for c in range(val.shape[1])], -1)
    t = ((1 + sin) / 2)[..., None]
    return top * (1 - t) + bot * t


def _glint_params(img, x_off, y_off, xb, yc, R):
    """Glanzpunkt als Formel. Ragt er deutlich über den Balken hinaus, ist es eine Perle (Knauf): Breite, Höhe,
    Rundung, Farbe je Zeile. Sonst ein Lichtfleck mit Schweif: Kern (Lage, Höhe, Farbe, Deckung) und wie weit er
    nach links und rechts ausläuft. Lage relativ zu Füllgrenze und Balkenmitte."""
    a = img[..., 3] / 255.0
    rgb = img[..., :3]
    hh, ww = a.shape
    ys = np.arange(hh) + 0.5 + y_off
    out_rows = np.abs(ys - yc) > R + 1.0
    stick = (a > 0.5) & out_rows[:, None]
    above, below = int(stick[ys < yc].sum()), int(stick[ys > yc].sum())
    if above >= 8 and below >= 8:                               # ragt oben und unten über den Balken: Perle
        wide = (a > 0.3) & out_rows[:, None]                      # Breite an der breitesten Zeile ausserhalb des Balkens
        cols = np.where(wide[int(np.argmax(wide.sum(1)))])[0]
        bx0, bx1 = int(cols[0]), int(cols[-1]) + 1
        rows = np.where((a[:, bx0:bx1] > 0.5).mean(1) > 0.4)[0]
        by0, by1 = int(rows[0]), int(rows[-1]) + 1
        colrow = L._fill_nan(np.array([np.median(rgb[j, bx0:bx1][a[j, bx0:bx1] > 0.5], 0) if (a[j, bx0:bx1] > 0.5).any() else [np.nan] * 3
                                       for j in range(by0, by1)]))
        idx = _kp(np.arange(by1 - by0, dtype=float), colrow, 4.0, 8)
        return {"kind": "bead", "dx": round(x_off + (bx0 + bx1) / 2 - xb, 2), "dy": round(y_off + (by0 + by1) / 2 - yc, 2),
                "width": int(bx1 - bx0), "height": int(by1 - by0), "radius": round(min(bx1 - bx0, by1 - by0) / 2, 1),
                "rows": [{"y": int(i), "c": _hex(colrow[i])} for i in idx]}
    near = np.abs(ys - yc) <= R + 2.0
    wgt = cv2.GaussianBlur((a * rgb.max(-1) / 255.0 * near[:, None]).astype(np.float32), (0, 0), 0.8)
    j, i = np.unravel_index(int(np.argmax(wgt)), wgt.shape)
    A = float(min(1.0, a[max(0, j - 1): j + 2, max(0, i - 1): i + 2].max()))
    row = a[max(0, j - 1): j + 2].mean(0)
    col = a[:, max(0, i - 1): i + 2].mean(1)

    def half(v, k, step):
        """Abstand, in dem v von der Stelle k aus auf die Hälfte gefallen ist (linear dazwischen)."""
        top, n, d = v[k], len(v), 0
        while 0 <= k + step < n and v[k + step] > 0.5 * top:
            k += step
            d += 1
        nxt = v[k + step] if 0 <= k + step < n else 0.0
        return d + (v[k] - 0.5 * top) / max(v[k] - nxt, 1e-6)

    c = rgb[max(0, j - 1): j + 2, max(0, i - 1): i + 2].reshape(-1, 3).mean(0)      # Farbe im Kern
    r2 = lambda v: round(float(v), 2)
    return {"kind": "comet", "dx": r2(x_off + i + 0.5 - xb), "dy": r2(y_off + j + 0.5 - yc), "a": round(A, 3), "c": _hex(c),
            "left": r2(half(row, i, -1) / 1.177), "right": r2(half(row, i, 1) / 1.177),
            "up": r2(half(col, j, -1) / 1.177), "down": r2(half(col, j, 1) / 1.177),
            "note": "Deckung = a * exp(-0.5*(dx/links|rechts)^2) * exp(-0.5*(dy/oben|unten)^2)"}


def _cap_circle(tex, seen, xa, y0, y1):
    """Kreis durch den Umriss des linken, runden Endes (nur sichtbare Zeilen): (cx, cy, R) oder None.
    So lassen sich Mitte und Radius auch bestimmen, wenn die untere Hälfte des Balkens verdeckt ist."""
    h, w = tex.shape[:2]
    lum = cv2.GaussianBlur(tex[..., :3].sum(-1) * tex[..., 3] / 255.0, (0, 0), 0.8)
    gx = np.gradient(lum, axis=1)
    sm = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    n = int(min(w // 4, xa + 14))
    pts = []
    for y in range(max(0, y0 - 1), min(h, y1 + 1)):
        if sm[y, :n].mean() < 0.9:
            continue
        i, v = L._subpix(gx[y, :n])
        if v > 0.35 * gx[max(0, y0): y1, :n].max():
            pts.append((i + 0.5, y + 0.5))
    if len(pts) < 5:
        return None
    P = np.array(pts)
    A = np.c_[2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))]
    sol, *_ = np.linalg.lstsq(A, (P ** 2).sum(1), rcond=None)
    cx, cy = float(sol[0]), float(sol[1])
    R = math.sqrt(max(sol[2] + cx * cx + cy * cy, 0.0))
    res = float(np.abs(np.hypot(P[:, 0] - cx, P[:, 1] - cy) - R).mean())
    if not (2.5 <= R <= h / 2 + 1) or res > 0.8 or not (y0 - 1 <= cy <= y1 + 1):
        return None
    return cx, cy, R


def _bar_spec_layers(tex, seen=None, m=None):
    """Reine Zahlen eines Balkens mit runden Enden: Kapsel (Lage, Radius), Querprofil von Schiene und Füllung,
    Farbverlauf der Füllung, Wert, Glanzpunkt als Formel. Nichts ausserhalb des Balkens (kein Hintergrund)."""
    m = m or L.fit_bar(tex, seen)
    if m is None:
        return None
    w, h = m["size"]
    xa, xz, xb = m["xa"], m["xz"], m["xb"]
    white, g = m["white"], m["g"]
    fl = m["fill_slice"][0]
    s, af = white[:, fl + 1, :3].astype(float), white[:, fl + 1, 3].astype(float)
    lum = (s * g[len(g) // 2][None]).max(1) * af
    rows = np.where(lum >= 0.3 * lum.max())[0]
    y0, y1 = int(rows[0]), int(rows[-1]) + 1
    yc, R = (y0 + y1) / 2.0, (y1 - y0) / 2.0
    circ = _cap_circle(np.asarray(tex, np.float32), seen, xa, y0, y1)
    if circ:                                                    # runder Anfang der Füllung als Kreis: Mitte und Radius
        yc, R = circ[1], circ[2]
        xa = circ[0] - R
    cl = m["track_slice"][0]
    pg = m["track"][:, min(w - 1, cl + 2), :3].astype(float)
    ta = m["track"][:, min(w - 1, cl + 2), 3].astype(float) / 255.0
    ys = np.arange(h) + 0.5
    v = (ys - yc) / R
    inside = np.abs(v) <= 1.0 + 0.5 / R
    # Schiene: Farbe quer zur Kapsel (nur innen), Füllung: Helligkeit je Kanal und Deckung (mit Schein nach aussen)
    # fast ganz verdeckte Zeilen (Nachbar liegt darüber) sind keine Messung: dort gilt das gespiegelte Profil
    sm = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    hidden = sm[:, int(xa) + 4: max(int(xa) + 5, int(xb) - 4)].mean(1) < 0.5
    mirrored = False
    for j in np.where(hidden)[0]:
        k = int(round(2 * yc - 1 - j))
        if 0 <= k < h and not hidden[k]:
            s[j], af[j], pg[j] = s[k], af[k], pg[k]
            mirrored = True
    it = np.where(inside)[0]
    idx = [it[i] for i in _kp(v[it], pg[it], 3.0, 10)]
    track = [{"v": round(float(v[i]), 3), "c": _hex(pg[i])} for i in idx]
    af = np.where(hidden & (np.abs(v) > 1.1), 0.0, af)           # unter einem Nachbarn keinen Schein erfinden
    glow = np.where((af > 0.04) & (np.abs(v) <= 1.7))[0]
    both = np.concatenate([s[glow] * af[glow, None], af[glow, None]], 1)
    idx = [glow[i] for i in _kp(v[glow], both, 0.02, 14)]
    fill = [{"v": round(float(v[i]), 3), "f": [round(float(c), 3) for c in s[i]], "a": round(float(af[i]), 3)} for i in idx]
    sp = {"kind": "bar", "size": [w, h],
          "capsule": {"x0": round(xa, 2), "x1": round(xz, 2), "yc": round(yc, 2), "radius": round(R, 2)},
          "value": round(L.value_of(m), 4), "lower_half_mirrored": bool(mirrored),
          "track": {"note": "v = Lage quer zum Balken in Radien: -1 oberer Rand, 0 Mitte, +1 unterer Rand", "across": track},
          "fill": {"across": fill, "columns": _gradient(g[: max(4, int(round(xb)))]), "end_softness": 1.0}}
    gl = m.get("glint")
    if gl:
        sp["glint"] = _glint_params(gl["image"], gl["rect"][0], gl["rect"][1], xb, yc, R)
    return sp


def _run(mask):
    """Längster zusammenhängender Lauf wahrer Werte: (anfang, ende) oder None."""
    best, start = None, None
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if best is None or i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def _star(X, Y, g):
    """Deckung eines vierzackigen Sterns: s = ((|dx|/Länge)^p + (|dy|/Länge)^p)^(1/p), voll bis s = core, bei s = 1 null."""
    dx, dy = X - g["x"], Y - g["y"]
    sx = np.abs(dx) / np.where(dx < 0, g["left"], g["right"])
    sy = np.abs(dy) / np.where(dy < 0, g["up"], g["down"])
    s = (sx ** g["p"] + sy ** g["p"]) ** (1.0 / g["p"])
    return g["a"] * np.clip((1.0 - s) / max(1.0 - g["core"], 1e-3), 0, 1)


def _star_fit(alpha, X, Y):
    """Stern an eine gemessene Deckungskarte anpassen (Abstieg je Grösse, kleinster quadratischer Fehler)."""
    sm = cv2.GaussianBlur(alpha.astype(np.float32), (0, 0), 1.0)
    j, i = np.unravel_index(int(np.argmax(sm)), sm.shape)
    g = {"x": float(X[j, i]), "y": float(Y[j, i]), "left": 5.0, "right": 5.0, "up": 5.0, "down": 5.0, "p": 0.8, "core": 0.3,
         "a": float(min(1.0, alpha[max(0, j - 1): j + 2, max(0, i - 1): i + 2].max()))}
    err = lambda q: float(((_star(X, Y, q) - alpha) ** 2).sum())
    steps = {"x": [-1, -0.25, 0.25, 1], "y": [-1, -0.25, 0.25, 1], "left": [-2, -0.5, 0.5, 2], "right": [-2, -0.5, 0.5, 2],
             "up": [-2, -0.5, 0.5, 2], "down": [-2, -0.5, 0.5, 2], "p": [-0.1, 0.1], "core": [-0.1, 0.1], "a": [-0.05, 0.05]}
    lo = {"left": 1.0, "right": 1.0, "up": 1.0, "down": 1.0, "p": 0.4, "core": 0.0, "a": 0.2}
    hi = {"p": 2.0, "core": 0.9, "a": 1.0}
    e = err(g)
    for _ in range(12):
        moved = False
        for k, st in steps.items():
            for d in st:
                q = dict(g)
                q[k] = min(max(g[k] + d, lo.get(k, -1e9)), hi.get(k, 1e9))
                e2 = err(q)
                if e2 < e - 1e-9:
                    g, e, moved = q, e2, True
        if not moved:
            break
    return g, math.sqrt(e / alpha.size)


def bar_spec(tex, seen=None):
    """Reine Zahlen eines Balkens mit runden Enden, direkt quer und längs gemessen: Kapsel (Lage, Radius), Querprofil
    von Schiene und Füllung (Median über die Spalten ihrer Zone), Farbverlauf der Füllung über die Länge, Füllgrenze
    mit Weichheit, Glanzpunkt als Formel (Stern oder Knauf). Nichts ausserhalb des Balkens (kein Hintergrund)."""
    m = L.fit_bar(tex, seen)
    if m is None:
        return None
    T = np.asarray(tex, np.float64)
    h, w = T.shape[:2]
    xa, xz, xb = float(m["xa"]), float(m["xz"]), float(m["xb"])
    r0 = h / 2.0
    for cap in (r0 + 1, 0.7 * r0, 0.45 * r0):                     # kurze Zone (fast leer, fast voll): näher an das runde Ende
        fz = np.arange(int(math.ceil(xa + cap)), int(math.floor(xb - 14)))
        tz = np.arange(int(math.ceil(xb + 8)), int(math.floor(xz - cap)))
        if len(fz) >= 6 and len(tz) >= 6:
            break
    if len(fz) < 6 or len(tz) < 6:                              # fast leer oder fast voll: eine Zone fehlt, alter Weg
        return _bar_spec_layers(tex, seen, m)
    PF, PT = np.median(T[:, fz], 1), np.median(T[:, tz], 1)       # je Zeile: R, G, B, Deckung
    solid = (PF[:, 3] >= 250) & (PT[:, 3] >= 250)
    differ = np.abs(PF[:, :3] - PT[:, :3]).max(1) > 12             # im Balken unterscheiden sich Füllung und Schiene, daneben nicht
    run = _run(solid & differ)
    if run is None or run[1] - run[0] < 5:
        return _bar_spec_layers(tex, seen, m)
    y0, y1 = run
    dist = lambda a_, b_: float(np.abs(PT[a_, :3] - PT[b_, :3]).max())
    for _ in range(2):                                           # Randzeilen, die noch zur Umgebung gehören (weicher Übergang), abziehen
        if y0 >= 1 and PT[y0 - 1, 3] > 60 and y1 - y0 > 8 and dist(y0, y0 - 1) < dist(y0, y0 + 2):
            y0 += 1
        if y1 < h and PT[y1, 3] > 60 and y1 - y0 > 8 and dist(y1 - 1, y1) < dist(y1 - 1, y1 - 3):
            y1 -= 1
    yc, R = (y0 + y1) / 2.0, (y1 - y0) / 2.0
    rows = np.arange(y0, y1)
    v = (rows + 0.5 - yc) / R
    peak = np.maximum(PF[rows, :3].max(0), 1.0)
    f = PF[rows, :3] / peak                                      # Füllung quer: Helligkeit je Kanal 0..1
    track = [{"v": round(float(v[i]), 3), "c": _hex(PT[rows[i], :3])} for i in _kp(v, PT[rows, :3], 3.0, 12)]
    fill = [{"v": round(float(v[i]), 3), "f": [round(float(c), 3) for c in f[i]], "a": 1.0} for i in _kp(v, f, 0.02, 14)]
    # Farbe der Füllung über die Länge: je Spalte der Faktor, mit dem das Querprofil die Spalte am besten trifft
    den = np.maximum((f * f).sum(0), 1e-6)
    cols = np.arange(int(math.ceil(xa + R)), int(math.floor(xb - 7)))
    col = (T[y0:y1][:, cols, :3] * f[:, None]).sum(0) / den       # (Spalten, 3)
    n = max(4, int(round(xb)))                                   # Verlauf über x = 0 .. Füllgrenze (wandert mit dem Wert)
    full = np.clip(np.stack([np.interp(np.arange(n) + 0.5, cols + 0.5, col[:, k]) for k in range(3)], 1), 0, 255)
    # Füllgrenze und ihre Weichheit: an den Zeilen abseits der Mitte (dort ist der Glanzpunkt schmal)
    side = np.where(np.abs(v) > 0.45)[0]
    span = np.arange(max(0, int(xb) - 12), min(w, int(xb) + 14))
    mids, softs = [], []
    for i in side:
        a_, b_ = PF[rows[i], :3] * full[-1] / peak, PT[rows[i], :3]
        dv = a_ - b_
        if np.abs(dv).max() < 25:
            continue
        t = np.clip(((T[rows[i], span, :3] - b_) * dv).sum(1) / (dv * dv).sum(), 0, 1)   # 1 = Füllung, 0 = Schiene
        mids.append(span[0] + float(np.clip((t - 0.25) / 0.5, 0, 1).sum()))
        softs.append(float(((t > 0.1) & (t < 0.9)).sum()) * 1.25 + 1.0)
    if mids:
        xb = float(np.median(mids))
    soft = float(np.clip(np.median(softs), 1.0, 8.0)) if softs else 1.0
    sp = {"kind": "bar", "size": [w, h],
          "capsule": {"x0": round(xa, 2), "x1": round(xz, 2), "yc": round(yc, 2), "radius": round(R, 2)},
          "value": round(float(np.clip((xb - xa) / max(xz - xa, 1e-6), 0, 1)), 4), "lower_half_mirrored": False,
          "track": {"note": "v = Lage quer zum Balken in Radien: -1 oberer Rand, 0 Mitte, +1 unterer Rand", "across": track},
          "fill": {"across": fill, "columns": _gradient(full), "end_softness": round(soft, 2)}}
    gl = m.get("glint")
    if gl:
        old = _glint_params(gl["image"], gl["rect"][0], gl["rect"][1], xb, yc, R)
        if old["kind"] == "bead":
            sp["glint"] = old
            return sp
    # Glanzpunkt: was über dem Balken ohne Glanz an Weiss liegt, als Stern beschrieben
    base = bar_draw(sp)
    x0w, x1w = max(0, int(xb) - 22), min(w, int(xb) + 16)
    ya, yb = max(0, y0 - 3), min(h, y1 + 3)
    B = base[ya:yb, x0w:x1w]
    under = np.where(B[..., 3:4] > 128, B[..., :3], T[ya:yb, x0w:x1w, :3] * 0 + PT[ya:yb, None, :3])
    crgb = np.array([255.0, 255.0, 255.0])
    num = ((T[ya:yb, x0w:x1w, :3] - under) * (crgb - under)).sum(-1)
    alpha = np.clip(num / np.maximum(((crgb - under) ** 2).sum(-1), 1.0), 0, 1)
    if seen is not None:
        alpha = alpha * (cv2.erode(np.asarray(seen, np.uint8), np.ones((3, 3), np.uint8))[ya:yb, x0w:x1w] > 0)
    if alpha.max() > 0.35:
        Y, X = np.mgrid[ya:yb, x0w:x1w].astype(np.float64) + 0.5
        g, rms = _star_fit(alpha, X, Y)
        r2 = lambda q: round(float(q), 2)
        sp["glint"] = {"kind": "star", "dx": r2(g["x"] - xb), "dy": r2(g["y"] - yc), "a": r2(g["a"]), "c": _hex(crgb),
                       "left": r2(g["left"]), "right": r2(g["right"]), "up": r2(g["up"]), "down": r2(g["down"]),
                       "p": r2(g["p"]), "core": r2(g["core"]), "rms": round(rms, 3),
                       "note": "s = ((|dx|/Länge)^p + (|dy|/Länge)^p)^(1/p); Deckung = a * clamp((1 - s) / (1 - core), 0, 1)"}
    return sp


def bar_parts(sp, value=None):
    """Die drei Teile eines Balkens allein aus der Spez, je RGBA 0..255 in voller Grösse:
    Schiene, Füllung (bis zur Grenze, weiches Ende) und Glanz (oder None). So baut der Nachbau funktionale Ebenen."""
    w, h = sp["size"]
    c = sp["capsule"]
    x0, x1, yc, R = c["x0"], c["x1"], c["yc"], c["radius"]
    val = sp["value"] if value is None else value
    xb = x0 + val * (x1 - x0)
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    x, y = x + 0.5, y + 0.5
    # Schiene
    v, sin, rho = _capsule(w, h, x0, x1, yc, R)
    tr = _across([{"v": p["v"], "f": _rgb(p["c"])} for p in sp["track"]["across"]], v, sin)
    track = np.concatenate([tr, (np.clip(R - rho + 0.5, 0, 1) * 255.0)[..., None]], -1)
    # Füllung: gleiche Kapsel, rechts an der Grenze weich abgeschnitten, Farbe = Verlauf über ihre Länge
    fa = _across([{"v": p["v"], "f": p["f"] + [p["a"]]} for p in sp["fill"]["across"]], v, sin)
    n = max(2, int(math.ceil(xb)))
    grad = _gradient_at(sp["fill"]["columns"], n)
    gx = np.stack([np.interp(np.arange(w) + 0.5, np.arange(n) + 0.5, grad[:, k]) for k in range(3)], 1)
    vmax = max(abs(p["v"]) for p in sp["fill"]["across"])
    cut = np.clip((xb - x) / sp["fill"]["end_softness"] + 0.5, 0, 1) * np.where(vmax > 1.05, v <= vmax, np.clip(R - rho + 0.5, 0, 1))
    fill = np.concatenate([fa[..., :3] * gx[None], (fa[..., 3] * cut * 255.0)[..., None]], -1)
    g = sp.get("glint")
    glint = None
    if g and g["kind"] == "comet":
        dx, dy = x - xb - g["dx"], y - yc - g["dy"]
        a = g["a"] * np.exp(-0.5 * (dx / np.where(dx < 0, g["left"], g["right"])) ** 2) * np.exp(-0.5 * (dy / np.where(dy < 0, g["up"], g["down"])) ** 2)
        a = a * (x >= x0)
        glint = np.concatenate([np.broadcast_to(np.array(_rgb(g["c"]), float), (h, w, 3)), (a * 255.0)[..., None]], -1)
    elif g and g["kind"] == "star":
        a = _star(x, y, {**g, "x": xb + g["dx"], "y": yc + g["dy"]}) * (x >= x0)
        glint = np.concatenate([np.broadcast_to(np.array(_rgb(g["c"]), float), (h, w, 3)), (a * 255.0)[..., None]], -1)
    elif g and g["kind"] == "bead":
        bw, bh, br = g["width"], g["height"], g["radius"]
        cx, cy = xb + g["dx"], yc + g["dy"]
        qx, qy = np.abs(x - cx) - (bw / 2 - br), np.abs(y - cy) - (bh / 2 - br)
        d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - br
        col = _lin(np.clip(y[:, 0] - (cy - bh / 2), 0, bh), [r["y"] + 0.5 for r in g["rows"]], [_rgb(r["c"]) for r in g["rows"]])
        glint = np.concatenate([np.broadcast_to(col[:, None], (h, w, 3)), (np.clip(0.5 - d, 0, 1) * 255.0)[..., None]], -1)
    return track, fill, glint


def bar_draw(sp, value=None):
    """Balken allein aus der Spez: RGBA 0..255, ausserhalb der Kapsel durchsichtig (bis auf den Schein)."""
    track, fill, glint = bar_parts(sp, value)
    out = L._over(fill, track)
    if glint is not None:
        out = L._over(glint, out)
    return np.clip(out, 0, 255)


def bar_region(sp):
    """Maske der Pixel, die zum Balken gehören (Kapsel + 1 px): nur dort wird der Balken gemessen."""
    w, h = sp["size"]
    c = sp["capsule"]
    _, _, rho = _capsule(w, h, c["x0"], c["x1"], c["yc"], c["radius"])
    return rho <= c["radius"] + 1.0


# ---------------------------------------------------------------- Tafel: Rechteck mit schrägen Ecken, Rahmen, Fläche

PLATE_OUT, PLATE_IN = 8, 12                 # Rahmenprofil: so weit nach aussen (Schein) und innen (Kante, Glanzlinie) in px
PLATE_SIDES = ("top", "right", "bottom", "left")


def _plate_dist(X, Y, box, ch):
    """Abstand zu den vier Seiten und den vier Eckschrägen (innen positiv): Feld (8, ...)."""
    x0, y0, x1, y1 = box
    dl, dr, dt, db = X - x0, x1 - X, Y - y0, y1 - Y
    q = math.sqrt(0.5)
    big = np.full_like(dl, 1e6)
    return np.stack([dt, dr, db, dl,
                     (dl + dt - ch[0]) * q if ch[0] > 0 else big, (dr + dt - ch[1]) * q if ch[1] > 0 else big,
                     (dr + db - ch[2]) * q if ch[2] > 0 else big, (dl + db - ch[3]) * q if ch[3] > 0 else big])


def _plate_fit(P, X, Y, box, ch):
    """Grösse der vier Eckschrägen: so, dass Pixel gleichen Abstands zur selben Seite möglichst gleich aussehen
    (kleinste Streuung je Seite und Abstands-Stufe). P = Farben (N, 4), X, Y = Pixelmitten. Die Lage der Kanten
    lässt sich so nicht bestimmen (jede Verschiebung streut gleich), sie kommt aus dem Rahmenprofil."""
    nb = PLATE_OUT + PLATE_IN + 1

    def cost(ch):
        D = _plate_dist(X, Y, box, ch)
        side = np.argmin(D, 0)
        d = D[side, np.arange(len(X))]
        key = np.minimum(side, 4) * nb + np.clip(np.floor(d).astype(int) + PLATE_OUT, 0, nb - 1)
        n = np.bincount(key, minlength=5 * nb).astype(float)
        tot = 0.0
        for c in range(P.shape[1]):
            s1 = np.bincount(key, P[:, c], 5 * nb)
            tot += float((P[:, c] ** 2).sum() - (s1 * s1 / np.maximum(n, 1)).sum())
        return tot

    ch = list(ch)
    best = cost(ch)
    for rnd in range(2):
        for i in range(4):
            base = ch[i]
            cand = np.arange(0.0, 49.0, 2.0) if rnd == 0 else np.arange(max(0.0, base - 2), base + 2.01, 0.5)
            for v in cand:
                q = list(ch)
                q[i] = float(v)
                c = cost(q)
                if c < best * (1 - 3e-4 if rnd == 0 else 1.0):
                    best, ch = c, q
    return ch


def _plate_profiles(pm, sm, box, ch, centers, X, Y):
    """Rahmenprofil je Seite über den Abstand zur Kante (Median der sichtbaren Pixel, Ecken ausgenommen)."""
    D = _plate_dist(X, Y, box, ch)
    side = np.argmin(D, 0)
    d = np.take_along_axis(D, side[None], 0)[0]
    corner = np.sort(D[:4], 0)[1] < 14 + max(ch)                  # zweitnächste Seite nah: Eckbereich
    prof = np.full((4, len(centers), 4), np.nan)
    for sdx in range(4):
        base = sm & (side == sdx) & ~corner
        for k, c in enumerate(centers):
            mk = base & (d >= c - 0.5) & (d < c + 0.5)
            if mk.sum() >= 6:
                prof[sdx, k] = np.median(pm[mk], 0)
    return prof, d


def _edge_offset(prof, centers):
    """Wo die Kante im Profil liegt (Abstand in px), None ohne Messung: der stärkste Farbsprung, und von dort
    bis 3 px nach aussen der äusserste Sprung, der noch mindestens 40 % so stark ist (dunkle Aussenlinie)."""
    ok = np.isfinite(prof[:, 0])
    if ok.sum() < 4:
        return None
    g = np.abs(np.diff(prof[:, :3], axis=0)).max(1)
    ga = np.abs(np.diff(prof[:, 3]))
    g = np.maximum(g, np.where(ga >= 120, ga, 0.0))                # harte Deckungskante zählt, weicher Schein nicht
    g[~(ok[1:] & ok[:-1])] = 0.0
    if g.max() < 12:
        return None
    k = int(np.argmax(g))
    for j in range(max(0, k - 3), k):
        if g[j] >= 0.4 * g[k]:
            k = j
            break
    return float(centers[k] + 0.5)


def _field_fit(T, ok):
    """Fläche als Zeilenfarbe + Spaltenabweichung (nur gemessene Pixel, Zeilen/Spalten mit zu wenig Messung werden
    vom Nachbarn übernommen, leicht geglättet): rows (h, 3), cols (w, 3)."""
    A = np.where(ok[..., None], T, np.nan)
    nr, nc = ok.sum(1), ok.sum(0)
    sm = lambda v: cv2.GaussianBlur(v.astype(np.float32)[None], (0, 0), 2.0, borderType=cv2.BORDER_REPLICATE)[0].astype(float)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cols = np.zeros((T.shape[1], 3))
        for _ in range(3):
            rows = np.nanmedian(A - cols[None], 1)
            rows[nr < 8] = np.nan
            rows = sm(L._fill_nan(rows)) if np.isfinite(rows).any() else np.zeros_like(rows)
            cols = np.nanmedian(A - rows[:, None], 0)
            cols[nc < 8] = np.nan
            cols = sm(L._fill_nan(cols)) if np.isfinite(cols).any() else np.zeros_like(cols)
    return rows, cols


def plate_spec(tex, seen=None, geom=None):
    """Tafel (Fenster, Karte, Feld): Rechteck mit Eckschrägen, Rahmenprofil je Seite über den Abstand zur Kante
    (aussen Schein, Kante, Glanzlinie), Fläche als Zeilenverlauf + Spaltenabweichung. Gemessen wird nur, was sichtbar ist."""
    T = np.asarray(tex, np.float64)
    h, w = T.shape[:2]
    sm = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    Y, X = np.mgrid[0:h, 0:w].astype(np.float64) + 0.5
    pm = np.concatenate([T[..., :3] * T[..., 3:4] / 255.0, T[..., 3:4]], -1)
    box = [8.0, 8.0, w - 8.0, h - 8.0] if geom is None else list(geom["box"])
    ch = [0.0] * 4 if geom is None else list(geom["chamfer"])
    if geom is None:
        wide = np.arange(-7.5, 20.0, 1.0)
        prof, _ = _plate_profiles(pm, sm, box, ch, wide, X, Y)
        off = [_edge_offset(prof[i], wide) for i in range(4)]         # oben, rechts, unten, links
        off = [o if o is not None else (off[(i + 2) % 4] or 0.0) for i, o in enumerate(off)]
        box = [box[0] + off[3], box[1] + off[0], box[2] - off[1], box[3] - off[2]]
        near = np.minimum(np.minimum(X - box[0], box[2] - X), np.minimum(Y - box[1], box[3] - Y)) < PLATE_IN
        idx = np.where((sm & near).ravel())[0]
        if len(idx) < 200:
            raise ValueError("Rand kaum sichtbar")
        if len(idx) > 40000:
            idx = idx[np.random.default_rng(0).choice(len(idx), 40000, replace=False)]
        ch = _plate_fit(pm.reshape(-1, 4)[idx], X.ravel()[idx], Y.ravel()[idx], box, ch)
    centers = np.arange(-PLATE_OUT + 0.5, PLATE_IN, 1.0)
    prof, d = _plate_profiles(pm, sm, box, ch, centers, X, Y)
    measured = [bool(np.isfinite(prof[i, :, 0]).sum() >= 8) for i in range(4)]
    inner = sm & (d >= PLATE_IN)
    area = max(float((d >= PLATE_IN).sum()), 1.0)
    estimated = bool(inner.sum() < 30)
    flat = np.median(T[..., :3][(d >= PLATE_IN) if estimated else inner], 0) if area > 1 else np.array([0.0, 0.0, 0.0])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mean = np.nanmean(prof, 0) if np.isfinite(prof).any() else np.zeros((len(centers), 4))
    mean = L._fill_nan(mean) if np.isfinite(mean).any() else np.tile([*flat, 255.0], (len(centers), 1))
    for sdx in range(4):
        ok = np.isfinite(prof[sdx, :, 0])
        last = int(np.where(ok)[0][-1]) if ok.any() else -1
        prof[sdx][~ok] = mean[~ok]
        if 0 <= last < len(centers) - 1 and np.isfinite(prof[:, last + 1:, 0]).sum() == 0:
            prof[sdx, last + 1:] = [*flat, 255.0]                  # weiter innen hat keine Seite gemessen: dort beginnt die Fläche
    # Helligkeit entlang jeder Seite (Rahmen mit Verlauf): Faktor gegenüber dem Profil, in 8-px-Stufen
    D = _plate_dist(X, Y, box, ch)
    side = np.argmin(D, 0)
    lum_p = prof[..., :3].sum(-1)                                  # (4, n)
    along = {}
    for sdx, name in enumerate(PLATE_SIDES):
        u = X if sdx in (0, 2) else Y
        length = (box[2] - box[0]) if sdx in (0, 2) else (box[3] - box[1])
        u0 = box[0] if sdx in (0, 2) else box[1]
        mk = sm & (side == sdx) & (d >= 0) & (d < 8)
        if mk.sum() < 40 or not measured[sdx]:
            along[name] = [{"u": 0.0, "k": 1.0}, {"u": 1.0, "k": 1.0}]
            continue
        ref = np.interp(d[mk], centers, lum_p[sdx])
        val = pm[..., :3].sum(-1)[mk]
        ub = np.clip(((u[mk] - u0) / 8.0).astype(int), 0, int(length // 8))
        nbin = int(length // 8) + 1
        num, den = np.bincount(ub, val * ref, nbin), np.bincount(ub, ref * ref, nbin)
        cnt = np.bincount(ub, minlength=nbin)
        k = np.where(cnt >= 12, num / np.maximum(den, 1e-6), np.nan)
        if not np.isfinite(k).any():
            along[name] = [{"u": 0.0, "k": 1.0}, {"u": 1.0, "k": 1.0}]
            continue
        k = np.clip(L._fill_nan(k[:, None])[:, 0], 0.3, 3.0)
        k = cv2.GaussianBlur(k[None].astype(np.float32), (0, 0), 1.5, borderType=cv2.BORDER_REPLICATE)[0].astype(float)
        pos = (np.arange(nbin) * 8.0 + 4.0) / max(length, 1.0)
        along[name] = [{"u": round(float(pos[i]), 3), "k": round(float(k[i]), 3)} for i in _kp(pos, k, 0.04, 8)]
    if inner.sum() >= 0.3 * area or inner.sum() >= 2500:
        rows, cols = _field_fit(T[..., :3], inner)
    else:                                                         # Fläche kaum sichtbar (Bild liegt darüber): eine Farbe
        rows, cols = np.tile(flat, (h, 1)), np.zeros((w, 3))
    r2 = lambda q: round(float(q), 2)
    sides = {}
    for sdx, name in enumerate(PLATE_SIDES):
        keep = _kp(centers, prof[sdx], 3.0, 14)
        sides[name] = [{"d": r2(centers[i]), "c": _hex(prof[sdx, i, :3] / max(prof[sdx, i, 3] / 255.0, 1e-3)),
                        "a": round(float(prof[sdx, i, 3] / 255.0), 3)} for i in keep]
    yk = _kp(np.arange(h, dtype=float), rows, 3.0, 16)
    xk = _kp(np.arange(w, dtype=float), cols, 3.0, 16)
    return {"kind": "plate", "size": [w, h], "box": [r2(v) for v in box],
            "chamfer": {k: r2(v) for k, v in zip(("tl", "tr", "br", "bl"), ch)},
            "sides_measured": {n: m_ for n, m_ in zip(PLATE_SIDES, measured)},
            "border": {"note": "d = Abstand zur Kante in px, innen positiv; aussen (d < 0) Schein. An den Ecken gehen die "
                               "Seitenprofile weich ineinander über, Eckschrägen nehmen das Mittel der Seiten.",
                       "inner_from": PLATE_IN, "sides": sides,
                       "along_note": "k = Helligkeitsfaktor entlang der Seite (u = 0 links bzw. oben, 1 rechts bzw. unten)",
                       "along": along},
            "interior": {"note": "Farbe = Zeilenfarbe + Spaltenabweichung", "measured": round(float(inner.sum() / area), 3),
                         **({"estimated": "Fläche ganz verdeckt: Farbe aus der aufgefüllten Vorlage geschätzt"} if estimated else {}),
                         "rows": [{"y": int(i), "c": _hex(rows[i])} for i in yk],
                         "columns": [{"x": int(i), "dc": [round(float(v), 1) for v in cols[i]]} for i in xk]}}


def plate_draw(sp):
    """Tafel allein aus der Spez: RGBA 0..255."""
    w, h = sp["size"]
    Y, X = np.mgrid[0:h, 0:w].astype(np.float64) + 0.5
    c = sp["chamfer"]
    D = _plate_dist(X, Y, sp["box"], [c["tl"], c["tr"], c["br"], c["bl"]])
    dmin = D.min(0)
    wgt = np.exp(-(D - dmin[None]) / 1.5)                          # Seiten nach Nähe mischen (weiche Ecken)
    wgt[4:] *= (D[4:] < 1e5)
    ws = np.concatenate([wgt[:4], wgt[4:].sum(0, keepdims=True)], 0)
    ws /= ws.sum(0, keepdims=True)
    profs = []
    for name in PLATE_SIDES:
        k = sp["border"]["sides"][name]
        pos = [p["d"] for p in k]
        val = np.array([[*(np.array(_rgb(p["c"]), float) * p["a"]), p["a"] * 255.0] for p in k])
        pr = np.stack([np.interp(dmin, pos, val[:, j]) for j in range(4)], -1)
        al = sp["border"].get("along", {}).get(name)
        if al:
            i = PLATE_SIDES.index(name)
            u = (X - sp["box"][0]) / max(sp["box"][2] - sp["box"][0], 1.0) if i in (0, 2) else (Y - sp["box"][1]) / max(sp["box"][3] - sp["box"][1], 1.0)
            gain = np.interp(u, [q["u"] for q in al], [q["k"] for q in al])
            gain = 1.0 + (gain - 1.0) * np.clip(dmin + 1.0, 0, 1)          # der Schein aussen bleibt
            pr = np.concatenate([np.clip(pr[..., :3] * gain[..., None], 0, pr[..., 3:4]), pr[..., 3:4]], -1)
        profs.append(pr)
    profs.append(np.mean(profs, 0))
    pm = sum(ws[i][..., None] * profs[i] for i in range(5))
    a = pm[..., 3:4] / 255.0
    edge = np.concatenate([pm[..., :3] / np.maximum(a, 1e-3), pm[..., 3:4]], -1)
    it = sp["interior"]
    rows = _lin(np.arange(h, dtype=float), [r["y"] for r in it["rows"]], [_rgb(r["c"]) for r in it["rows"]])
    cols = _lin(np.arange(w, dtype=float), [r["x"] for r in it["columns"]], [r["dc"] for r in it["columns"]])
    inner = np.concatenate([np.clip(rows[:, None] + cols[None], 0, 255), np.full((h, w, 1), 255.0)], -1)
    n = sp["border"]["inner_from"]
    t = np.clip((dmin - (n - 3.0)) / 3.0, 0, 1)[..., None]
    return np.clip(edge * (1 - t) + inner * t, 0, 255)


def plate_region(sp):
    w, h = sp["size"]
    Y, X = np.mgrid[0:h, 0:w].astype(np.float64) + 0.5
    c = sp["chamfer"]
    return _plate_dist(X, Y, sp["box"], [c["tl"], c["tr"], c["br"], c["bl"]]).min(0) >= -PLATE_OUT


# ---------------------------------------------------------------- Farbfeld: was Verlauf und Rahmen nicht erklären

def _inside(sp):
    """Abstand zur Form nach innen (px), für Viereck und Tafel."""
    w, h = sp["size"]
    if sp["kind"] == "plate":
        Y, X = np.mgrid[0:h, 0:w].astype(np.float64) + 0.5
        c = sp["chamfer"]
        return _plate_dist(X, Y, sp["box"], [c["tl"], c["tr"], c["br"], c["bl"]]).min(0)
    q = {s_: (sp["edges"][s_]["at"], sp["edges"][s_]["slope"]) for s_ in L.SIDES}
    return L._nearest(L.side_distances(q, w, h))[0]


def _shade_at(sh, w, h):
    """Farbfeld aus seinen Stützpunkten (Raster im Abstand step, linear dazwischen): (h, w, 3) Abweichung in Farbstufen."""
    g = np.array(sh["delta"], float)
    st = sh["step"]
    gx, gy = (np.arange(g.shape[1]) + 0.5) * st, (np.arange(g.shape[0]) + 0.5) * st
    rows = np.stack([np.stack([np.interp(np.arange(w) + 0.5, gx, g[j, :, c]) for c in range(3)], -1) for j in range(g.shape[0])])
    out = np.empty((h, w, 3))
    for c in range(3):
        for i in range(0, w):
            out[:, i, c] = np.interp(np.arange(h) + 0.5, gy, rows[:, i, c])
    return out


def _shade_fit(sp, tex, seen):
    """Grobes Farbfeld über der Fläche (Wolken, schräge Verläufe, Aufhellungen): geglättete Abweichung der Vorlage von
    der bisherigen Zeichnung an Rasterpunkten. Höchstens 24 x 12 Punkte; None, wenn es nichts zu erklären gibt."""
    tex = np.asarray(tex, np.float64)
    h, w = tex.shape[:2]
    sm = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    base = draw(sp)
    ok = sm & (_inside(sp) > 3.0) & (tex[..., 3] > 250) & (base[..., 3] > 250)
    if ok.sum() < 200:
        return None
    step = int(max(10, math.ceil(w / 24), math.ceil(h / 12)))
    res = (tex[..., :3] - base[..., :3]) * ok[..., None]
    blur = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), step / 2.0)
    den = blur(ok.astype(np.float32))
    field = blur(res) / np.maximum(den, 1e-3)[..., None]
    field[den < 0.08] = 0.0
    ys = np.minimum(((np.arange(max(1, int(math.ceil(h / step)))) + 0.5) * step).astype(int), h - 1)
    xs = np.minimum(((np.arange(max(1, int(math.ceil(w / step)))) + 0.5) * step).astype(int), w - 1)
    delta = np.round(field[ys][:, xs]).astype(int)
    if np.abs(delta).max() < 5:
        return None
    return {"note": "Abweichung R,G,B in Farbstufen an Rasterpunkten ((i + 0.5) * step), linear dazwischen, nur innerhalb der Form",
            "step": step, "delta": delta.tolist()}


# ---------------------------------------------------------------- Symbol auf der Fläche (X, Plus): Umriss als Vieleck

SYM_UP = 4                                   # Umriss wird in 4-facher Auflösung gesucht und gezeichnet (Bruchteile von px)


def _polys(mask_up, max_pts=24):
    """Umrisse einer Maske (in SYM_UP-facher Auflösung) als Vielecke in px der Vorlage, je höchstens max_pts Ecken."""
    cs, _ = cv2.findContours(mask_up.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in sorted(cs, key=cv2.contourArea, reverse=True)[:4]:
        if cv2.contourArea(c) < 6 * SYM_UP * SYM_UP:
            continue
        eps = 1.2
        ap = cv2.approxPolyDP(c, eps, True)
        while len(ap) > max_pts:
            eps *= 1.3
            ap = cv2.approxPolyDP(c, eps, True)
        out.append([[round(float(x) / SYM_UP, 2), round(float(y) / SYM_UP, 2)] for x, y in ap[:, 0]])
    return out


def _symbol_fit(sp, tex, seen):
    """Symbol, das auf der Fläche liegt (deutlich andere Farbe, mittig, zusammenhängend): (Spez, Maske) oder None.
    Zwei Töne: dunkler Rand und helle Füllung, je als Vieleck mit Farbe. Nur für eigene Grafik gedacht."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    sm = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    inner = sm & (_inside(sp) > 4.0) & (tex[..., 3] > 250)
    if inner.sum() < 150:
        return None
    lum = tex[..., :3].mean(-1)
    med = float(np.median(lum[inner]))
    top = float(np.percentile(lum[inner], 98))
    if top - med < 60:
        return None
    thr = (med + top) / 2
    # heller Kern: deutlich heller als die Fläche, zusammenhängend, mittig
    n, lab, stats, cent = cv2.connectedComponentsWithStats((inner & (lum > thr)).astype(np.uint8), connectivity=8)
    best = None
    for k in range(1, n):
        frac = stats[k, cv2.CC_STAT_AREA] / float(inner.sum())
        cx, cy = cent[k]
        if 0.03 <= frac <= 0.45 and abs(cx - w / 2) < w * 0.2 and abs(cy - h / 2) < h * 0.25 and (best is None or frac > best[1]):
            best = (k, frac)
    if best is None:
        return None
    light = lab == best[0]
    # dunkler Rand: bis 4 px um den Kern, klar dunkler als die Fläche
    ring = (cv2.dilate(light.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0) & ~light & inner & (lum < med - 25)
    mask = cv2.morphologyEx((light | ring).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
    tones = ([(mask, np.median(tex[..., :3][ring], 0))] if ring.sum() >= 0.15 * light.sum() else []) + [(light, np.median(tex[..., :3][light], 0))]
    layers = []
    for m, col in tones:
        soft = cv2.resize(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.6), None, fx=SYM_UP, fy=SYM_UP, interpolation=cv2.INTER_CUBIC)
        pl = _polys(soft > 0.5)
        if pl:
            layers.append({"c": _hex(col), "polygons": pl})
    if not layers:
        return None
    return {"note": "Vielecke in px der Komponente, in dieser Reihenfolge übereinander gefüllt (Rand, dann Füllung)", "layers": layers}, mask


def _symbol_draw(img, sym):
    h, w = img.shape[:2]
    out = img.copy()
    for ly in sym["layers"]:
        m = np.zeros((h * SYM_UP, w * SYM_UP), np.uint8)
        for pl in ly["polygons"]:
            cv2.fillPoly(m, [np.round(np.array(pl) * SYM_UP).astype(np.int32)], 255)
        a = cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).astype(np.float64)[..., None] / 255.0
        out[..., :3] = out[..., :3] * (1 - a) + np.array(_rgb(ly["c"]), float) * a
        out[..., 3:4] = np.maximum(out[..., 3:4], a * 255.0)
    return out


# ---------------------------------------------------------------- gemeinsam

def _finish(fn, tex, seen, symbols):
    """Eine Form messen, dann Symbol (falls erlaubt) abtrennen und das Farbfeld nur behalten, wenn es die Treue hebt."""
    sp = fn(tex, seen)
    if symbols:
        found = _symbol_fit(sp, tex, seen)
        if found:
            keep = (np.ones(tex.shape[:2], bool) if seen is None else np.asarray(seen, bool)) & ~(cv2.dilate(found[1].astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
            try:
                sp2 = fn(tex, keep)                                # Fläche ohne das Symbol neu messen
                again = _symbol_fit(sp2, tex, seen) or found
                sp2["symbol"] = again[0]
                sp1 = dict(sp, symbol=found[0])
                sp = max((sp1, sp2), key=lambda q: check(q, tex, seen)[0]["soft"])
            except Exception:
                sp = dict(sp, symbol=found[0])
    score = check(sp, tex, seen)[0]["soft"]
    sh = _shade_fit(sp, tex, seen)
    if sh:
        sp2 = dict(sp, shade=sh)
        score2 = check(sp2, tex, seen)[0]["soft"]
        if score2 > score + 0.003:
            sp, score = sp2, score2
    return score, sp


def measure(tex, seen=None, kind="panel", symbols=False):
    """Spez einer Textur: Balken mit runden Enden (kind "bar"), sonst Viereck mit Schrägen (mit oder ohne Füllgrenze)
    oder Tafel mit Eckschrägen, je nachdem, welche Beschreibung die Vorlage beim Nachzeichnen besser trifft.
    symbols=True (nur eigene Grafik): ein Symbol auf der Fläche wird als Vieleck beschrieben."""
    if kind == "bar":
        sp = bar_spec(tex, seen)
        if sp is not None:
            return sp
    tex = np.asarray(tex, np.float32)
    big = tex.shape[0] * tex.shape[1] > 200000 or (seen is not None and np.asarray(seen).mean() < 0.5)
    cands, errs = [], []
    for fn in ((plate_spec,) if big else (lambda t, s: quad_spec(L.fit(t, s)), lambda t, s: quad_spec(L.fit(t, s, boundary=False)), plate_spec)):
        try:
            cands.append(_finish(fn, tex, seen, symbols and not big))
        except Exception as e:                                   # diese Form passt nicht
            errs.append(f"{type(e).__name__}: {e}")
    if not cands:
        raise ValueError("; ".join(errs)[:160])
    return max(cands, key=lambda c: c[0])[1]


def draw(sp, value=None):
    """RGBA 0..255 allein aus der Spez."""
    if sp["kind"] == "bar":
        return bar_draw(sp, value)
    img = plate_draw(sp) if sp["kind"] == "plate" else L.composite(quad_model(sp), value)
    sh = sp.get("shade")
    if sh:
        w, h = sp["size"]
        k = np.clip((_inside(sp) - 2.0) / 2.0, 0, 1)[..., None]
        img = np.concatenate([np.clip(img[..., :3] + _shade_at(sh, w, h) * k, 0, 255), img[..., 3:4]], -1)
    if sp.get("symbol"):
        img = _symbol_draw(img, sp["symbol"])
    return img


def region(sp):
    """Wo die Spez etwas aussagt: beim Balken die Kapsel, beim Viereck Form + Schein (8 px)."""
    if sp["kind"] == "bar":
        return bar_region(sp)
    if sp["kind"] == "plate":
        return plate_region(sp)
    w, h = sp["size"]
    q = {s: (sp["edges"][s]["at"], sp["edges"][s]["slope"]) for s in L.SIDES}
    dmin, _ = L._nearest(L.side_distances(q, w, h))
    return dmin >= -8.0


def check(sp, tex, seen=None):
    """Gegenprobe: aus der Spez zeichnen und im Bereich der Komponente gegen die Textur messen."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    seen = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    img = draw(sp)
    if sp["kind"] == "bar":                                     # durchsichtige Stellen: dahinter liegt die Fläche der Vorlage
        a = img[..., 3:4] / 255.0
        img = np.concatenate([img[..., :3] * a + tex[..., :3] * (1 - a), np.full((h, w, 1), 255.0)], -1)
    if not seen.all():                                          # 2 px Abstand zu verdeckten Stellen (Reste der Nachbarn)
        seen = cv2.erode(seen.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    m = seen & region(sp)
    strict, de = L.compare(img, tex, m, margin=0)
    soft, _ = L.compare(img, tex, m, soft=1.0, margin=0)
    return {"strict": round(strict["fidelity"], 4), "soft": round(max(soft["fidelity"], strict["fidelity"]), 4),
            "mean_de": round(strict["mean_de"], 2), "pixels": strict["pixels"]}, img, de
