"""Funktionale Ebenen: einen Baustein per Code nachbauen statt als flaches Bild ablegen.

Ein flaches Bild eines Balkens sieht richtig aus, lässt sich aber nicht füllen. Diese Stufe misst aus der
herausgelösten Textur ein Modell mit einzelnen, steuerbaren Ebenen und zeichnet sie neu:

  Ground   Grundfläche in der Form des Bausteins (9-Slice, Helligkeitsverlauf senkrecht) + UIGradient (waagrecht)
  Fill     Füllung bis zur gemessenen Grenze (9-Slice, Breite = Wert) + UIGradient
  Dots     periodisches Muster (Punktraster) als kleine Kachel + UIGradient für Farbe und Deckung
  Frame    Rahmen, Aussenlinie und Schein aus dem Randprofil je Seite (9-Slice)

Fortschrittsbalken mit runden Enden (fit_bar) bekommen stattdessen Track (Schiene, 9-Slice), Fill (Breite = Wert,
UIGradient), Glint (Glanzpunkt, wandert mit dem Wert), dazu fest Cap (Glanz am linken Ende) und Back (Rest der
Fläche hinter dem Balken).

Alles wird gemessen, nichts geraten: Kanten als Geraden, Randprofil als Funktion des Abstands zur Kante,
Flächen als Produkt Spaltenfarbe x Zeilenhelligkeit, Muster über die Autokorrelation des Rests.
Die neu gezeichnete Fassung wird wie jede andere Textur gegen das Original gemessen.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .imageops import delta_e, srgb_to_lab

D_OUT, D_IN, D_STEP = 10.0, 7.0, 0.25      # Randprofil: Bereich aussen/innen und Raster in px
ENDS = True                                 # Enden des Rahmens (nie gestreckt) aus der Textur statt aus dem Profil
CORNER = 8.0                                # Profil nur aus Pixeln, die so weit von den anderen Seiten weg sind
SIDES = ("top", "bottom", "left", "right")


# ---------------------------------------------------------------- Geometrie

def _subpix(v):
    i = int(np.argmax(v))
    if 0 < i < len(v) - 1:
        d = v[i - 1] - 2 * v[i] + v[i + 1]
        if d:
            return i + 0.5 * (v[i - 1] - v[i + 1]) / d, float(v[i])
    return float(i), float(v[i])


def _line(t, p, wgt):
    """Robuste Gerade p = a + k*t (gewichtete Ausgleichsgerade, Ausreisser in drei Runden verworfen)."""
    t, p, wgt = np.asarray(t, float), np.asarray(p, float), np.asarray(wgt, float)
    keep = wgt > 0.35 * np.percentile(wgt, 80)
    k = a = 0.0
    for _ in range(4):
        if keep.sum() < 4:
            break
        k, a = np.polyfit(t[keep], p[keep], 1, w=np.sqrt(wgt[keep]))
        r = np.abs(p - (a + k * t))
        keep = (wgt > 0.35 * np.percentile(wgt, 80)) & (r < max(0.75, 2.5 * np.median(r[keep])))
    if abs(k) < 0.004:                       # praktisch gerade: als gerade behandeln
        k, a = 0.0, float(np.median(p[keep])) if keep.any() else a
    return float(a), float(k)


def fit_quad(tex):
    """Vier Kanten des Bausteins als Geraden. left/right: x = a + k*y, top/bottom: y = a + k*x."""
    rgb, al = tex[..., :3].astype(np.float32), tex[..., 3].astype(np.float32) / 255.0
    h, w = al.shape
    lum = cv2.GaussianBlur(rgb.max(-1) * al, (0, 0), 0.7)
    gx = np.abs(cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3))
    rx, ry = min(30, w // 3), min(20, h // 3)
    cols = np.arange(w // 8, w - w // 8)
    tp = np.array([_subpix(gy[:ry, x]) for x in cols])
    bt = np.array([_subpix(gy[h - ry:, x]) for x in cols])
    top = _line(cols, tp[:, 0], tp[:, 1])
    bottom = _line(cols, bt[:, 0] + h - ry, bt[:, 1])
    y0, y1 = int(math.ceil(top[0] + top[1] * w / 2)) + 3, int(bottom[0] + bottom[1] * w / 2) - 3
    rows = np.arange(y0, y1)
    lf = np.array([_subpix(gx[y, :rx]) for y in rows])
    rt = np.array([_subpix(gx[y, w - rx:]) for y in rows])
    left = _line(rows, lf[:, 0], lf[:, 1])
    right = _line(rows, rt[:, 0] + w - rx, rt[:, 1])
    return {"top": top, "bottom": bottom, "left": left, "right": right, "size": [w, h]}


def side_distances(q, w, h, x=None, y=None):
    """Vorzeichen-Abstand jedes Pixels zu jeder Seite (innen positiv), an Pixelmitten."""
    if x is None:
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = {}
    a, k = q["left"];   d["left"] = (x - (a + k * y)) / math.hypot(1, k)
    a, k = q["right"];  d["right"] = ((a + k * y) - x) / math.hypot(1, k)
    a, k = q["top"];    d["top"] = (y - (a + k * x)) / math.hypot(1, k)
    a, k = q["bottom"]; d["bottom"] = ((a + k * x) - y) / math.hypot(1, k)
    return d


def _nearest(d):
    st = np.stack([d[s] for s in SIDES])
    return st.min(0), st.argmin(0)


def inner_box(q):
    """Umschliessendes Rechteck der Form (ganzzahlig, nach aussen gerundet): x0, y0, x1, y1."""
    w, h = q["size"]
    yt, yb = q["top"][0] + q["top"][1] * w / 2, q["bottom"][0] + q["bottom"][1] * w / 2
    xs = [q[s][0] + q[s][1] * y for s in ("left", "right") for y in (yt, yb)]
    return [int(math.floor(min(xs[:2]))), int(math.floor(yt)), int(math.ceil(max(xs[2:]))) + 1, int(math.ceil(yb)) + 1]


# ---------------------------------------------------------------- Flächen

def _sep_fit(rgb, mask, iters=4):
    """Fläche als Produkt g_c(x) * s_c(y) (robust über Mediane). Rückgabe g (w,3), s (h,3), s höchstens 1."""
    v = np.where(mask[..., None], rgb, np.nan).astype(np.float64)
    h, w = mask.shape
    s = np.ones((h, 3))
    g = np.full((w, 3), np.nan)
    with np.errstate(all="ignore"):
        for _ in range(iters):
            g = np.nanmedian(v / s[:, None, :], axis=0)
            s = np.nanmedian(v / np.maximum(g[None], 1e-3), axis=1)
            s = np.where(np.isfinite(s), s, np.nan)
    g, s = _fill_nan(g), _fill_nan(s, 1.0)
    m = np.maximum(s.max(0), 1e-3)
    return g * m, s / m


def _fill_nan(a, default=0.0):
    a = np.array(a, float)
    idx = np.arange(len(a))
    for c in range(a.shape[1]):
        ok = np.isfinite(a[:, c])
        a[:, c] = np.interp(idx, idx[ok], a[ok, c]) if ok.any() else default
    return a


def _smooth1(a, sigma):
    if sigma <= 0:
        return a
    return cv2.GaussianBlur(a.astype(np.float32)[None], (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)[0] if a.ndim == 1 else \
        np.stack([cv2.GaussianBlur(a[:, c].astype(np.float32)[None], (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)[0] for c in range(a.shape[1])], 1)


def find_boundary(rgb, ok, q):
    """Senkrechte (schräge) Grenze zwischen Füllung und Grund im Inneren: x = a + k*y, oder None."""
    h, w = ok.shape
    v = np.where(ok[..., None], rgb, np.nan)
    with np.errstate(all="ignore"):
        col = np.nanmedian(v, axis=0)
    good = np.isfinite(col).all(1)
    if good.sum() < 20:
        return None
    col = _fill_nan(col)
    sm = _smooth1(col, 1.5)
    step = np.zeros(w)
    step[4:-4] = np.sqrt(((sm[8:] - sm[:-8]) ** 2).sum(1))
    step[~good] = 0
    xs = np.where(good)[0]
    step[: xs[0] + 6] = 0
    step[xs[-1] - 5:] = 0
    x0 = int(np.argmax(step))
    if step[x0] < 40:                        # kein deutlicher Farbsprung: eine einzige Fläche
        return None
    lum = cv2.GaussianBlur(rgb.astype(np.float32).sum(-1), (0, 0), 1.0)
    gx = np.abs(cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3))
    rows, pos, wg = [], [], []
    lo, hi = max(0, x0 - 12), min(w, x0 + 13)
    for y in range(h):
        if ok[y, lo:hi].mean() < 0.9:
            continue
        p, sgt = _subpix(gx[y, lo:hi])
        rows.append(y); pos.append(p + lo); wg.append(sgt)
    if len(rows) < 6:
        return None
    return _line(rows, pos, wg)


# ---------------------------------------------------------------- Modell messen

def fit(tex, seen=None, boundary=True):
    """Misst das Ebenen-Modell eines viereckigen Bausteins (Balken, Knopf, Pille) aus seiner Textur (RGBA).
    boundary=False: keine Füllgrenze suchen (Knopf oder Feld ohne Wert, eine Fläche)."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    seen = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    rgb, al = tex[..., :3], tex[..., 3] / 255.0
    q = fit_quad(tex)
    d = side_distances(q, w, h)
    dmin, side = _nearest(d)
    inner = (dmin > 3.0) & seen & (al > 0.98)
    bnd = find_boundary(rgb, inner, q) if boundary else None
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    if bnd:
        db = (x - (bnd[0] + bnd[1] * y)) / math.hypot(1, bnd[1])     # > 0: Grund-Seite
    else:
        db = np.full((h, w), 99.0, np.float32)
    model = {"size": [w, h], "quad": q, "boundary": bnd, "box": inner_box(q)}
    regs = {}
    for name, m in _region_masks(d, db, seen & (al > 0.98), bool(bnd)).items():
        if m.sum() < 30:
            continue
        g, s = _sep_fit(rgb, m)
        regs[name] = _region_finish(g, s, m, d)
    model["regions"] = regs

    # Übergang an der Füllgrenze: Anteil Grund als Funktion des Abstands
    if bnd and "fill" in regs and "ground" in regs:
        F, G = _region_rgb(regs["fill"], w, h), _region_rgb(regs["ground"], w, h)
        near = (dmin > 3.0) & seen & (np.abs(db) <= 4.0)
        den = ((G - F) ** 2).sum(-1)
        e = ((rgb - F) * (G - F)).sum(-1) / np.maximum(den, 1e-3)
        model["edge"] = _profile(db[near], e[near][:, None], -4.0, 4.0)[..., 0].clip(0, 1)
        model["edge"] = np.maximum.accumulate(model["edge"])
    pat = fit_pattern(tex, seen, model)
    if pat:
        regs2, amp2 = refine_pattern_2d(tex, seen, model, pat)
        refine_with_pattern(tex, seen, model, pat)
        model["pattern"] = pat
        regs = model["regions"]
        # Stärke nur entlang x (Kachel + UIGradient) oder in zwei Richtungen (eigene Bild-Ebene)?
        okm = (dmin > 3.0) & seen & (al > 0.98)
        e1 = float((((apply_pattern(model, base_composite(model)[0]) - rgb) ** 2).sum(-1))[okm].mean())
        trial = dict(model, regions=regs2, pattern=dict(pat, mode="baked", amp2=amp2))
        e2 = float((((apply_pattern(trial, base_composite(trial)[0]) - rgb) ** 2).sum(-1))[okm].mean())
        pat["errors"] = [round(e1, 2), round(e2, 2)]
        if e2 < PAT_2D * e1 or pat.get("shear"):                 # geschertes Gitter lässt sich nicht kacheln
            model["regions"] = regs = regs2
            model["pattern"] = pat = trial["pattern"]
            pat["errors"] = [round(e1, 2), round(e2, 2)]
        if "edge" in model:
            F, G = _region_rgb(regs["fill"], w, h), _region_rgb(regs["ground"], w, h)
            F, G = apply_pattern(model, F), apply_pattern(model, G)
            near = (dmin > 3.0) & seen & (np.abs(db) <= 4.0)
            den = ((G - F) ** 2).sum(-1)
            e = ((rgb - F) * (G - F)).sum(-1) / np.maximum(den, 1e-3)
            model["edge"] = np.maximum.accumulate(_profile(db[near], e[near][:, None], -4.0, 4.0)[..., 0].clip(0, 1))
    model["frame"] = _fit_frame(tex, seen, model, d, dmin, side, db)
    if ENDS:
        model["ends"] = fit_ends(tex, seen, model)
    return model


def _region_masks(d, db, ok, has_boundary):
    """Pixel je Fläche. Oben und unten reicht die Fläche bis an die Kante (eigene Lichtlinie der Fläche),
    von den schrägen Seiten und der Füllgrenze hält sie 3 px Abstand."""
    core = ok & (d["left"] > 3.0) & (d["right"] > 3.0) & (d["top"] > 0.5) & (d["bottom"] > 0.5)
    if not has_boundary:
        return {"ground": core}
    return {"ground": core & (db > 4.5), "fill": core & (db < -4.5)}


def _region_finish(g, s, m, d):
    """Ausserhalb des gemessenen Bereichs konstant fortsetzen; nur das ruhige Innere glätten."""
    xs, ys = np.where(m.any(0))[0], np.where(m.any(1))[0]
    g[: xs[0]] = np.median(g[xs[0]: xs[0] + 6], axis=0)            # Randspalten sind unsicher: Median der ersten sechs
    g[xs[-1] + 1:] = np.median(g[max(xs[0], xs[-1] - 5): xs[-1] + 1], axis=0)
    s[: ys[0]] = s[ys[0]]; s[ys[-1] + 1:] = s[ys[-1]]
    w = d["top"].shape[1]
    calm = (np.minimum(d["top"], d["bottom"])[:, w // 2] > 4.0)[:, None]
    s = np.where(calm, _smooth1(s, 2.0), s)
    g = _smooth1(g, 1.0)
    # darstellbar halten: Verlauf höchstens 255, Textur-Helligkeit höchstens 1 (nur die Lichtlinie wird gekappt)
    k = np.maximum(g.max(0) / 255.0, 1.0)
    g, s = g / k, np.clip(s * k, 0, 1)
    return {"g": g, "s": s, "x": [int(xs[0]), int(xs[-1])], "y": [int(ys[0]), int(ys[-1])]}


def _region_rgb(reg, w, h):
    return reg["s"][:h, None, :] * reg["g"][None, :w, :]


def _profile(dist, vals, lo, hi, step=D_STEP, fill=True, reach=1.0):
    """Median der Werte je Abstands-Fach. Form: (Fächer, Kanäle).

    fill=True füllt leere Fächer linear. Sonst bleiben Fächer, die weiter als `reach` px vom nächsten
    gemessenen entfernt sind, leer (NaN): dort gibt es keine Messung.
    """
    n = int(round((hi - lo) / step)) + 1
    out = np.full((n, vals.shape[1]), np.nan)
    idx = np.clip(np.round((dist - lo) / step).astype(int), 0, n - 1)
    for i in np.unique(idx):
        out[i] = np.median(vals[idx == i], axis=0)
    got = np.isfinite(out[:, 0])
    if fill or not got.any():
        return _fill_nan(out)
    pos = np.arange(n)
    near = np.abs(pos[:, None] - pos[got][None]).min(1) * step <= reach
    out = _fill_nan(out)
    out[~near] = np.nan
    return out


def _lookup(prof, dist, lo, step=D_STEP):
    f = np.clip((dist - lo) / step, 0, len(prof) - 1)
    i0 = np.floor(f).astype(int)
    i1 = np.minimum(i0 + 1, len(prof) - 1)
    t = (f - i0)[..., None]
    return prof[i0] * (1 - t) + prof[i1] * t


def fill_extent(model, value=None):
    """Rechte Kante des Füll-Elements in px (bei gemessenem Wert ganzzahlig) und sein Überstand über die Grenze."""
    w, h = model["size"]
    a, k = model["boundary"]
    reach = abs(k) * h / 2 + 5.0
    xe0 = float(math.ceil(a + k * h / 2 + reach))
    return xe0 + _shift_of(model, value), reach


def base_composite(model, value=None, parts=False):
    """Grund + Füllung in der Form (ohne Rahmen und Muster): RGB 0..255 und Deckung der Form 0..1.

    Mit `value` wie in Roblox: das Füll-Element wird breiter oder schmaler, sein UIGradient streckt sich mit.
    """
    w, h = model["size"]
    q = model["quad"]
    d = side_distances(q, w, h)
    dmin, _ = _nearest(d)
    cov = np.clip(dmin + 0.5, 0, 1)
    regs = model["regions"]
    G = _region_rgb(regs["ground"], w, h) if "ground" in regs else None
    rgb = G.copy() if G is not None else np.zeros((h, w, 3))
    if model.get("boundary") and "fill" in regs:
        reg = regs["fill"]
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        a, k = model["boundary"]
        shift = _shift_of(model, value)
        if shift:
            xe, _ = fill_extent(model, value)
            src = (np.arange(w) + 0.5) * ((xe - shift) / max(xe, 1e-3)) - 0.5
            g = np.stack([np.interp(src, np.arange(w), reg["g"][:w, c]) for c in range(3)], 1)
            F = reg["s"][:h, None, :] * g[None]
        else:
            F = _region_rgb(reg, w, h)
        db = (x - (a + shift + k * y)) / math.hypot(1, k)
        e = _lookup(model["edge"][:, None], db, -4.0)[..., 0] if "edge" in model else (db > 0).astype(float)
        rgb = F if G is None else F * (1 - e[..., None]) + G * e[..., None]
    return (rgb, cov) if not parts else (rgb, cov, dmin)


def value_span(model):
    """x der Füllgrenze (in der Mitte der Höhe) bei Wert 0 und bei Wert 1: von der linken bis zur rechten Kante."""
    w, h = model["size"]
    q = model["quad"]
    return q["left"][0] + q["left"][1] * h / 2, q["right"][0] + q["right"][1] * h / 2 - 1.5


def _boundary_at(model, value):
    x0, x1 = value_span(model)
    return x0 + value * (x1 - x0)


def value_of(model):
    """Füllstand 0..1: Lage der gemessenen Grenze in der Mitte der Höhe zwischen linker und rechter Kante."""
    if model.get("kind") == "bar":
        return float((model["xb"] - model["xa"]) / max(model["xz"] - model["xa"], 1e-3))
    if not model.get("boundary"):
        return None
    w, h = model["size"]
    x0, x1 = value_span(model)
    a, k = model["boundary"]
    return float((a + k * h / 2 - x0) / (x1 - x0))


def _fit_frame(tex, seen, model, d, dmin, side, db):
    """Rahmen als eigene Ebene: Deckung und Farbe je Seite als Funktion des Abstands zur Kante.

    Innen liegt der Rahmen über Grund oder Füllung. Wo eine Seite beide Flächen überdeckt (oben/unten),
    folgt die Deckung aus dem Unterschied: (O1 - O2) = (1 - a) * (I1 - I2). Sonst gilt die kleinste Deckung,
    mit der die Farbe darstellbar bleibt. Aussen ist es die Textur selbst. Nicht gemessene Abstände
    (verdeckt durch Nachbarn) übernimmt die Gegenseite.
    """
    al = tex[..., 3:4] / 255.0
    pm = np.concatenate([tex[..., :3] * al, al], -1)            # vormultipliziert, Alpha 0..1
    base, cov = base_composite(model)
    if model.get("pattern"):
        base = apply_pattern(model, base)
    under = base * cov[..., None]
    n = int(round((D_OUT + D_IN) / D_STEP)) + 1
    dd = -D_OUT + np.arange(n) * D_STEP
    covd = np.clip(dd + 0.5, 0, 1)
    obs, und = {}, {}
    for si, s in enumerate(SIDES):
        other = np.stack([d[t] for t in SIDES if t != s]).min(0)
        m0 = (side == si) & (other > CORNER) & seen & (dmin >= -D_OUT) & (dmin <= D_IN)
        for reg, mr in (("fill", db < -3), ("ground", db > 3)):
            m = m0 & mr
            if m.sum() < 40:
                continue
            obs[s, reg] = _profile(dmin[m], pm[m], -D_OUT, D_IN, fill=False)
            und[s, reg] = _profile(dmin[m], under[m], -D_OUT, D_IN, fill=False)
    alphas = []
    for s in SIDES:
        if (s, "fill") in obs and (s, "ground") in obs:
            do = obs[s, "fill"][:, :3] - obs[s, "ground"][:, :3]
            du = und[s, "fill"] - und[s, "ground"]
            den = (du ** 2).sum(1)
            a = 1 - (do * du).sum(1) / np.maximum(den, 1e-3)
            alphas.append(np.where(den > 300, a, np.nan))
    with np.errstate(all="ignore"):
        shared = np.nanmedian(np.stack(alphas), 0) if alphas else np.full(n, np.nan)
    frame = {}
    for s in SIDES:
        regs = [r for r in ("fill", "ground") if (s, r) in obs]
        if not regs:
            continue
        with np.errstate(all="ignore"):
            O = np.nanmean([obs[s, r] for r in regs], 0)
            U = np.nanmean([und[s, r] for r in regs], 0)
        # kleinste Deckung, mit der die Rahmenfarbe im Bereich 0..255 bleibt
        up = (O[:, :3] - U) / np.maximum(255.0 - U, 1.0)
        dn = (U - O[:, :3]) / np.maximum(U, 1.0)
        amin = np.clip(np.maximum(up, dn).max(1) * 1.15, 0, 1)
        a_out = np.clip((O[:, 3] - covd) / np.maximum(1 - covd, 1e-3), 0, 1)
        a = np.where(covd < 0.99, a_out, np.where(np.isfinite(shared), np.maximum(shared, amin * 0.999), amin))
        a = np.where(np.isfinite(O[:, 3]), np.clip(a, 0, 1), np.nan)
        cols = []
        for r in regs:
            cols.append((obs[s, r][:, :3] - (1 - a[:, None]) * und[s, r]) / np.maximum(a[:, None], 0.04))
        with np.errstate(all="ignore"):
            rgb = np.clip(np.nanmean(cols, 0), 0, 255)
        frame[s] = {"a": a, "rgb": rgb}
    opp = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
    done = {}
    for s in SIDES:
        f = frame.get(s) or {"a": np.full(n, np.nan), "rgb": np.full((n, 3), np.nan)}
        a, rgb = f["a"].copy(), f["rgb"].copy()
        for src in (opp[s],) + tuple(t for t in SIDES if t not in (s, opp[s])):
            g = frame.get(src)
            if g is None:
                continue
            miss = ~np.isfinite(a) & np.isfinite(g["a"])
            a[miss], rgb[miss] = g["a"][miss], g["rgb"][miss]
        a = _fill_nan(a[:, None], 0.0)[:, 0]
        rgb = _fill_nan(rgb)
        fade = dd > D_IN - 1.5                                    # nach innen sauber auslaufen
        a[fade] *= np.clip((D_IN - dd[fade]) / 1.5, 0, 1)
        a[a < 0.02] = 0
        done[s] = {"a": a, "rgb": rgb}
    return done


def slice_cols(model):
    """Spalten des 9-Slice: links davon und rechts davon liegen die festen Enden (schräge Seiten samt Rahmen)."""
    w, h = model["size"]
    q = model["quad"]
    yt, yb = q["top"][0] + q["top"][1] * w / 2, q["bottom"][0] + q["bottom"][1] * w / 2
    lx = [q["left"][0] + q["left"][1] * yy for yy in (yt - D_OUT, yb + D_OUT)]
    rx = [q["right"][0] + q["right"][1] * yy for yy in (yt - D_OUT, yb + D_OUT)]
    return int(math.ceil(max(lx) + D_IN + 1)), int(math.floor(min(rx) - D_IN - 1))


def frame_layer(model, ends=True):
    """Rahmen-Ebene als RGBA (nicht vormultipliziert, 0..255)."""
    w, h = model["size"]
    d = side_distances(model["quad"], w, h)
    dmin, side = _nearest(d)
    out = np.zeros((h, w, 4), np.float32)
    for si, s in enumerate(SIDES):
        f = model["frame"].get(s)
        if f is None:
            continue
        m = side == si
        prof = np.concatenate([f["rgb"], f["a"][:, None]], 1)
        v = _lookup(prof, dmin, -D_OUT)
        out[m] = v[m]
    out[dmin < -D_OUT, 3] = 0
    out[..., 3] *= 255.0
    if ends and model.get("ends"):
        (cl, left), (cr, right) = model["ends"]
        out[:, :cl] = left
        out[:, cr:] = right
    return out


def fit_ends(tex, seen, model):
    """Die beiden Enden des Rahmens aus der Textur: sie werden beim 9-Slice nie gestreckt, also darf dort stehen,
    was die Vorlage zeigt (Lichtkante entlang der Schräge, Glanzpunkt in der Ecke). Gemessen wird, was über
    Grund, Füllung und Muster liegen muss, damit genau die Textur herauskommt. Die Mitte bleibt das Randprofil."""
    tex = np.asarray(tex, np.float32)
    w, h = model["size"]
    cl, cr = slice_cols(model)
    if cr - cl < 8:
        return None
    base, cov = base_composite(model)
    if model.get("pattern"):
        base = apply_pattern(model, base)
    ta = tex[..., 3] / 255.0
    O = tex[..., :3] * ta[..., None]                              # vormultipliziert
    U = base * cov[..., None]
    up = (O - U) / np.maximum(255.0 - U, 1.0)
    dn = (U - O) / np.maximum(U, 1.0)
    a_col = np.clip(np.maximum(up, dn).max(-1) * 1.03, 0, 1)
    a_alp = np.clip((ta - cov) / np.maximum(1.0 - cov, 1e-3), 0, 1)
    a = np.where(cov < 0.999, np.maximum(a_col, a_alp), a_col)
    a = np.where(ta < 0.004, 0.0, a)
    F = np.clip((O - (1 - a[..., None]) * U) / np.maximum(a[..., None], 0.02), 0, 255)
    rgba = np.concatenate([F, a[..., None] * 255.0], -1)
    # zur Mitte hin über 2 Spalten in das Randprofil überblenden (keine Naht)
    prof = frame_layer(model, ends=False)
    for k in range(2):
        t = (k + 1) / 3.0
        rgba[:, cl - 1 - k] = rgba[:, cl - 1 - k] * t + prof[:, cl - 1 - k] * (1 - t)
        rgba[:, cr + k] = rgba[:, cr + k] * t + prof[:, cr + k] * (1 - t)
    return [(cl, rgba[:, :cl].copy()), (cr, rgba[:, cr:].copy())]


def composite(model, value=None, pattern=True):
    """Alle Ebenen übereinander, RGBA 0..255 (nicht vormultipliziert)."""
    if model.get("kind") == "bar":
        return bar_composite(model, value)
    base, cov = base_composite(model, value)
    if pattern and model.get("pattern"):
        base = apply_pattern(model, base, value)
    fr = frame_layer(model)
    fa = fr[..., 3:4] / 255.0
    a = fa + (1 - fa) * cov[..., None]
    rgb = (fr[..., :3] * fa + base * cov[..., None] * (1 - fa)) / np.maximum(a, 1e-4)
    return np.concatenate([np.clip(rgb, 0, 255), a * 255.0], -1)


# ---------------------------------------------------------------- Muster (Punktraster)

PAT_BINS = 3                                 # Kachel-Auflösung beim Falten: Fächer je px
PAT_MIN = 0.35                               # Mindest-Autokorrelation, damit ein Rest als Muster in Frage kommt
PAT_EXPLAIN = 0.60                           # und so viel des feinen Rests muss das Muster dort erklären, wo es stark ist
PAT_2D = 0.50                                # Muster mit Verlauf in zwei Richtungen nur, wenn der Fehler so weit sinkt


def _peak(v, lo, hi):
    """Erstes deutliches lokales Maximum von v in [lo, hi) mit Unterpixel-Lage; (Lage, Höhe) oder None."""
    best = None
    for i in range(max(1, lo), min(hi, len(v) - 1)):
        if v[i] >= v[i - 1] and v[i] > v[i + 1] and v[i] > PAT_MIN:
            d = v[i - 1] - 2 * v[i] + v[i + 1]
            return (i + (0.5 * (v[i - 1] - v[i + 1]) / d if d else 0.0), float(v[i]))
    return best


def _peaks(v, lo, hi):
    """Lokale Maxima von v in [lo, hi) als (Unterpixel-Lage, Höhe)."""
    out = []
    for i in range(max(1, lo), min(hi, len(v) - 1)):
        if v[i] >= v[i - 1] and v[i] > v[i + 1]:
            d = v[i - 1] - 2 * v[i] + v[i + 1]
            out.append((i + (0.5 * (v[i - 1] - v[i + 1]) / d if d else 0.0), float(v[i])))
    return out


def _lattice(ac, w, h):
    """Gitter aus der Autokorrelation: Periode entlang x und Höhe der rechteckigen Kachel.

    Bei versetzten Reihen (Halbton) liegt das nächste Maximum schräg bei (px/2, q); die Kachel ist dann px x 2q.
    """
    xs = [p for p in _peaks(ac[0, : w // 2], 3, min(60, w // 3)) if p[1] >= PAT_MIN]
    if not xs:
        return None
    top = max(p[1] for p in xs)
    px = next(p[0] for p in xs if p[1] >= 0.6 * top)             # erste starke Spitze = Grundperiode
    half = int(round(px / 2)) + 1
    rows = []
    for dy in range(0, min(60, h // 2)):
        seg = np.concatenate([ac[dy, -half:], ac[dy, : half + 1]])    # dx von -half bis +half
        j = int(np.argmax(seg))
        rows.append((float(seg[j]), j - half))
    val = np.array([r[0] for r in rows])
    ys = [p for p in _peaks(val, 2, len(val)) if p[1] >= PAT_MIN]
    if not ys:
        return None
    topy = max(p[1] for p in ys)
    qy, _ = next(p for p in ys if p[1] >= 0.6 * topy)
    dx = rows[int(round(qy))][1]
    if abs(dx) <= 0.12 * px:
        return px, qy, 0.0                                       # Reihen stehen übereinander
    if abs(abs(dx) - px / 2) <= 0.2 * px:
        return px, 2 * qy, 0.0                                   # Reihen versetzt
    return px, qy, dx / qy                                       # geschert (folgt der Schräge der Form): keine Kachel


def _fold(r, wgt, u, v, px, py):
    """Mittel des Rests je Kachel-Fach (Lage modulo Periode). Rückgabe Kachel (M, K) und erklärter Anteil."""
    K, M = max(2, int(round(px * PAT_BINS))), max(2, int(round(py * PAT_BINS)))
    iu = np.floor((u % px) / px * K).astype(int) % K
    iv = np.floor((v % py) / py * M).astype(int) % M
    idx = iv * K + iu
    sw = np.bincount(idx, wgt, K * M)
    sr = np.bincount(idx, wgt * r, K * M)
    tile = np.where(sw > 0, sr / np.maximum(sw, 1e-9), 0.0)
    expl = float((sw * tile ** 2).sum() / max(float((wgt * r ** 2).sum()), 1e-9))
    return tile.reshape(M, K), expl


def _tile_at(tile, u, v, px, py):
    """Kachel periodisch und bilinear an beliebigen Lagen auswerten."""
    M, K = tile.shape
    fu, fv = (u % px) / px * K - 0.5, (v % py) / py * M - 0.5
    i0, j0 = np.floor(fu).astype(int), np.floor(fv).astype(int)
    a, b = fu - i0, fv - j0
    g = lambda j, i: tile[j % M, i % K]
    return (g(j0, i0) * (1 - a) + g(j0, i0 + 1) * a) * (1 - b) + (g(j0 + 1, i0) * (1 - a) + g(j0 + 1, i0 + 1) * a) * b


def fit_pattern(tex, seen, model):
    """Periodisches Muster im Rest (Textur minus Flächen): Periode, Kachel und Verlauf von Farbe und Deckung."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    rgb = tex[..., :3]
    base, cov, dmin = base_composite(model, parts=True)
    ok = (dmin > 3.0) & np.asarray(seen, bool) & (tex[..., 3] > 250)
    if ok.sum() < 400:
        return None
    r = (rgb - base).mean(-1)
    # nur der feine Anteil: was die Flächen grob verfehlen (Wolken, Ränder verdeckter Stellen), ist kein Muster
    okf = ok.astype(np.float32)
    r = np.where(ok, r - cv2.GaussianBlur(np.where(ok, r, 0).astype(np.float32), (0, 0), 5.0) / np.maximum(cv2.GaussianBlur(okf, (0, 0), 5.0), 1e-3), 0.0)
    F = np.fft.rfft2(r, s=(2 * h, 2 * w))
    ac = np.fft.irfft2(F * np.conj(F), s=(2 * h, 2 * w))
    Mk = np.fft.rfft2(ok.astype(float), s=(2 * h, 2 * w))
    mc = np.fft.irfft2(Mk * np.conj(Mk), s=(2 * h, 2 * w))
    ac = ac / np.maximum(mc, 0.02 * ok.sum())
    if ac[0, 0] <= 0:
        return None
    ac = ac / ac[0, 0]
    lat = _lattice(ac, w, h)
    if not lat:
        return None
    px, py, shear = (lat[0], 1.0), (lat[1], 1.0), lat[2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x0, y0 = model["box"][0], model["box"][1]
    u0, v = (x - x0)[ok], (y - y0)[ok]
    rr = r[ok]
    env = np.sqrt(cv2.GaussianBlur((r ** 2).astype(np.float32), (0, 0), 4.0) / np.maximum(cv2.GaussianBlur(ok.astype(np.float32), (0, 0), 4.0), 1e-3))
    wg = np.ones_like(rr)                                       # starke Punkte bestimmen die Periode
    # Periode über die Stärke der Gitter-Harmonischen (stetig in px, py; kein Fach-Raster, das mit dem
    # Pixelraster schwebt). Nur Stellen mit deutlichem Muster zählen.
    strong = env[ok] >= np.percentile(env[ok], 60)
    us0, vs, rs = u0[strong].astype(np.float64), v[strong].astype(np.float64), rr[strong].astype(np.float64)
    rs = rs - rs.mean()
    harm = [(m_, n_) for m_ in (0, 1, 2) for n_ in (-2, -1, 0, 1, 2) if (m_, n_) > (0, 0) or (m_ == 0 and n_ > 0)]

    def power(a, b, sh):
        us = us0 - sh * vs
        return sum(abs(np.sum(rs * np.exp(-2j * np.pi * (m_ * us / a + n_ * vs / b)))) ** 2 for m_, n_ in harm)

    best = (-1.0, px[0], py[0], shear)
    for span, step in ((0.24, 0.03), (0.03, 0.006), (0.006, 0.0015)):
        c = best
        shs = [0.0] if shear == 0.0 else np.arange(c[3] - span / 6, c[3] + span / 6 + 1e-9, step / 6)
        for sh in shs:
            for a in np.arange(c[1] - span, c[1] + span + 1e-9, step):
                for b in np.arange(c[2] - span, c[2] + span + 1e-9, step):
                    e = power(a, b, sh)
                    if e > best[0]:
                        best = (e, float(a), float(b), float(sh))
    _, px, py, shear = best
    u = u0 - shear * v
    _, expl = _fold(rr, wg, u, v, px, py)
    # Kachel aus dem auf die Hüllkurve normierten Rest, dann Hüllkurve je Spalte und Kanal
    ev = env[ok]
    tile, _ = _fold(rr / np.maximum(ev, 1e-3), ev ** 2, u, v, px, py)   # kleinste Quadrate für r = env * P
    lo = np.percentile(tile, 20)
    tile = np.clip(tile - lo, 0, None)
    tile = tile / max(float(tile.max()), 1e-6)
    P = _tile_at(tile, x - x0 - shear * (y - y0), y - y0, px, py)
    # Gegenprobe: erklärt das Muster den feinen Rest dort, wo er stark ist? Sonst ist es Rauschen.
    Pc = P - cv2.GaussianBlur(P.astype(np.float32), (0, 0), 5.0)
    num = cv2.GaussianBlur((r * Pc * okf).astype(np.float32), (0, 0), 5.0)
    den = cv2.GaussianBlur((Pc * Pc * okf).astype(np.float32), (0, 0), 5.0)
    fitr = num / np.maximum(den, 1e-4) * Pc
    st = ok & (env >= np.percentile(env[ok], 60))
    expl = 1.0 - float(((r - fitr)[st] ** 2).sum() / max(float((r[st] ** 2).sum()), 1e-9))
    if expl < PAT_EXPLAIN:
        return None
    return {"period": [px, py], "shear": float(shear), "tile": tile, "explained": float(expl), "corr": [float(ac[0, int(round(px)) % ac.shape[1]]), float(ac[int(round(py)) % ac.shape[0], 0])],
            "origin": [x0, y0], "P": P}


def refine_with_pattern(tex, seen, model, pat, iters=2):
    """Flächen und Muster gemeinsam schätzen: je Spalte obs = g*s(y) + A*P(x, y) (kleinste Quadrate)."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    rgb = tex[..., :3].astype(np.float64)
    q = model["quad"]
    d = side_distances(q, w, h)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    bnd = model.get("boundary")
    db = (x - (bnd[0] + bnd[1] * y)) / math.hypot(1, bnd[1]) if bnd else np.full((h, w), 99.0)
    P = pat["P"].astype(np.float64)
    amp = np.zeros((w, 3))
    cnt = np.zeros(w)
    masks = _region_masks(d, db, np.asarray(seen, bool) & (tex[..., 3] > 250), bool(bnd))
    for name, m in masks.items():
        reg = model["regions"].get(name)
        if reg is None:
            continue
        g, s = reg["g"].copy(), reg["s"].copy()
        for _ in range(iters):
            for xx in np.where(m.any(0))[0]:
                rows = m[:, xx]
                if rows.sum() < 6:
                    continue
                for c in range(3):
                    A = np.stack([s[rows, c], P[rows, xx]], 1)
                    sol, *_ = np.linalg.lstsq(A, rgb[rows, xx, c], rcond=None)
                    g[xx, c] = sol[0]
                    amp[xx, c] = sol[1]
                cnt[xx] = rows.sum()
            gs = _smooth1(g, 1.0)
            with np.errstate(all="ignore"):
                v = np.where(m[..., None], (rgb - amp[None] * P[..., None]) / np.maximum(gs[None], 1e-3), np.nan)
                s2 = np.nanmedian(v, axis=1)
            s2 = _fill_nan(np.where(np.isfinite(s2), s2, np.nan), 1.0)
            mx = np.maximum(s2.max(0), 1e-3)
            s, g = s2 / mx, g * mx
        model["regions"][name] = _region_finish(g, s, m, d)
    got = cnt >= 0.6 * cnt.max()                                  # Spalten mit Lücken (verdeckte Stellen) sind unsicher
    if got.any():
        idx = np.arange(w)
        for c in range(3):
            amp[:, c] = np.interp(idx, idx[got], amp[got, c], left=0.0, right=0.0)
    pat["amp"] = _smooth1(amp, 2.0)
    return model


def refine_pattern_2d(tex, seen, model, pat, iters=2):
    """Muster, dessen Stärke sich in zwei Richtungen ändert: Stärke als glattes Feld A(x, y) je Kanal
    (örtliche kleinste Quadrate), Flächen danach ohne das Muster neu geschätzt. Rückgabe (Flächen, Feld)."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    rgb = tex[..., :3].astype(np.float32)
    d = side_distances(model["quad"], w, h)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    bnd = model.get("boundary")
    db = (x - (bnd[0] + bnd[1] * y)) / math.hypot(1, bnd[1]) if bnd else np.full((h, w), 99.0)
    masks = _region_masks(d, db, np.asarray(seen, bool) & (tex[..., 3] > 250), bool(bnd))
    ok = np.zeros((h, w), bool)
    for m in masks.values():
        ok |= m
    okf = ok.astype(np.float32)
    P = pat["P"].astype(np.float32)
    regs = {k: dict(v) for k, v in model["regions"].items()}
    amp = np.zeros((h, w, 3), np.float32)
    for _ in range(iters):
        trial = dict(model, regions=regs)
        base, _ = base_composite(trial)
        den = cv2.GaussianBlur(P * P * okf, (0, 0), 5.0)
        for c in range(3):
            num = cv2.GaussianBlur((rgb[..., c] - base[..., c]) * P * okf, (0, 0), 5.0)
            amp[..., c] = np.where(den > 0.01, num / np.maximum(den, 1e-4), 0.0)
        for name, m in masks.items():
            if name in regs and m.sum() >= 30:
                g, s_ = _sep_fit(rgb - amp * P[..., None], m)
                regs[name] = _region_finish(g, s_, m, d)
    return regs, amp


def _pattern_layer(model):
    """Muster als eigene Bild-Ebene (für Stärke in zwei Richtungen): Farbe (h, w, 3) und Deckung (h, w)."""
    pat = model["pattern"]
    if "baked" not in pat:
        base, _ = base_composite(model)
        amp = pat["amp2"]
        up = amp / np.maximum(255.0 - base, 1.0)
        dn = -amp / np.maximum(base, 1.0)
        a = np.clip(np.maximum(up, dn).max(-1) * 1.05, 0, 1)
        a[a < 0.02 + 0.04 * float(a.max())] = 0
        col = np.clip(base + amp / np.maximum(a[..., None], 0.02), 0, 255)
        w, h = model["size"]
        c0, c1 = pattern_clip(model)
        dd = side_distances(model["quad"], w, h)
        inside = (np.minimum(dd["top"], dd["bottom"]) > 1.0)
        inside[:, :c0] = False
        inside[:, c1:] = False
        pat["baked"] = (col, a * pat["P"] * inside)
    return pat["baked"]


def pattern_gradient(model, value=None):
    """Deckung a(x) und Farbe col(x) der Muster-Ebene, so dass a*P*(col - Grund) dem gemessenen Rest entspricht.

    Gemessen wird beim Wert der Vorlage. Mit `value` wandert die Ebene mit der Füllgrenze (wie in Roblox).
    """
    pat = model["pattern"]
    w, h = model["size"]
    if "grad" not in pat:
        base, _ = base_composite(model)
        mid = base[h // 2]                                       # Grundfarbe in der Mitte der Höhe
        amp = pat["amp"]
        up = amp / np.maximum(255.0 - mid, 1.0)
        dn = -amp / np.maximum(mid, 1.0)
        a = np.clip(np.maximum(up, dn).max(1), 0, 1)
        a = np.clip(_smooth1(a, 1.5) * 1.05, 0, 1)
        a = _main_run(a, 0.02 + 0.06 * float(a.max()))            # Rauschen ausserhalb des Musters ist kein Muster
        col = np.clip(mid + amp / np.maximum(a[:, None], 0.02), 0, 255)
        col[a < 0.01] = 255.0
        pat["grad"] = (a, col)
    a, col = pat["grad"]
    shift = _shift_of(model, value)
    if shift:
        idx = np.arange(w) - shift
        a = np.interp(idx, np.arange(w), a, left=0, right=0)
        col = np.stack([np.interp(idx, np.arange(w), col[:, c]) for c in range(3)], 1)
    return a, col


def _main_run(a, thr):
    """Behält nur den zusammenhängenden Bereich mit der grössten Summe über der Schwelle (kurze Lücken zählen mit)."""
    on = a > thr
    on = cv2.morphologyEx(on.astype(np.uint8)[None], cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8))[0] > 0
    best, i, n = (0.0, 0, 0), 0, len(a)
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]:
                j += 1
            if a[i:j].sum() > best[0]:
                best = (float(a[i:j].sum()), i, j)
            i = j
        else:
            i += 1
    out = np.zeros_like(a)
    out[best[1]:best[2]] = a[best[1]:best[2]]
    return out


def pattern_clip(model):
    """Spaltenbereich, in dem das Muster sichtbar sein darf: ganz innerhalb der schrägen Seiten (x0, x1)."""
    w, h = model["size"]
    q = model["quad"]
    yt, yb = q["top"][0] + q["top"][1] * w / 2, q["bottom"][0] + q["bottom"][1] * w / 2
    lx = max(q["left"][0] + q["left"][1] * yy for yy in (yt, yb))
    rx = min(q["right"][0] + q["right"][1] * yy for yy in (yt, yb))
    return int(math.ceil(lx + 1.0)), int(math.floor(rx - 1.0))


def pattern_rect(model, value=None):
    """Rechteck der Muster-Ebene (x0, y0, x1, y1): Spalten mit Deckung, Zeilen 1 px innerhalb der Kanten."""
    w, h = model["size"]
    if model["pattern"].get("mode") == "baked":
        _, al = _pattern_layer(model)
        ys, xs = np.where(al > 0.004)
        if not len(xs):
            return None
        sh = _shift_of(model, value)
        r = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        return [r[0] + sh, r[1], r[2] + sh, r[3]] if sh else r
    a, _ = pattern_gradient(model, value)
    xs = np.where(a > 0.0)[0]
    if not len(xs):
        return None
    q = model["quad"]
    y0 = int(math.ceil(q["top"][0] + q["top"][1] * w / 2 + 1.0))
    y1 = int(math.floor(q["bottom"][0] + q["bottom"][1] * w / 2 - 1.0)) + 1
    return [int(xs[0]), y0, int(xs[-1]) + 1, y1]


def _shift_of(model, value):
    if value is None or not model.get("boundary"):
        return 0.0
    w, h = model["size"]
    return _boundary_at(model, value) - (model["boundary"][0] + model["boundary"][1] * h / 2)


def apply_pattern(model, base, value=None):
    """Muster-Ebene wie in Roblox auftragen: Kachel-Alpha mal Deckung, Farbe aus dem Verlauf."""
    pat = model["pattern"]
    if pat.get("mode") == "baked":
        col, al = _pattern_layer(model)
        sh = _shift_of(model, value)
        if sh:
            M = np.float32([[1, 0, sh], [0, 1, 0]])
            col = cv2.warpAffine(col.astype(np.float32), M, (col.shape[1], col.shape[0]), borderMode=cv2.BORDER_REPLICATE)
            al = cv2.warpAffine(al.astype(np.float32), M, (al.shape[1], al.shape[0]))
            c0, c1 = pattern_clip(model)
            al[:, :c0] = 0
            al[:, c1:] = 0
        return base * (1 - al[..., None]) + col * al[..., None]
    a, col = pattern_gradient(model, value)
    rect = pattern_rect(model, value)
    if rect is None:
        return base
    w, h = model["size"]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    P = _tile_at(pat["tile"], x - pat["origin"][0] - _shift_of(model, value), y - pat["origin"][1], *pat["period"])
    c0, c1 = pattern_clip(model)
    inside = (y >= rect[1]) & (y < rect[3]) & (x >= max(rect[0], c0)) & (x < min(rect[2], c1))
    al = (a[None, :] * P * inside)[..., None]
    return base * (1 - al) + col[None] * al


# ---------------------------------------------------------------- Balken mit runden Enden (Kapsel)

BAR_TOL = 21.0                               # mittlere Abweichung (Summe über R, G, B), bis zu der eine Spalte zur Mitte zählt
BAR_STEP = 40.0                              # Mindest-Farbsprung an der Füllgrenze


def _min_alpha(O, U, gain=1.03):
    """Kleinste Deckung a, mit der eine Ebene F über U (RGB 0..255) genau O ergibt; Rückgabe Farbe F und a."""
    up = (O - U) / np.maximum(255.0 - U, 1.0)
    dn = (U - O) / np.maximum(U, 1.0)
    a = np.clip(np.maximum(up, dn).max(-1) * gain, 0, 1)
    F = np.clip((O - (1 - a[..., None]) * U) / np.maximum(a[..., None], 0.02), 0, 255)
    return F, a


def _run_end(bad, start, step):
    """Geht von `start` in Richtung `step`, bis drei Spalten in Folge ruhig sind; Index der ersten davon."""
    n, i, calm = len(bad), start, 0
    while 0 <= i < n:
        calm = 0 if bad[i] else calm + 1
        if calm == 3:
            return i - 2 * step
        i += step
    return None


def fit_bar(tex, seen=None, _xb=None):
    """Fortschrittsbalken mit runden Enden als Ebenen: Schiene (9-Slice), Füllung (9-Slice, Breite = Wert,
    Farbe als UIGradient) und Glanzpunkt am Ende der Füllung. Die Mitte von Schiene und Füllung ist ein
    gemessenes Zeilenprofil, die runden Enden stammen aus der Textur. Rückgabe None, wenn keine Füllgrenze
    oder zu wenig freie Schiene zu sehen ist."""
    tex = np.asarray(tex, np.float32)
    h, w = tex.shape[:2]
    seen = np.ones((h, w), bool) if seen is None else np.asarray(seen, bool)
    rgb, al = tex[..., :3], tex[..., 3] / 255.0
    ok = seen & (al > 0.98)
    if w < 48 or ok.sum() < 200:
        return None
    # fast ganz verdeckte Zeilen (ein Nachbar liegt darüber): dort gilt die herausgelöste Textur als Messung
    seen0 = seen
    hid = ok.sum(1) < 0.2 * w
    ok[hid] = al[hid] > 0.98
    # Zeilen der Kapsel: dort springt die Farbe an der Füllgrenze
    sm = cv2.GaussianBlur(rgb, (0, 0), 1.5)
    step = np.zeros((h, w), np.float32)
    step[:, 4:-4] = np.sqrt(((sm[:, 8:] - sm[:, :-8]) ** 2).sum(-1))
    step[:, :12] = 0
    step[:, -12:] = 0
    okb = cv2.erode(ok.astype(np.uint8), np.ones((1, 9), np.uint8)) > 0
    step[~okb] = 0                                               # Sprünge an verdeckten Stellen zählen nicht
    cs = step.sum(0)
    xc = int(np.argmax(cv2.GaussianBlur(cs[None], (0, 0), 1.5)[0]))
    rs = step[:, max(0, xc - 3): xc + 4].max(1)                   # Sprung je Zeile an der gemeinsamen Grenze
    if rs.max() < BAR_STEP:
        return None
    rows = np.where(_main_run(rs, 0.5 * float(rs.max())) > 0)[0]
    if len(rows) < 4:
        return None
    r0, r1 = int(rows[0]), int(rows[-1]) + 1
    xb = float(np.median(xc - 3 + np.argmax(step[r0:r1, max(0, xc - 3): xc + 4], 1)))
    if _xb is not None:
        xb = float(_xb)
    # Enden der Kapsel: stärkste Kante der mittleren Zeilen ganz links und ganz rechts
    mid = cv2.GaussianBlur(rgb[r0:r1].sum(-1).mean(0)[None] * al[r0:r1].mean(0)[None], (0, 0), 1.0)[0]
    gr = np.abs(np.gradient(mid))
    n_end = int(min(24, w // 5))
    xa = float(_subpix(gr[:n_end])[0])
    xz = float(w - n_end + _subpix(gr[w - n_end:])[0])
    rr = slice(max(0, r0 - 1), min(h, r1 + 1))
    with np.errstate(all="ignore"):
        V = np.where(ok[..., None], rgb, np.nan)
        # ---- Schiene: Zeilenprofil aus den freien Spalten rechts der Grenze
        c0, c1 = int(xb) + 8, w - 8
        if c1 - c0 < 6:
            return None
        pg = _fill_nan(np.nanmedian(V[:, c0:c1], axis=1))
        dist = np.nan_to_num(np.nanmean(np.abs(V[rr] - pg[rr, None]).sum(-1), 0), nan=1e6)   # ohne Messung: nicht ruhig
        # dunkle Schiene auf dunklem Grund: Schwelle am Rauschen der freien Mitte ausrichten
        tol_g = float(np.clip(3.0 * np.median(dist[c0:c1]), 6.0, BAR_TOL))
        gl = _run_end(dist > tol_g, int(xb) + 2, 1)
        g_r = _run_end(dist > tol_g, w - 1, -1)
        if gl is None or g_r is None or g_r - gl < 5:
            return None
        pg = _fill_nan(np.nanmedian(V[:, gl:g_r + 1], axis=1))
        pa = _fill_nan(np.nanmedian(np.where(seen, al, np.nan)[:, gl:g_r + 1], axis=1)[:, None], 1.0)[:, 0]
    track = np.concatenate([np.broadcast_to(pg[:, None], (h, w, 3)), np.broadcast_to(pa[:, None, None] * 255.0, (h, w, 1))], -1).copy()
    track[:, g_r + 1:] = tex[:, g_r + 1:]
    ncap = w - (g_r + 1)
    # linkes Ende = rechtes Ende gespiegelt (an den Enden der Kapsel ausgerichtet)
    src = np.clip(np.round(xa + xz - np.arange(w)).astype(int), 0, w - 1)
    lcap = int(min(max(0, math.ceil(xa + xz - (g_r + 1))) + 1, w))
    track[:, :lcap] = track[:, src[:lcap]]
    T = track[..., :3]
    # ---- Füllung: Deckung je Zeile aus dem Unterschied zur Schiene, Farbe = g(x) * s(y)
    f0, f1 = int(xa) + 10, int(xb) - 8
    if f1 - f0 < 6:
        return None
    with np.errstate(all="ignore"):
        pf = _fill_nan(np.nanmedian(V[:, f0:f1], axis=1))
    af = np.clip((np.abs(pf - pg).sum(-1) - 6.0) / 18.0, 0, 1)
    af[r0:r1] = 1.0
    C = (rgb - (1 - af[:, None, None]) * T) / np.maximum(af[:, None, None], 0.05)
    m = ok & (af[:, None] > 0.05)
    m[:, :f0] = False
    m[:, f1:] = False
    g, s = _sep_fit(C, m)
    with np.errstate(all="ignore"):
        gall = _fill_nan(np.nanmedian(np.where((ok & (af[:, None] >= 0.99))[..., None], C, np.nan) / np.maximum(s[:, None], 1e-3), axis=0))
        res = np.nan_to_num(np.nanmean(np.where(ok[rr], np.abs(C[rr] - gall[None] * s[rr, None]).sum(-1), np.nan), 0), nan=1e6)
    fl = _run_end(res > BAR_TOL, 0, 1)
    fr = _run_end(res > BAR_TOL, int(xb) - 2, -1)
    if fl is None or fr is None or fr - fl < 5:
        return None
    # Das feste linke Ende ist nur die Rundung selbst (sonst könnte die Füllung nicht klein werden); was
    # zwischen Rundung und ruhiger Mitte liegt, zeichnet das Zeilenprofil mit seiner gemessenen Spaltenfarbe.
    fl = int(min(fl, math.ceil(xa) + (r1 - r0) // 2 + 4))
    g = _smooth1(gall, 1.0)
    g[:fl] = np.median(g[fl:fl + 4], 0)
    g[fr + 1:] = np.median(g[fr - 3:fr + 1], 0)
    k = np.maximum(g.max(0) / 255.0, 1.0)
    g, s = g / k, np.clip(s * k, 0, 1)
    xe = int(min(w, math.ceil(xb) + 2))
    # nur was ein UIGradient kann: höchstens 20 Stützpunkte, dazwischen wie in Roblox gemischt
    kp = keypoints(g[:xe])
    g[:xe] = _gamma_interp((np.arange(xe) + 0.5) / xe, [k[0] for k in kp], np.array([k[1] for k in kp]))
    white = np.zeros((h, xe, 4), np.float32)                     # Füll-Textur vor dem Verlauf (0..1)
    white[..., :3] = s[:, None]
    white[..., 3] = af[:, None]
    capF, capA = _min_alpha(rgb[:, :fl], T[:, :fl])
    # was am Ende heller ist als der Verlauf, kommt unten als feste Ebene "Cap" dazu (der Verlauf streckt sich
    # mit dem Wert, das Ende selbst darf sich dabei nicht verfärben)
    white[:, :fl, :3] = np.clip(capF / np.maximum(g[None, :fl], 1.0), 0, 1)
    white[:, :fl, 3] = capA
    xx = np.arange(xe) + 0.5
    white[..., 3] *= np.clip(xb + 0.5 - xx, 0, 1)[None]             # weiche rechte Kante an der Grenze
    model = {"kind": "bar", "size": [w, h], "xa": xa, "xz": xz, "xb": xb, "rows": [r0, r1], "track": track,
             "track_slice": [lcap, g_r + 1], "white": white, "g": g[:xe].copy(), "fill_slice": [int(fl), max(int(fl) + 4, xe - 3)], "xe": xe,
             "ncap": int(ncap)}
    # ---- Zeilen über und unter dem Balken, die das Zeilenprofil nicht trifft, gehören zum Hintergrund
    # (Rest der Fläche dahinter): sie bleiben als eigene, feste Ebene "Back" und zählen nicht zum Balken.
    _, de = compare(bar_composite(model, glint=False), tex, seen, margin=0)
    cnt = ok.sum(1)
    drawn = np.zeros(w, bool)                                    # Spalten, die allein das Zeilenprofil zeichnet
    drawn[fl:fr + 1] = True
    drawn[gl:g_r + 1] = True
    okd = ok & drawn[None]
    cnt = okd.sum(1)
    good = np.array([cnt[y] >= 0.2 * drawn.sum() and float((de[y][okd[y]] < 8.0).mean()) >= 0.93 for y in range(h)])
    back = np.zeros(h, bool)
    core0, core1 = r0 + (r1 - r0) // 3, r1 - (r1 - r0) // 3
    for y in range(0, core0):
        if good[y]:
            break
        back[y] = True
    for y in range(h - 1, core1 - 1, -1):
        if good[y]:
            break
        back[y] = True
    if back.any():
        bimg = np.zeros((h, w, 4), np.float32)
        bimg[back] = tex[back]
        # unter dem Glanzpunkt keine Spuren von ihm im Hintergrund: Spalten dort zwischen den Nachbarn überbrücken
        b0, b1 = max(1, int(fr) - 1), min(w - 1, int(gl) + 2)
        t = ((np.arange(b0, b1) - (b0 - 1)) / float(b1 - b0 + 1))[None, :, None]
        bimg[back, b0:b1] = (bimg[back, b0 - 1][:, None] * (1 - t) + bimg[back, b1][:, None] * t)
        model["back"] = bimg
        model["track"][back, :, 3] = 0
        model["white"][back, :, 3] = 0
    # ---- linkes Ende: Glanz, den Verlauf mal Textur nicht darstellen kann
    base = bar_composite(model, glint=False)
    F, a = _min_alpha(rgb[:, :fl], base[:, :fl, :3], gain=1.0)
    a = np.where(al[:, :fl] > 0.5, a, 0.0)
    a[a < 0.04] = 0
    if fl > 0 and a.max() > 0.08:
        model["cap"] = np.concatenate([F, a[..., None] * 255.0], -1)
    # ---- Glanzpunkt: was zwischen ruhiger Füllung und ruhiger Schiene übrig bleibt
    base = bar_composite(model, glint=False)
    x0, x1 = max(0, int(fr) - 1), min(w, int(gl) + 2)
    F, a = _min_alpha(rgb[:, x0:x1], base[:, x0:x1, :3], gain=1.0)
    a = np.where((al[:, x0:x1] > 0.5) & seen0[:, x0:x1], a, 0.0)   # verdeckte Stellen sind keine Messung
    a[a < 0.03] = 0
    far = np.ones(h, bool)
    far[max(0, r0 - 3): r1 + 3] = False
    a[far] = np.where(a[far] < 0.15, 0.0, a[far])                # weit weg vom Balken nur deutlicher Glanz
    edge = np.clip(np.minimum(np.arange(x1 - x0) + 0.5, (x1 - x0) - 0.5 - np.arange(x1 - x0)) / 2.0, 0, 1)
    a = a * edge[None]
    # nur was mit dem Balken zusammenhängt, wandert mit (Reste von Nachbarn am Rand der Textur bleiben liegen)
    nlab, lab = cv2.connectedComponents((a > 0).astype(np.uint8))
    keep = np.zeros(nlab, bool)
    keep[np.unique(lab[r0:r1])] = True
    keep[0] = False
    rest = np.where(keep[lab], 0.0, a)
    a = np.where(keep[lab], a, 0.0)
    if rest.max() > 0.08:
        st = model.get("cap")
        full = np.zeros((h, w, 4), np.float32)
        if st is not None:
            full[:, :st.shape[1]] = st
        full[:, x0:x1] = np.concatenate([F, rest[..., None] * 255.0], -1)
        model["cap"] = full[:, :x1]
    if a.max() > 0.08:
        ys, xs = np.where(a > 0)
        y0, y1, u0, u1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
        model["glint"] = {"rect": [x0 + u0, y0, x0 + u1, y1],
                          "image": np.concatenate([F[y0:y1, u0:u1], a[y0:y1, u0:u1, None] * 255.0], -1)}
        # Der Glanzpunkt sitzt mitten auf dem Ende der Füllung und zieht den Farbsprung zu sich hin:
        # die Grenze liegt im Schwerpunkt seines Kerns. Einmal mit dieser Lage neu messen.
        if _xb is None:
            aw = a[r0:r1].sum(0)
            aw = np.where(aw >= 0.5 * aw.max(), aw, 0.0)          # nur der Kern, ohne Schweif in die Füllung
            cen = x0 + float((aw * (np.arange(x1 - x0) + 0.5)).sum() / max(float(aw.sum()), 1e-6))
            if 0.75 < abs(cen - xb) <= 8.0:
                again = fit_bar(tex, seen, _xb=cen)
                if again is not None:
                    return again
    return model


def _bar_fill(model, value=None):
    """Füllung beim Wert `value`: weisse 9-Slice-Textur auf neue Breite gebracht, mal Verlauf. RGBA 0..255, Breite."""
    w, h = model["size"]
    white, g, (fl, fr), xe = model["white"], model["g"], model["fill_slice"], model["xe"]
    v0 = value_of(model)
    shift = 0.0 if value is None else (value - v0) * (model["xz"] - model["xa"])
    xe2 = int(round(xe + shift))
    xe2 = max(xe2, fl + (xe - fr) + 1)
    nr = xe - fr
    out = np.zeros((h, xe2, 4), np.float32)
    out[:, :fl] = white[:, :fl]
    out[:, fl:xe2 - nr] = white[:, fl:fl + 1]
    out[:, xe2 - nr:] = white[:, fr:]
    src = (np.arange(xe2) + 0.5) * (xe / xe2) - 0.5
    g2 = np.stack([np.interp(src, np.arange(xe), g[:, c]) for c in range(3)], 1)
    out[..., :3] *= g2[None]
    out[..., 3] *= 255.0
    return out, xe2 - xe


def _over(top, under):
    """top über under, beide RGBA 0..255 nicht vormultipliziert."""
    a = top[..., 3:4] / 255.0
    ua = under[..., 3:4] / 255.0
    oa = a + (1 - a) * ua
    rgb = (top[..., :3] * a + under[..., :3] * ua * (1 - a)) / np.maximum(oa, 1e-4)
    return np.concatenate([rgb, oa * 255.0], -1)


def bar_composite(model, value=None, glint=True):
    """Schiene + Füllung + Glanzpunkt übereinander, RGBA 0..255 (nicht vormultipliziert)."""
    w, h = model["size"]
    out = model["track"].astype(np.float32).copy()
    if "back" in model:
        out = _over(out, model["back"])
    fill, move = _bar_fill(model, value)
    n = min(w, fill.shape[1])
    out[:, :n] = _over(fill[:, :n], out[:, :n])
    if "cap" in model:
        c = model["cap"]
        out[:, :c.shape[1]] = _over(c, out[:, :c.shape[1]])
    gl = model.get("glint")
    if glint and gl:
        x0, y0, x1, y1 = gl["rect"]
        a0, a1 = max(int(model["xa"]), x0 + move), min(w, x1 + move)   # links am Anfang der Schiene abgeschnitten
        if a1 > a0:
            out[y0:y1, a0:a1] = _over(gl["image"][:, a0 - x0 - move:a1 - x0 - move], out[y0:y1, a0:a1])
    return np.clip(out, 0, 255)


def bar_export(model, value=None):
    """Ebenen des Balkens: Track (9-Slice), Fill (9-Slice, folgt dem Wert, UIGradient), Glint (folgt dem Wert)."""
    w, h = model["size"]
    v0 = value_of(model)
    value = v0 if value is None else value
    span = float(model["xz"] - model["xa"])
    move = (value - v0) * span
    u8 = lambda a: np.clip(a, 0, 255).round().astype(np.uint8)
    out = []
    if "back" in model:
        out.append({"name": "Back", "role": "back", "image": u8(model["back"]), "rect": [0, 0, w, h]})
    cl, cr = model["track_slice"]
    im, sl = _compact(u8(model["track"]), cl, cr) if cr - cl >= 4 else (u8(model["track"]), None)
    out.append({"name": "Track", "role": "ground", "image": im, "rect": [0, 0, w, h], "slice": sl})
    white, g, (fl, fr), xe = model["white"], model["g"], model["fill_slice"], model["xe"]
    im, sl = _compact(u8(white * 255.0), fl, fr) if fr - fl >= 4 else (u8(white * 255.0), None)
    col = [{"t": round(t, 4), "c": "#%02X%02X%02X" % tuple(int(round(min(255, max(0, c)))) for c in v)} for t, v in keypoints(g)]
    out.append({"name": "Fill", "role": "fill", "image": im, "rect": [0, 0, xe + move, h], "slice": sl, "color": col,
                "follow": {"span": span, "base": xe - v0 * span, "min": (fl + (xe - fr) - (xe - v0 * span)) / span}})
    if "cap" in model:
        out.append({"name": "Cap", "role": "detail", "image": u8(model["cap"]), "rect": [0, 0, model["cap"].shape[1], h]})
    gl = model.get("glint")
    if gl:
        x0, y0, x1, y1 = gl["rect"]
        out.append({"name": "Glint", "role": "detail", "image": u8(gl["image"]), "rect": [x0 + move, y0, x1 + move, y1],
                    "follow": {"span": span, "base": x0 - v0 * span}, "clip": [int(model["xa"]), w]})
    return {"size": [w, h], "value": value, "layers": out}


# ---------------------------------------------------------------- Messen

def compare(model_rgba, tex, seen=None, de_ok=8.0, soft=0.0, margin=2):
    """Treue der neu gezeichneten Fassung gegen die Textur, nur auf sichtbaren, deckenden Stellen.

    `margin` px Abstand zu verdeckten Stellen: dort trägt die herausgelöste Textur noch Reste der Kinder
    (Schatten von Text und Icons), die eine saubere Fassung gerade nicht haben soll.
    """
    tex = np.asarray(tex, np.float32)
    m = tex[..., 3] > 250
    if seen is not None:
        sm = np.asarray(seen, bool)
        if margin and not sm.all():
            sm = cv2.erode(sm.astype(np.uint8), np.ones((2 * margin + 1, 2 * margin + 1), np.uint8)) > 0
        m &= sm
    a, b = model_rgba[..., :3], tex[..., :3]
    if soft:
        a, b = cv2.GaussianBlur(a, (0, 0), soft), cv2.GaussianBlur(b, (0, 0), soft)
    de = delta_e(srgb_to_lab(np.clip(a, 0, 255) / 255.0), srgb_to_lab(np.clip(b, 0, 255) / 255.0))
    return {"fidelity": float((de[m] < de_ok).mean()) if m.any() else 0.0, "mean_de": float(de[m].mean()) if m.any() else 0.0,
            "pixels": int(m.sum())}, de


# ---------------------------------------------------------------- Ebenen als Texturen und Knoten

def _gamma_interp(t, kt, kv):
    """Roblox mischt Farben eines UIGradient im Gamma-2-Raum: c = sqrt(lerp(a^2, b^2))."""
    return np.sqrt(np.stack([np.interp(t, kt, np.asarray(kv)[:, c] ** 2) for c in range(np.asarray(kv).shape[1])], 1))


def keypoints(vals, tol=1.5, max_n=20, gamma=True):
    """Wenige Stützpunkte für eine Kurve über die Breite (Pixelmitten), so dass die Abweichung <= tol bleibt.

    vals (n, C). Rückgabe: Liste (t, Wert[C]) mit t in 0..1; erster und letzter Punkt bei 0 und 1.
    """
    vals = np.asarray(vals, float)
    n = len(vals)
    if n < 2:
        return [(0.0, vals[0].tolist()), (1.0, vals[0].tolist())]
    t = (np.arange(n) + 0.5) / n
    pick = [0, n - 1]
    while True:
        idx = sorted(pick)
        kt = [0.0] + [float(t[i]) for i in idx[1:-1]] + [1.0]
        kv = vals[idx]
        est = _gamma_interp(t, kt, np.maximum(kv, 0)) if gamma else np.stack([np.interp(t, kt, kv[:, c]) for c in range(vals.shape[1])], 1)
        err = np.abs(est - vals).max(1)
        i = int(np.argmax(err))
        if err[i] <= tol or len(pick) >= max_n or i in pick:
            return [(float(a), [float(x) for x in b]) for a, b in zip(kt, kv)]
        pick.append(i)


def _compact(img, cl, cr, mid=4):
    """Mittlere Spalten bis auf `mid` entfernen (9-Slice). Rückgabe Bild und SliceCenter [x0, y0, x1, y1].

    Die gestreckte Mitte liegt eine Spalte innerhalb der gleichförmigen Spalten: beim Strecken wird zwischen
    Nachbar-Texeln gemischt, und ohne diesen Rand würde die Farbe der Enden weit in die Mitte verlaufen.
    """
    h = img.shape[0]
    out = np.concatenate([img[:, :cl], img[:, cl:cl + mid], img[:, cr:]], 1)
    cy = h // 2 - 1
    return out, [int(cl + 1), int(cy), int(cl + mid - 1), int(cy + 2)]


def export(model, value=None):
    """Ebenen als Texturen (RGBA uint8) samt Lage, 9-Slice und Verläufen. Masse in px der Textur-Box.

    Rückgabe: {"size", "value", "layers": [{"name", "role", "image", "rect", "slice"?, "tile"?, "color"?, "transparency"?,
    "follow"?}]}. `follow` beschreibt, wie die Ebene dem Wert folgt (für den Füll-Frame und das Muster).
    """
    if model.get("kind") == "bar":
        return bar_export(model, value)
    w, h = model["size"]
    q = model["quad"]
    v0 = value_of(model)
    value = v0 if value is None else value
    d = side_distances(q, w, h)
    dmin, _ = _nearest(d)
    cov = np.clip(dmin + 0.5, 0, 1)
    cl, cr = slice_cols(model)
    x0, x1 = value_span(model)
    regs = model["regions"]
    out = []

    def u8(rgb, a):
        return np.concatenate([np.clip(rgb, 0, 255), np.clip(a, 0, 1)[..., None] * 255.0], -1).round().astype(np.uint8)

    def seq_color(g):
        return [{"t": round(t, 4), "c": "#%02X%02X%02X" % tuple(int(round(min(255, max(0, c)))) for c in v)} for t, v in keypoints(g)]

    if "ground" in regs:
        r = regs["ground"]
        img = u8(np.broadcast_to(r["s"][:h, None, :] * 255.0, (h, w, 3)), cov)
        im, sl = _compact(img, cl, cr)
        out.append({"name": "Ground", "role": "ground", "image": im, "rect": [0, 0, w, h], "slice": sl, "color": seq_color(r["g"][:w])})
    span = float(x1 - x0)
    move = (value - v0) * span if v0 is not None else 0.0
    if model.get("boundary") and "fill" in regs:
        r = regs["fill"]
        a, k = model["boundary"]
        xe0, reach = fill_extent(model)
        xe0 = int(xe0)
        xb = a + k * h / 2
        y, x = np.mgrid[0:h, 0:xe0].astype(np.float32)
        db = (x - (a + k * y)) / math.hypot(1, k)
        e = _lookup(model["edge"][:, None], db, -4.0)[..., 0] if "edge" in model else (db > 0).astype(float)
        img = u8(np.broadcast_to(r["s"][:h, None, :] * 255.0, (h, xe0, 3)), cov[:, :xe0] * (1 - e))
        xr = int(math.floor(xb - reach))
        im, sl = _compact(img, cl, xr) if xr - cl >= 4 else (img, None)
        out.append({"name": "Fill", "role": "fill", "image": im, "rect": [0, 0, xe0 + move, h], "slice": sl,
                    "color": seq_color(r["g"][:xe0]), "follow": {"span": span, "base": xe0 - v0 * span}})
    if model.get("pattern") and model["pattern"].get("mode") == "baked":
        rect = pattern_rect(model)
        if rect:
            col, al = _pattern_layer(model)
            img = u8(col, al)[rect[1]:rect[3], rect[0]:rect[2]]
            lay = {"name": "Dots", "role": "pattern", "image": img, "rect": [rect[0] + move, rect[1], rect[2] + move, rect[3]],
                   "clip": list(pattern_clip(model))}
            if v0 is not None:
                lay["follow"] = {"span": span, "base": rect[0] - v0 * span}
            out.append(lay)
    elif model.get("pattern"):
        rect = pattern_rect(model)
        if rect:
            pat = model["pattern"]
            px, py = pat["period"]
            a, col = pattern_gradient(model)
            K, M = max(4, int(round(px * 2))), max(4, int(round(py * 2)))
            jj, ii = np.mgrid[0:M, 0:K].astype(np.float32)
            # Kachel-Texel (i + 0.5) liegt im Element bei (i + 0.5) * px / K ab der linken Kante; das Modell
            # misst an Pixelmitten (x + 0.5), darum der halbe Pixel.
            uu = rect[0] - pat["origin"][0] - 0.5 + (ii + 0.5) * px / K
            vv = rect[1] - pat["origin"][1] - 0.5 + (jj + 0.5) * py / M
            P = _tile_at(pat["tile"], uu, vv, px, py)
            tile = u8(np.full((M, K, 3), 255.0), P)
            rw, rh = rect[2] - rect[0], rect[3] - rect[1]
            tr = keypoints(1 - a[rect[0]:rect[2], None], tol=0.01, gamma=False)
            lay = {"name": "Dots", "role": "pattern", "image": tile, "rect": [rect[0] + move, rect[1], rect[2] + move, rect[3]],
                   "tile": [px / rw, py / rh], "color": seq_color(col[rect[0]:rect[2]]),
                   "transparency": [{"t": round(t, 4), "v": round(float(min(1, max(0, v[0]))), 4)} for t, v in tr]}
            lay["clip"] = list(pattern_clip(model))
            if v0 is not None:
                lay["follow"] = {"span": span, "base": rect[0] - v0 * span}
            out.append(lay)
    fr = frame_layer(model)
    fr8 = np.concatenate([fr[..., :3], fr[..., 3:]], -1).round().clip(0, 255).astype(np.uint8)
    im, sl = _compact(fr8, cl, cr)
    out.append({"name": "Frame", "role": "frame", "image": im, "rect": [0, 0, w, h], "slice": sl})
    return {"size": [w, h], "value": value, "layers": out}


def save_layers(exp, name, adir):
    """Schreibt die Ebenen-Texturen nach <adir>/layers/<Name>-<Ebene>.png; ergänzt je Ebene `file` und `px`."""
    from PIL import Image
    d = adir / "layers"
    d.mkdir(parents=True, exist_ok=True)
    for lay in exp["layers"]:
        f = d / f"{name}-{lay['name']}.png"
        Image.fromarray(lay["image"], "RGBA").save(f)
        lay["file"] = f
        lay["px"] = [int(lay["image"].shape[1]), int(lay["image"].shape[0])]
    return exp


def nodes(exp, nid, asset, z0=1):
    """Ebenen als Kinder eines Bausteins (UI-Dokument). asset(lay) liefert die Asset-Id der Ebenen-Textur.

    Die Füllung ist ein eigener ImageLabel (9-Slice), dessen Breite dem Wert folgt:
    Size.X.Scale = RuiValueBase + Wert * RuiValueSpan. Das Muster hängt an der Füllgrenze und wandert mit.
    """
    W, H = exp["size"]
    out = []
    for i, lay in enumerate(exp["layers"]):
        x0, y0, x1, y1 = lay["rect"]
        props = {"Image": {"$type": "Content", "asset": asset(lay)}, "BackgroundTransparency": 1, "BorderSizePixel": 0, "ZIndex": z0 + i}
        fo = lay.get("follow")
        if fo and lay["role"] == "fill":
            off = int(round(fo["base"]))
            props["Position"] = {"$type": "UDim2", "value": [0, 0, 0, int(y0)]}
            props["Size"] = {"$type": "UDim2", "value": [round((x1 - off) / W, 6), off, 0, int(y1 - y0)]}
        elif lay.get("clip"):
            # Muster in einem Schnitt-Frame (bleibt innerhalb der Form); Lage bezogen auf dessen Breite
            c0, c1 = lay["clip"]
            off = int(round(fo["base"])) if fo else int(x0)
            props["Position"] = {"$type": "UDim2", "value": [round((x0 - off) / (c1 - c0), 6), off - c0, 0, 0]}
            props["Size"] = {"$type": "UDim2", "value": [0, int(round(x1 - x0)), 1, 0]}
            props["ZIndex"] = 1
        elif fo:
            # hängt an der Füllgrenze (Glanzpunkt): feste Grösse, Lage folgt dem Wert
            off = int(round(fo["base"]))
            props["Position"] = {"$type": "UDim2", "value": [round((x0 - off) / W, 6), off, 0, int(y0)]}
            props["Size"] = {"$type": "UDim2", "value": [0, int(round(x1 - x0)), 0, int(y1 - y0)]}
        elif lay["role"] == "detail":
            # fester Glanz an einem Ende: behält seine Grösse, wenn der Baustein breiter wird
            props["Position"] = {"$type": "UDim2", "value": [0, int(x0), 0, int(y0)]}
            props["Size"] = {"$type": "UDim2", "value": [0, int(round(x1 - x0)), 0, int(y1 - y0)]}
        else:
            props["Position"] = {"$type": "UDim2", "value": [0, int(x0), 0, int(y0)]}
            props["Size"] = {"$type": "UDim2", "value": [round((x1 - x0) / W, 6), 0, round((y1 - y0) / H, 6), 0]}
        if lay.get("slice"):
            props["ScaleType"] = {"$type": "Enum", "enum": "ScaleType", "value": "Slice"}
            props["SliceCenter"] = {"$type": "Rect", "value": lay["slice"]}
        if lay.get("tile"):
            props["ScaleType"] = {"$type": "Enum", "enum": "ScaleType", "value": "Tile"}
            props["TileSize"] = {"$type": "UDim2", "value": [round(lay["tile"][0], 6), 0, round(lay["tile"][1], 6), 0]}
        node = {"id": f"{nid}-{lay['name'].lower()}", "name": lay["name"], "className": "ImageLabel", "properties": props,
                "attributes": {"RuiLayer": lay["role"]}}
        if fo:
            ref = (lay["clip"][1] - lay["clip"][0]) if lay.get("clip") else W
            node["attributes"]["RuiValueSpan"] = round(fo["span"] / ref, 6)
            node["attributes"]["RuiValueBase"] = round((fo["base"] - int(round(fo["base"]))) / ref, 6)
            if fo.get("min") is not None:                         # darunter ist die Füllung schmaler als ihre Enden: ausblenden
                node["attributes"]["RuiValueMin"] = round(max(0.0, fo["min"]), 4)
        if lay.get("color") or lay.get("transparency"):
            g = {}
            if lay.get("color"):
                g["Color"] = {"$type": "ColorSequence", "keypoints": [{"time": k["t"], "color": k["c"]} for k in lay["color"]]}
            if lay.get("transparency"):
                g["Transparency"] = {"$type": "NumberSequence", "keypoints": [{"time": k["t"], "value": k["v"]} for k in lay["transparency"]]}
            node["children"] = [{"id": node["id"] + "-gradient", "name": "Gradient", "className": "UIGradient", "properties": g}]
        if lay.get("clip"):
            c0, c1 = lay["clip"]
            node = {"id": node["id"] + "-clip", "name": lay["name"] + "Clip", "className": "Frame",
                    "properties": {"Position": {"$type": "UDim2", "value": [0, int(c0), 0, int(y0)]},
                                   "Size": {"$type": "UDim2", "value": [round((c1 - c0) / W, 6), 0, 0, int(y1 - y0)]},
                                   "BackgroundTransparency": 1, "BorderSizePixel": 0, "ClipsDescendants": True, "ZIndex": z0 + i},
                    "children": [node]}
        out.append(node)
    return out
