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
