"""Icons als Vielecke (ref2ui/icon_spec.py): vermessen, allein aus den Zahlen zeichnen, im Nachbau verwenden."""
import json
import os
import sys

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")                 # ref2ui misst mit OpenCV (wie test_ref2ui_spec)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ref2ui import analyze as A  # noqa: E402
from ref2ui import icon_spec as I  # noqa: E402
from ref2ui import spec_build as SB  # noqa: E402
from tests.test_ref2ui_spec_build import card_spec, find  # noqa: E402


def scene(badge=True):
    """Bild 120 x 100 mit einem Icon im Kasten (40, 30, 40, 40): Ring mit Haken auf dunkler Plakette, oder nur eine Lupe.
    Gibt (Bild, Kasten, Deckung der Zeichnung, Deckung der Plakette) zurück."""
    k = 8
    H, W = 100, 120
    glyph = np.zeros((H * k, W * k), np.uint8)
    plate = np.zeros((H * k, W * k), np.uint8)
    c = (60 * k, 50 * k)
    if badge:
        cv2.circle(plate, c, 17 * k, 255, -1)
        cv2.circle(glyph, c, 16 * k, 255, 3 * k)
        cv2.polylines(glyph, [np.array([[52, 50], [58, 56], [68, 44]]) * k], False, 255, 3 * k)
    else:
        cv2.circle(glyph, (57 * k, 47 * k), 10 * k, 255, 3 * k)
        cv2.line(glyph, (65 * k, 55 * k), (73 * k, 63 * k), 255, 3 * k)
    down = lambda m: cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    g, p = down(glyph), down(plate)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.stack([70 + 0.5 * xx, 40 + 0.3 * yy, 150 + 0.4 * xx], -1)       # Fläche dahinter mit Verlauf
    img = img * (1 - p[..., None]) + np.array([12.0, 30.0, 14.0]) * p[..., None]
    col = np.array([120.0, 230.0, 110.0]) if badge else np.array([240.0, 240.0, 250.0])
    img = img * (1 - g[..., None]) + col * g[..., None]
    return img, [40, 30, 40, 40], g[30:70, 40:80], p[30:70, 40:80]


def iou(a, b):
    a, b = a > 0.5, b > 0.5
    return (a & b).sum() / max((a | b).sum(), 1)


def test_badge_is_measured_as_plate_and_glyph():
    img, box, g, p = scene(badge=True)
    ic = I.measure(img, box)
    assert [ly["role"] for ly in ic["layers"]] == ["plate", "glyph"] and ic["size"] == [40, 40]
    assert all(len(pl) <= I.MAX_PTS for ly in ic["layers"] for pl in ly["polygons"])
    glyph = I.draw({"size": ic["size"], "layers": ic["layers"][1:]})[..., 3] / 255.0
    plate = I.draw({"size": ic["size"], "layers": ic["layers"][:1]})[..., 3] / 255.0
    assert iou(glyph, g) > 0.8 and iou(plate, p) > 0.9
    r, gr, b = [int(ic["layers"][1]["c"][i:i + 2], 16) for i in (1, 3, 5)]
    assert abs(r - 120) < 16 and abs(gr - 230) < 16 and abs(b - 110) < 16
    assert ic["check"]["fidelity"] > 0.8
    assert json.dumps(I.measure(img, box)) == json.dumps(ic)                 # gleiche Eingabe = gleiche Ausgabe


def test_line_icon_has_no_plate_and_scales():
    img, box, g, _ = scene(badge=False)
    ic = I.measure(img, box)
    assert [ly["role"] for ly in ic["layers"]] == ["glyph"]
    assert iou(I.draw(ic)[..., 3] / 255.0, g) > 0.8
    big = I.draw(ic, 2)
    assert big.shape == (80, 80, 4) and iou(cv2.resize(big[..., 3], (40, 40), interpolation=cv2.INTER_AREA) / 255.0, g) > 0.8
    flat = np.full((100, 120, 3), 90.0, np.float32)
    assert I.measure(flat, box) is None                                      # nichts hebt sich ab: kein Icon


def test_same_variant_shares_one_icon():
    img, box, _, _ = scene(badge=True)
    ic = I.measure(img, box)
    worse = {**ic, "check": {**ic["check"], "fidelity": 0.2}}
    images = [{"id": "a-status", "box": [0, 0, 40, 40], "component": "StatusIcon", "variant": "check"},
              {"id": "b-status", "box": [90, 0, 40, 40], "component": "StatusIcon", "variant": "check"},
              {"id": "search-icon", "box": [10, 60, 40, 40], "component": None, "variant": None},
              {"id": "art", "box": [0, 0, 10, 10], "component": None, "variant": None}]
    icons = A._share_icons(images, {"a-status": worse, "b-status": ic, "search-icon": ic})
    assert set(icons) == {"StatusIcon-check", "search-icon"} and icons["StatusIcon-check"]["measured_at"] == "b-status"
    assert [i.get("icon") for i in images] == ["StatusIcon-check", "StatusIcon-check", "search-icon", None]


def test_icons_are_drawn_in_the_build(tmp_path):
    img, box, _, _ = scene(badge=True)
    line, lbox, _, _ = scene(badge=False)
    sp = card_spec()
    sp["icons"] = {"StatusIcon-check": I.measure(img, box), "card-two-icon": I.measure(line, lbox)}
    sp["images"][0]["icon"], sp["images"][1]["icon"] = "StatusIcon-check", "card-two-icon"
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(sp))
    out = tmp_path / "out"
    SB.build(path, out, name="Cards", render=False, log=lambda *_: None)
    doc = json.loads((out / "Cards.rui.json").read_text())
    comp = json.loads((out / "design" / "Cards.design.json").read_text())["components"]["Card"]
    slot = find(comp["root"], "icon")
    assert slot["properties"]["Image"] == {"$input": "iconImage"} and slot["properties"]["BackgroundTransparency"] == 1
    p1 = find(doc["root"], "card-one")["component"]["props"]
    p2 = find(doc["root"], "card-two")["component"]["props"]
    assert p1["iconImage"] == {"$type": "Content", "asset": "spec-icon-statusicon-check"}
    assert p2["iconImage"] == {"$type": "Content", "asset": "spec-icon-card-two-icon"}
    a = next(a for a in doc["assets"] if a["id"] == "spec-icon-statusicon-check")
    assert a["size"]["value"] == [80, 80] and (out / a["source"]["file"]).exists()
    # ohne Komponenten: gewöhnlicher ImageLabel mit der gezeichneten Textur, kein Platzhalter
    SB.build(path, tmp_path / "flat", name="Cards", render=False, log=lambda *_: None, components=False)
    flat = json.loads((tmp_path / "flat" / "Cards.rui.json").read_text())
    n = find(flat["root"], "card-one-icon")
    assert n["className"] == "ImageLabel" and n["properties"]["BackgroundTransparency"] == 1
    assert n["properties"]["Image"]["asset"] == "spec-icon-statusicon-check" and n["attributes"]["RuiIcon"] == "StatusIcon-check"
