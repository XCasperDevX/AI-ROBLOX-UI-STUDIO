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
        cols = np.where(stick.any(0))[0]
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


def bar_spec(tex, seen=None):
    """Reine Zahlen eines Balkens mit runden Enden: Kapsel (Lage, Radius), Querprofil von Schiene und Füllung,
    Farbverlauf der Füllung, Wert, Glanzpunkt als Formel. Nichts ausserhalb des Balkens (kein Hintergrund)."""
    m = L.fit_bar(tex, seen)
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


def bar_draw(sp, value=None):
    """Balken allein aus der Spez: RGBA 0..255, ausserhalb der Kapsel durchsichtig (bis auf den Schein)."""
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
    out = np.concatenate([tr, (np.clip(R - rho + 0.5, 0, 1) * 255.0)[..., None]], -1)
    # Füllung: gleiche Kapsel, rechts an der Grenze weich abgeschnitten, Farbe = Verlauf über ihre Länge
    fa = _across([{"v": p["v"], "f": p["f"] + [p["a"]]} for p in sp["fill"]["across"]], v, sin)
    n = max(2, int(math.ceil(xb)))
    grad = _gradient_at(sp["fill"]["columns"], n)
    gx = np.stack([np.interp(np.arange(w) + 0.5, np.arange(n) + 0.5, grad[:, k]) for k in range(3)], 1)
    vmax = max(abs(p["v"]) for p in sp["fill"]["across"])
    cut = np.clip((xb - x) / sp["fill"]["end_softness"] + 0.5, 0, 1) * (v <= vmax)
    out = L._over(np.concatenate([fa[..., :3] * gx[None], (fa[..., 3] * cut * 255.0)[..., None]], -1), out)
    g = sp.get("glint")
    if g and g["kind"] == "comet":
        dx, dy = x - xb - g["dx"], y - yc - g["dy"]
        a = g["a"] * np.exp(-0.5 * (dx / np.where(dx < 0, g["left"], g["right"])) ** 2) * np.exp(-0.5 * (dy / np.where(dy < 0, g["up"], g["down"])) ** 2)
        a = a * (x >= x0)
        out = L._over(np.concatenate([np.broadcast_to(np.array(_rgb(g["c"]), float), (h, w, 3)), (a * 255.0)[..., None]], -1), out)
    elif g and g["kind"] == "bead":
        bw, bh, br = g["width"], g["height"], g["radius"]
        cx, cy = xb + g["dx"], yc + g["dy"]
        qx, qy = np.abs(x - cx) - (bw / 2 - br), np.abs(y - cy) - (bh / 2 - br)
        d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - br
        col = _lin(np.clip(y[:, 0] - (cy - bh / 2), 0, bh), [r["y"] + 0.5 for r in g["rows"]], [_rgb(r["c"]) for r in g["rows"]])
        out = L._over(np.concatenate([np.broadcast_to(col[:, None], (h, w, 3)), (np.clip(0.5 - d, 0, 1) * 255.0)[..., None]], -1), out)
    return np.clip(out, 0, 255)


def bar_region(sp):
    """Maske der Pixel, die zum Balken gehören (Kapsel + 1 px): nur dort wird der Balken gemessen."""
    w, h = sp["size"]
    c = sp["capsule"]
    _, _, rho = _capsule(w, h, c["x0"], c["x1"], c["yc"], c["radius"])
    return rho <= c["radius"] + 1.0


# ---------------------------------------------------------------- gemeinsam

def measure(tex, seen=None, kind="panel"):
    """Spez einer Textur: Balken mit runden Enden (kind "bar") oder Viereck."""
    if kind == "bar":
        sp = bar_spec(tex, seen)
        if sp is not None:
            return sp
    return quad_spec(L.fit(tex, seen))


def draw(sp, value=None):
    """RGBA 0..255 allein aus der Spez."""
    if sp["kind"] == "bar":
        return bar_draw(sp, value)
    model = quad_model(sp)
    return L.composite(model, value)


def region(sp):
    """Wo die Spez etwas aussagt: beim Balken die Kapsel, beim Viereck Form + Schein (8 px)."""
    if sp["kind"] == "bar":
        return bar_region(sp)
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
