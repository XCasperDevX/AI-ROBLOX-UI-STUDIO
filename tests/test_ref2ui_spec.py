"""Spez (ref2ui/spec.py): Komponente nur als Zahlen, neu gezeichnet allein aus der Spez."""
import json

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ref2ui import layers as L  # noqa: E402
from ref2ui import spec as S  # noqa: E402
from tests.test_ref2ui_layers import synthetic_bar, synthetic_capsule  # noqa: E402


def _only_numbers(o):
    """Die Spez darf keine Bilddaten tragen: nur kurze Listen aus Zahlen, Texten und Wahrheitswerten."""
    if isinstance(o, dict):
        return all(_only_numbers(v) for v in o.values())
    if isinstance(o, list):
        return len(o) <= 24 and all(_only_numbers(v) for v in o)
    return o is None or isinstance(o, (int, float, str, bool))


def test_quad_spec_is_numbers_and_redraws():
    tex = synthetic_bar()
    sp = S.measure(tex)
    assert sp["kind"] == "quad" and _only_numbers(sp)
    json.dumps(sp)
    assert abs(sp["value"] - 0.38) < 0.05
    assert sp["pattern"]["kind"] == "dots" and sp["pattern"]["dot"]["staggered"]
    assert abs(sp["pattern"]["period"][0] - 5.1) < 0.1
    res, img, _ = S.check(sp, tex)
    assert res["soft"] > 0.95 and res["strict"] > 0.85
    # allein aus der Spez, bei anderem Wert: die Füllung wandert
    lo, hi = S.draw(sp, 0.1), S.draw(sp, 0.9)
    assert hi[28, 200, 2] > lo[28, 200, 2] + 60


def test_bar_spec_is_numbers_and_has_no_background():
    tex, xb = synthetic_capsule()
    sp = S.measure(tex, kind="bar")
    assert sp["kind"] == "bar" and _only_numbers(sp)
    json.dumps(sp)
    c = sp["capsule"]
    assert abs(c["radius"] - 5.0) < 1.0 and abs(c["yc"] - 12.5) < 1.0
    assert abs(sp["value"] - 0.6) < 0.04
    img = S.draw(sp)
    assert img[1, 100, 3] < 0.5 and img[24, 100, 3] < 0.5         # über und unter dem Balken nichts (kein Fleck)
    assert img[12, 60, 3] > 250 and img[12, 60, 2] > 150         # Füllung
    res, _, _ = S.check(sp, tex)
    assert res["soft"] > 0.85
    moved = S.draw(sp, 0.25)
    assert moved[12, 100, :3].max() < 120                        # bei kleinerem Wert liegt dort die Schiene


def test_dot_params_roundtrip():
    px, py = 5.0, 8.0
    dot = {"center": [1.5, 2.0], "radius": 1.3, "softness": 0.7, "peak": 1.0, "staggered": True}
    tile = S._dot_tile(dot, px, py)
    got = S._dot_params(tile, px, py)
    assert got["staggered"] and abs(got["radius"] - 1.3) < 0.25 and got["rms"] < 0.08


def synthetic_plate(w=220, h=160, tl=18.0, br=12.0):
    """Tafel mit zwei Eckschrägen: dunkle Aussenlinie, helle Linie, Fläche mit senkrechtem Verlauf, aussen durchsichtig."""
    Y, X = np.mgrid[0:h, 0:w].astype(np.float64) + 0.5
    D = S._plate_dist(X, Y, [8.0, 8.0, w - 8.0, h - 8.0], [tl, 0.0, br, 0.0]).min(0)
    fill = np.stack([40 + 0.2 * Y, 20 + 0.1 * Y, 90 + 0.3 * Y], -1)
    img = np.where((D < 2)[..., None], [10.0, 5.0, 20.0], np.where((D < 4)[..., None], [230.0, 150.0, 250.0], fill))
    return np.dstack([img, np.clip(D + 0.5, 0, 1) * 255.0]).astype(np.float32)


def test_plate_spec_finds_chamfers_and_redraws():
    tex = synthetic_plate()
    sp = S.measure(tex, kind="panel")
    assert sp["kind"] == "plate" and _only_numbers(sp)
    json.dumps(sp)
    assert abs(sp["box"][0] - 8.0) < 1.01 and abs(sp["box"][3] - 152.0) < 1.01
    c = sp["chamfer"]
    assert abs(c["tl"] - 18.0) < 2.0 and abs(c["br"] - 12.0) < 2.0 and c["tr"] < 2.0 and c["bl"] < 2.0
    res, img, _ = S.check(sp, tex)
    assert res["soft"] > 0.95
    assert img[2, 2, 3] < 1.0 and img[80, 110, 3] > 254                    # in der schrägen Ecke nichts, in der Mitte deckend


def test_bar_star_glint_roundtrip():
    Y, X = np.mgrid[0:24, 0:40].astype(np.float64) + 0.5
    g = {"x": 21.0, "y": 12.0, "left": 9.0, "right": 6.0, "up": 7.0, "down": 4.0, "p": 0.8, "core": 0.3, "a": 1.0}
    got, rms = S._star_fit(S._star(X, Y, g), X, Y)
    assert rms < 0.05 and abs(got["left"] - 9.0) < 1.5 and abs(got["up"] - 7.0) < 1.5 and abs(got["x"] - 21.0) < 0.6


def test_symbol_becomes_polygon_and_shade_stays_small():
    tex = synthetic_plate(120, 90, 0.0, 0.0)
    tex[30:60, 52:68, :3] = 250.0                                           # weisses Plus auf der Fläche
    tex[37:53, 40:80, :3] = 250.0
    sp = S.measure(tex, kind="panel", symbols=True)
    assert _only_numbers(sp) and sp.get("symbol")
    pts = [p for ly in sp["symbol"]["layers"] for pl in ly["polygons"] for p in pl]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    assert abs(min(xs) - 40) < 2 and abs(max(xs) - 80) < 2 and abs(min(ys) - 30) < 2 and abs(max(ys) - 60) < 2
    img = S.draw(sp)
    assert img[45, 60, :3].min() > 230 and img[20, 20, :3].max() < 140
    assert S.measure(tex, kind="panel").get("symbol") is None              # ohne Erlaubnis kein Symbol
