"""Vision-Hilfen: Bildgrösse, Mark-Grid, Zoom, Teilbereiche und die API-Schleife mit einem Schein-Client."""
import io
import json
from types import SimpleNamespace as NS

from PIL import Image

from ref2ui import vision, vision_aids as va


def test_resized_size_tiers():
    assert va.resized_size(1920, 1080, *va.TIERS["standard"]) == (1456, 819)
    assert va.resized_size(1920, 1080, *va.TIERS["high"]) == (1920, 1080)
    assert va.tier_for("claude-opus-5-5") == "high"
    w, h = va.resized_size(3840, 2160, *va.TIERS["high"])
    assert w < 3840 and abs(w / h - 16 / 9) < 0.01


def test_fit_and_scale_back():
    im = Image.new("RGB", (3840, 2160))
    small, f = va.fit_for_model(im, "claude-opus-5-5")
    assert f > 1 and small.size[0] * f == 3840
    sc = {"image": {"width": small.size[0], "height": small.size[1]}, "ignore": [],
          "nodes": [{"id": "a", "box": [100, 50, 200, 100]}]}
    out = va.scale_scene(sc, f, 3840, 2160)
    assert out["image"] == {"width": 3840, "height": 2160}
    assert abs(out["nodes"][0]["box"][0] - 100 * f) <= 1


def test_mark_grid_and_zoom():
    im = Image.new("RGB", (400, 300), (40, 40, 40))
    g = va.mark_grid(im, step=100)
    assert g.size == im.size and g.getpixel((100, 150)) != (40, 40, 40)
    z = va.zoom_crop(im, [50, 50, 40, 20], max_side=400)
    assert z.size == (320, 160)  # höchstens 8-fach
    assert va._col(0) == "A" and va._col(27) == "AB"


def test_regions_merge_offsets():
    base = {"nodes": [{"id": "head", "kind": "group", "box": [0, 0, 400, 100], "parent": None, "z": 0},
                      {"id": "body", "kind": "group", "box": [0, 120, 400, 300], "parent": None, "z": 0}]}
    regs = va.regions(base, 400, 500)
    assert [r["id"] for r in regs] == ["head", "body"]
    part = {"nodes": [{"id": "body", "kind": "group", "box": [0, 0, 1, 1], "parent": None, "z": 0},
                      {"id": "title", "kind": "text", "box": [20, 10, 100, 30], "parent": None, "z": 1}]}
    m = va.merge_region(base, part, regs[1])
    t = next(n for n in m["nodes"] if n["id"] == "title")
    assert t["parent"] == "body" and t["box"][1] == 10 + regs[1]["box"][1]
    assert next(n for n in m["nodes"] if n["id"] == "body")["box"] == [0, 120, 400, 300]


def _scene(w, h, nodes):
    return {"version": 1, "image": {"width": w, "height": h}, "font_family": "Merriweather", "ignore": [],
            "background": {"description": "dunkel", "protected": False}, "nodes": nodes}


class FakeClient:
    """Erster Aufruf ruft zoom auf, danach kommt je Durchgang eine Szene."""
    def __init__(self, w, h):
        self.calls = []
        self.w, self.h = w, h
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if len(self.calls) == 1:
            return NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="zoom",
                                                          input={"x": 10, "y": 10, "w": 50, "h": 30})])
        nodes = [{"id": "panel", "kind": "group", "box": [10, 10, 200, 100], "parent": None, "z": 0},
                 {"id": "title", "kind": "text", "box": [20, 20, 80, 20], "parent": "panel", "z": 1, "text": "Hi"}]
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(_scene(self.w, self.h, nodes)))])


def test_run_api_with_zoom_loop():
    im = Image.new("RGB", (320, 200), (30, 30, 30))
    buf = io.BytesIO(); im.save(buf, format="PNG")
    fc = FakeClient(320, 200)
    sc = vision.run_api(buf.getvalue(), 320, 200, client=fc)
    assert [n["id"] for n in sc["nodes"]] == ["panel", "title"]
    first = fc.calls[0]
    assert first["tools"][0]["name"] == "zoom" and "tool_choice" not in first
    assert sum(1 for b in first["messages"][0]["content"] if b["type"] == "image") == 2  # Bild + Mark-Grid
    # zweiter Aufruf enthält das Zoom-Ergebnis als Bild im tool_result
    tr = next(b for m in fc.calls[1]["messages"] if m["role"] == "user" for b in m["content"]
              if isinstance(b, dict) and b["type"] == "tool_result")
    assert tr["type"] == "tool_result" and tr["content"][0]["type"] == "image"
    assert len(fc.calls) == 4  # layout (mit Zoom: 2) + components + details


def test_refine_keeps_best_and_stops(tmp_path):
    from ref2ui import refine
    out = tmp_path / "run"
    (out / "work").mkdir(parents=True)
    Image.new("RGB", (320, 200)).save(out / "reference.png")
    Image.new("RGB", (320, 200)).save(out / "compare.png")
    nodes = [{"id": "panel", "kind": "group", "box": [10, 10, 200, 100], "parent": None, "z": 0}]
    (out / "work" / "scene.json").write_text(json.dumps(_scene(320, 200, nodes)))
    rep = lambda f, ok=True: {"gate": {"passed": ok}, "stages": {"score": {"ui": {"fidelity": f}}, "critic": []}}  # noqa: E731
    (out / "report.json").write_text(json.dumps(rep(0.90)))
    fids = iter([0.92, 0.91])

    def run(img, o, sf):
        r = rep(next(fids))
        import pathlib
        (pathlib.Path(o) / "work").mkdir(parents=True, exist_ok=True)
        (pathlib.Path(o) / "work" / "scene.json").write_text(pathlib.Path(sf).read_text())
        (pathlib.Path(o) / "report.json").write_text(json.dumps(r))
        for n in ("reference.png", "compare.png"):
            Image.new("RGB", (320, 200)).save(pathlib.Path(o) / n)
        return r

    class C:
        def __init__(self):
            self.messages = self

        def create(self, **kw):
            return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(_scene(320, 200, nodes)))])

    res = refine.refine("x.png", str(out), rounds=3, client=C(), run=run, log=lambda *a: None)
    assert res["ui_fidelity"] == 0.92 and res["best"].endswith("run-r1")
    assert [h["round"] for h in res["history"]] == [0, 1, 2]  # Runde 2 schlechter: Abbruch


def test_bake_text_places_ink_and_picks_font(tmp_path):
    import numpy as np
    from ref2ui import bake_text as bt
    W, H = 300, 80
    # Referenz: Text in EB Garamond 700, selbst gerendert (Test braucht kein fremdes Bild)
    ga = bt.glyph_alpha("Graphics", bt.families()["EBGaramond"], 700, (120, 30))
    ref = np.zeros((H, W, 3), np.float32) + 0.1
    plate = ref.copy()
    col = np.array([0.9, 0.7, 0.45], np.float32)
    ref[20:50, 40:160] = plate[20:50, 40:160] * (1 - ga[..., None]) + col * ga[..., None]
    scene = {"nodes": [{"id": "t", "kind": "text", "text": "Graphics", "bake_font": "auto", "box": [38, 18, 130, 34],
                        "parent": None, "z": 1}]}
    meas = {"t": {"ink": [40, 20, 120, 30], "color": "#E6B373"}}
    params = {"t": {"x": 38, "y": 18, "w": 130, "h": 34}}
    raster, info = bt.bake(ref, plate, scene, meas, params, tmp_path)
    assert info[0]["font"] == "EBGaramond" and info[0]["weight"] in (600, 700, 800)
    im = Image.open(tmp_path / "text-t.png")
    assert im.size == (130 * bt.SUPER, 34 * bt.SUPER) and im.mode == "RGBA"
    a = np.asarray(im)[..., 3]
    ys, xs = np.where(a > 60)
    assert abs(xs.min() / bt.SUPER - 2) <= 1 and abs(ys.min() / bt.SUPER - 2) <= 1  # Tinte bei (40,20) relativ zu (38,18)


def test_decor_line_and_fit_sprite(tmp_path):
    import numpy as np
    import pytest
    pytest.importorskip("cv2")  # slots.py braucht OpenCV (wie test_ref2ui_units)
    from ref2ui import slots
    ref = np.zeros((20, 200, 3), np.float32) + 0.1
    plate = ref.copy()
    ref[9:12, 20:180] = [0.9, 0.7, 0.3]
    m = slots._decor_line(ref, plate, (0, 0, 200, 20), "dünne goldene Linie, waagrecht", tmp_path / "l.png")
    assert m == "code-line"
    a = np.asarray(Image.open(tmp_path / "l.png"))[..., 3]
    assert a[10, 100] > 150 and a[2, 100] < 30
    assert slots._decor_line(ref, plate, (0, 0, 200, 20), "Steintextur", tmp_path / "x.png") is None
    sp = Image.new("RGBA", (100, 100)); sp.paste((255, 0, 0, 255), (30, 40, 70, 60))
    sp.save(tmp_path / "s.png")
    info = slots.fit_sprite(tmp_path / "s.png", (80, 20), tmp_path / "f.png")
    f = np.asarray(Image.open(tmp_path / "f.png"))[..., 3]
    ys, xs = np.where(f > 128)
    assert info["crop"] == [30, 40, 70, 60] and xs.min() == 20 and xs.max() == 59 and ys.min() == 0 and ys.max() == 19


def test_material_grain_and_stripes(tmp_path):
    import numpy as np
    import pytest
    pytest.importorskip("cv2")
    from ref2ui import material
    rng = np.random.default_rng(1)
    flat = np.zeros((60, 200, 3), np.float32) + 0.2
    noisy = flat + rng.normal(0, 0.03, flat.shape).astype(np.float32)
    noisy[30, :] = 0.9  # eine helle Linie darf das Korn kaum verändern (robust)
    m = np.ones((60, 200), bool)
    assert material.grain(flat, m)["amp"] < 0.002
    assert 0.015 < material.grain(noisy, m)["amp"] < 0.04
    img = np.zeros((20, 100, 3), np.float32)
    img[9] = [0.8, 0.6, 0.3]
    img[10] = [0.05, 0.05, 0.05]
    pr = material.stripe_profile(img, [0, 9, 100, 2])
    assert pr["axis"] == "y" and pr["start"] == 8 and pr["colors"][1] in ("#CC994C", "#CC994D") and pr["colors"][2] == "#0D0D0D"
    t = material.grain_tile(tmp_path / "g.png")
    from PIL import Image
    a = np.asarray(Image.open(t))
    assert a.shape == (256, 256, 4) and 40 < a[..., 3].mean() < 120


def test_prompts_pack_fits_sheet():
    from ref2ui import prompts
    items = [{"id": f"s{i}", "box": [0, 0, 250, 90]} for i in range(4)] + [{"id": "band", "box": [0, 0, 560, 58]}]
    placed, f = prompts.pack(items)
    assert len(placed) == 5 and f > 1
    rects = [r for _, r in placed]
    for i, a in enumerate(rects):
        assert a[0] >= prompts.MARGIN and a[0] + a[2] <= prompts.SHEET[0] - prompts.MARGIN and a[1] + a[3] <= prompts.SHEET[1] - prompts.MARGIN
        for b in rects[i + 1:]:
            assert a[0] + a[2] + prompts.GAP <= b[0] or b[0] + b[2] + prompts.GAP <= a[0] or a[1] + a[3] + prompts.GAP <= b[1] or b[1] + b[3] + prompts.GAP <= a[1]


def test_prompts_silhouette_finds_notch():
    import pytest
    pytest.importorskip("cv2")
    import numpy as np
    from ref2ui import prompts
    g = np.full((120, 200), 0.1, np.float32)
    g[30:90, 40:160] = 0.8
    g[30:40, 95:105] = 0.1  # Kerbe oben
    poly = prompts.silhouette(g, [40, 30, 120, 60])
    assert poly and len(poly) >= 6
    assert prompts.silhouette(np.full((120, 200), 0.1, np.float32), [40, 30, 120, 60]) is None


def test_cutout_icon_mattes_background(tmp_path):
    import pytest
    pytest.importorskip("cv2")
    import numpy as np
    from PIL import Image
    from ref2ui.slots import _cutout
    u8 = np.full((40, 40, 3), 30, np.uint8)
    u8[15:25, 15:25] = (230, 150, 40)
    _cutout(u8, (10, 10, 30, 30), tmp_path / "i.png", kind="icon")
    a = np.asarray(Image.open(tmp_path / "i.png"))
    assert a[10, 10, 3] == 255 and a[0, 0, 3] == 0
    _cutout(u8, (10, 10, 30, 30), tmp_path / "d.png", kind="decor")
    assert np.asarray(Image.open(tmp_path / "d.png"))[..., 3].min() == 255
