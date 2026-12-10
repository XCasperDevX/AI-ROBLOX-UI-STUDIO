"""ref2ui: Bausteine ohne Browser (Schrift-Rollen, Icons, Eckradius, Balken, Rand, Bühne)."""
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cv2 = pytest.importorskip("cv2")

from ref2ui import build, config, fontmatch, icons, measure, vision  # noqa: E402
from ref2ui.fit import Fitter  # noqa: E402


def test_font_variants_italic():
    v = config.font_variants("RobotoCondensed")
    assert {"family": "RobotoCondensed", "weight": "Bold", "style": "Italic"} in v
    assert build.font_value(v[-1])["style"] == "Italic"
    assert "style" not in build.font_value({"family": "Merriweather", "weight": "Bold"})


def test_font_of_role():
    font = {"family": "Merriweather", "weight": "Bold",
            "roles": {"tab": {"family": "RobotoCondensed", "weight": "Bold", "style": "Italic"}}}
    assert build.font_of(font, {"font_role": "tab"})["family"] == "RobotoCondensed"
    assert build.font_of(font, {"font_role": "unbekannt"})["family"] == "Merriweather"
    assert build.font_of(font, {})["family"] == "Merriweather"


def test_scene_schema_accepts_font_role_and_hints():
    scene = {"version": 1, "image": {"width": 100, "height": 50}, "font_family": "Merriweather",
             "font_hints": {"tab": "RobotoCondensed"}, "ignore": [],
             "background": {"description": "dunkel", "protected": False},
             "nodes": [{"id": "t", "kind": "text", "box": [1, 1, 40, 20], "parent": None, "z": 1,
                        "text": "Hi", "font_role": "tab"}]}
    vision.validate(scene)


@pytest.mark.parametrize("desc,name", [
    ("schmaler heller Winkelpfeil nach links", "chev-left"),
    ("weisser Doppel-Winkelpfeil nach rechts", "dchev-right"),
    ("weisses gefülltes Dreieck nach unten", "tri-down"),
    ("goldener Lautsprecher mit Schallwellen", "speaker"),
    ("heller Kreispfeil (Zurücksetzen)", "refresh"),
    ("weisses X, dünne Striche", "cross"),
    ("helles Icon für ATK", "sword"),
    ("Farbton warm", "dot"),
])
def test_icon_pick(desc, name):
    assert icons.pick(desc) == name


def _panel_scene(radius, noise=0.0, seed=1):
    rng = np.random.default_rng(seed)
    ref = np.full((200, 300, 3), 0.1, np.float32) + rng.normal(0, noise, (200, 300, 1)).astype(np.float32)
    m = np.zeros((200, 300), np.uint8)
    cv2.rectangle(m, (50, 40), (249, 159), 255, -1) if radius == 0 else None
    if radius:
        cv2.rectangle(m, (50 + radius, 40), (249 - radius, 159), 255, -1)
        cv2.rectangle(m, (50, 40 + radius), (249, 159 - radius), 255, -1)
        for cx, cy in ((50 + radius, 40 + radius), (249 - radius, 40 + radius), (50 + radius, 159 - radius), (249 - radius, 159 - radius)):
            cv2.circle(m, (cx, cy), radius, 255, -1)
    ref[m > 0] = 0.6
    return np.clip(ref, 0, 1), np.full_like(ref, 0.1)


def test_corner_radius_square_and_round():
    ref, plate = _panel_scene(0)
    assert measure.corner_radius(ref, plate, (50, 40, 200, 120), np.array([0.6, 0.6, 0.6], np.float32)) <= 2
    ref, plate = _panel_scene(16)
    assert abs(measure.corner_radius(ref, plate, (50, 40, 200, 120), np.array([0.6, 0.6, 0.6], np.float32)) - 16) <= 3


def test_corner_radius_texture_stays_square():
    # Fläche kaum anders als der Grund, starkes Rauschen: kein zufällig grosser Radius
    rng = np.random.default_rng(3)
    ref = np.clip(0.1 + rng.normal(0, 0.05, (200, 300, 3)), 0, 1).astype(np.float32)
    plate = np.full_like(ref, 0.1)
    r = measure.corner_radius(ref, plate, (50, 40, 200, 120), np.array([0.11, 0.11, 0.11], np.float32))
    assert r <= 8


def test_stroke_outside_edge_grows_box():
    ref = np.full((120, 300, 3), 0.08, np.float32)
    ref[30:90, 40:260] = 0.45      # heller Rahmen 2 px
    ref[32:88, 42:258] = 0.05      # dunkle Füllung
    st = measure.stroke_band(ref, (42, 32, 216, 56), np.array([0.05] * 3, np.float32), np.array([0.08] * 3, np.float32))
    assert st and st[0] == 2 and st[2] == [2, 2, 2, 2]


def test_bar_square_vs_pill():
    plate = np.full((60, 300, 3), 0.1, np.float32)
    sq = plate.copy()
    sq[20:34, 50:250] = 0.3
    sq[20:34, 50:170] = 0.8
    node = {"id": "b", "kind": "bar", "box": [50, 20, 200, 14]}
    assert measure.measure_bar(sq, plate, node)["square"] is True
    pill = (plate * 255).astype(np.uint8).copy()
    cv2.rectangle(pill, (57, 20), (243, 33), (76, 76, 76), -1)
    cv2.circle(pill, (57, 27), 7, (76, 76, 76), -1)
    cv2.circle(pill, (243, 27), 7, (76, 76, 76), -1)
    assert measure.measure_bar(pill.astype(np.float32) / 255, plate, node)["square"] is False


def test_fit_near_limits():
    f = Fitter.__new__(Fitter)
    f.start = {"t": {"ts": 20, "x": 100, "w": 200}}
    assert f._near("t", "ts", 6) == 15
    assert f._near("t", "x", 130) == 108
    assert f._near("t", "w", 150) == 176
    assert Fitter._clamp("L", 0.9, "text") == 0.15
    assert Fitter._clamp("L", 0.9, "panel") == 0.9


def test_shape_err_prefers_same_glyphs():
    a = np.zeros((20, 60), np.uint8)
    cv2.putText(a, "Ab", (2, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 255, 1)
    a = a.astype(np.float32) / 255
    b = cv2.resize(a, (120, 40))
    c = np.zeros((20, 60), np.uint8)
    cv2.putText(c, "Ab", (2, 17), cv2.FONT_HERSHEY_TRIPLEX, 0.6, 255, 3)
    c = c.astype(np.float32) / 255
    assert fontmatch.shape_err(a, b) < fontmatch.shape_err(a, c)


def test_stage_wraps_export():
    root = {"id": "ref-gui", "className": "ScreenGui", "children": [
        {"id": "background", "className": "ImageLabel"}, {"id": "panel", "className": "Frame"}]}
    r, sheets = build._stage(root, 1920, 1080)
    ids = [c["id"] for c in r["children"]]
    assert ids[0] == "background" and ids[-1] == "stage" and r["styleLink"] == "ref-stage"
    stage = r["children"][-1]
    assert stage["children"][0]["className"] == "UIScale" and stage["children"][1]["id"] == "panel"
    scales = [rule["properties"]["Scale"] for rule in sheets[0]["rules"]]
    assert max(scales) == 0.95 and min(scales) == 0.3
    pr = [rule["priority"] for rule in sheets[0]["rules"]]
    assert pr == sorted(pr), "kleinere Stufen müssen gewinnen"


# ---------- Linien-Analyse ----------

def _line_img():
    img = np.full((200, 320, 3), 0.5, np.float32)
    img[60:62, 40:280] = 0.1          # dunkle Linie, waagrecht, 2 px
    img[100:220, 150:152] = 0.9       # helle Linie, senkrecht (bis Bildrand)
    return img


def test_lines_detect_dark_and_light():
    from ref2ui import lines
    found = lines.detect(_line_img())
    dark = [l for l in found if l["kind"] == "dark"]
    light = [l for l in found if l["kind"] == "light"]
    assert dark and light
    d = max(dark, key=lambda l: l["length"])
    x, y, w, h = lines.bbox(d)
    assert abs(y - 60) <= 2 and w >= 220 and d["straight"]
    l = max(light, key=lambda l: l["length"])
    x, y, w, h = lines.bbox(l)
    assert abs(x - 150) <= 2 and h >= 80
    assert d["id"].startswith("d") and l["id"].startswith("l")


def test_lines_deterministic_and_overlays(tmp_path):
    from ref2ui import lines
    a, da = lines.analyze(_line_img(), tmp_path / "a")
    b, db = lines.analyze(_line_img(), tmp_path / "b")
    assert a == b
    assert (tmp_path / "a" / "overview.png").exists() and da["tiles"]
    assert (tmp_path / "a" / da["tiles"][0]["file"]).exists()


def test_lines_resolve_scene_and_uncovered():
    from ref2ui import lines
    found = lines.detect(_line_img())
    d = max((l for l in found if l["kind"] == "dark"), key=lambda l: l["length"])
    scene = {"nodes": [{"id": "sep", "kind": "divider", "box": [20, 50, 280, 10], "parent": None, "z": 1, "line": d["id"]},
                       {"id": "x", "kind": "divider", "box": [0, 0, 5, 5], "parent": None, "z": 1, "line": "d999"}]}
    assert [u for u in lines.uncovered(found, {"nodes": []}) if u["id"] == d["id"]]
    used, missing = lines.resolve_scene(scene, found)
    assert used == [d["id"]] and missing == ["d999"]
    x, y, w, h = scene["nodes"][0]["box"]
    assert x == 20 and x + w == 300          # Länge: Vereinigung mit der Szenen-Box
    assert 57 <= y <= 61 and h <= 6          # Lage und Dicke aus der Messung
    assert not [u for u in lines.uncovered(found, scene) if u["id"] == d["id"]]


def test_components_matte_exact():
    """Farbe und Deckung gegen den Untergrund: zusammengesetzt ergibt sich wieder das beobachtete Bild."""
    from ref2ui import components
    rng = np.random.default_rng(3)
    bg = rng.random((20, 30, 3)).astype(np.float32)
    obs = bg.copy()
    obs[5:15, 8:22] = rng.random((10, 14, 3)).astype(np.float32)
    fg, a = components.matte(obs, bg)
    back = a[..., None] * fg + (1 - a[..., None]) * bg
    assert np.abs(back - obs)[a > 0].max() < 2e-3
    assert a[0, 0] == 0 and a[5:15, 8:22].mean() > 0.9


def test_components_share_identical_cards():
    """Zwei gleiche Karten auf glattem Grund: exakte Zerlegung, eine geteilte Textur, fast verlustfrei."""
    from ref2ui import components
    H, W = 120, 260
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ref = np.dstack([0.10 + 0.0004 * xx, 0.08 + 0.0 * xx, 0.16 + 0.0005 * yy]).astype(np.float32)
    card = np.zeros((60, 80, 3), np.float32)
    card[:] = (0.55, 0.15, 0.25)
    card[:3] = card[-3:] = card[:, :3] = card[:, -3:] = (0.95, 0.5, 0.6)
    card[10:20, 10:70] = (0.2, 0.05, 0.1)
    for x in (30, 150):
        ref[30:90, x:x + 80] = card
    nodes = [{"id": f"card-{i}", "kind": "panel", "box": [x, 30, 80, 60], "parent": None, "z": 1, "component": "Card", "variant": "red"}
             for i, x in enumerate((30, 150))]
    scene = {"version": 1, "image": {"width": W, "height": H}, "nodes": nodes}
    params = {n["id"]: dict(zip("xywh", n["box"])) for n in nodes}
    plate = components.component_plate(ref, scene, params)
    layers, exact = components.decompose(ref, plate, scene, params)
    assert components.fidelity(ref, exact)["fidelity"] > 0.999
    textures = components.share(layers)
    assert len(textures) == 1 and len(textures[0]["uses"]) == 2
    img = components.assemble(plate, layers, textures)
    assert components.fidelity(ref, img)["fidelity"] > 0.995


def test_components_veil_and_clip():
    """Zwei gleiche Karten, die untere unter einem Schleier und am Scroll-Rand abgeschnitten:
    Der Schleier wird als Verlauf gemessen, beide Karten teilen eine Textur, nichts wird über den Schnitt gemalt."""
    from ref2ui import components
    H, W = 240, 200
    rng = np.random.default_rng(3)
    ref = np.zeros((H, W, 3), np.float32)
    ref[:] = (0.12, 0.10, 0.20)
    card = np.zeros((90, 120, 3), np.float32)
    card[:] = (0.25, 0.45, 0.75)
    card[:4] = card[-4:] = card[:, :4] = card[:, -4:] = (0.9, 0.95, 1.0)
    card += rng.uniform(-0.12, 0.12, card.shape).astype(np.float32) * (np.arange(120)[None, :, None] % 7 < 3)
    card = np.clip(card, 0, 1)
    ref[20:110, 40:160] = card
    ref[130:220, 40:160] = card
    color = np.array([0.03, 0.02, 0.06], np.float32)
    alpha = np.clip((np.arange(H) - 140) / 60.0, 0, 1).astype(np.float32)[:, None, None]
    ref = ((1 - alpha) * ref + alpha * color).astype(np.float32)
    ref[200:] = (0.3, 0.3, 0.3)                    # unter dem Scroll-Bereich: etwas anderes, darf nicht übermalt werden
    nodes = [{"id": "list", "kind": "group", "box": [0, 0, 200, 200], "parent": None, "z": 1, "clip": True},
             {"id": "card-a", "kind": "panel", "box": [40, 20, 120, 90], "parent": "list", "z": 1, "component": "Card", "variant": "blue"},
             {"id": "card-b", "kind": "panel", "box": [40, 130, 120, 90], "parent": "list", "z": 1, "component": "Card", "variant": "blue"},
             {"id": "veil", "kind": "slot", "slot_kind": "effect", "veil": "down", "box": [0, 135, 200, 65], "parent": "list", "z": 5}]
    scene = {"version": 1, "image": {"width": W, "height": H}, "nodes": nodes}
    params = {n["id"]: dict(zip("xywh", n["box"])) for n in nodes}
    plate = components.component_plate(ref, scene, params)
    layers, exact = components.decompose(ref, plate, scene, params)
    assert components.fidelity(ref, exact)["fidelity"] > 0.999
    veil = next(l for l in layers if l["id"] == "veil")["veil"]
    rows = np.arange(135, 200)
    want = np.clip((rows - 140) / 60.0, 0, 1)
    assert np.abs(veil["alpha"] - want).max() < 0.08
    assert np.abs(veil["color"] - color).max() < 0.05
    textures = components.share(layers)
    cards = [t for t in textures if t["component"] == "Card"]
    assert len(cards) == 1 and len(cards[0]["uses"]) == 2
    img = components.assemble(plate, layers, textures)
    assert np.abs(img[200:] - ref[200:]).max() < 0.02     # Schnitt eingehalten


def test_components_compensate_restores_under_soft_layer():
    """Eine einmalige Fläche gleicht aus, was eine halbdurchsichtige Ebene darüber nicht trifft."""
    from ref2ui import components
    ref = np.full((20, 20, 3), 0.5, np.float32)
    ref[5:15, 5:15] = (0.6, 0.4, 0.5)
    base = {"id": "base", "kind": "panel", "box": [0, 0, 20, 20]}
    soft = {"id": "soft", "kind": "panel", "box": [5, 5, 15, 15]}
    tb = {"name": "Base", "rgb": np.full((20, 20, 3), 0.5, np.float32), "a": np.ones((20, 20), np.float32),
          "uses": [{"id": "base", "x": 0, "y": 0, "w": 20, "h": 20}]}
    ts = {"name": "Soft", "rgb": np.full((10, 10, 3), 0.9, np.float32), "a": np.full((10, 10), 0.2, np.float32),
          "uses": [{"id": "soft", "x": 5, "y": 5, "w": 10, "h": 10}, {"id": "soft2", "x": 99, "y": 99, "w": 10, "h": 10}]}
    components.compensate(ref, [base, soft], [tb, ts])
    img = components.assemble(np.zeros_like(ref), [base, soft], [tb, ts])
    assert np.abs(img - ref).max() < 0.01
