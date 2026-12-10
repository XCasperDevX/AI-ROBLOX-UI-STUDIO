"""Nachbau allein aus spec.json (ref2ui/spec_build.py) und Vermessung der Texte (ref2ui/analyze.py)."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

pytest.importorskip("cv2")                       # ref2ui misst mit OpenCV (wie test_ref2ui_spec)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ref2ui import analyze as A  # noqa: E402
from ref2ui import spec as S  # noqa: E402
from ref2ui import spec_build as SB  # noqa: E402
from tests.test_ref2ui_layers import synthetic_capsule  # noqa: E402
from tests.test_ref2ui_spec import synthetic_plate  # noqa: E402


def small_spec():
    bar, _ = synthetic_capsule()
    plate = synthetic_plate()
    bsp, psp = S.measure(bar, kind="bar"), S.measure(plate, kind="panel")
    bh, bw = bar.shape[:2]
    return {"version": 1, "source": {"size": [400, 300]},
            "components": {"Panel": {"component": "Panel", "variant": "", "size": [220, 160], "spec": psp, "status": "beschrieben"},
                           "bar-a": {"component": "ProgressBar", "variant": "", "size": [bw, bh], "spec": bsp, "status": "beschrieben"}},
            "instances": [
                {"id": "panel", "parent": None, "z": 1, "order": 0, "box": [40, 30, 220, 160], "component": "Panel", "spec": "Panel", "value": None},
                {"id": "panel-bar", "parent": "panel", "z": 2, "order": 1, "box": [50, 120, bw, bh], "component": "ProgressBar", "spec": "bar-a", "value": 0.3},
                {"id": "fade", "parent": None, "z": 5, "order": 4, "box": [40, 200, 220, 60], "component": "Veil",
                 "veil": {"color": "#0B0715", "direction": "down", "alpha_0_at": 10.0, "alpha_1_at": 50.0}}],
            "texts": [{"id": "panel-title", "parent": "panel", "z": 3, "order": 2, "box": [60, 40, 120, 30], "text": "UNITS", "align": "left",
                       "font": {"family": "Montserrat", "role": "heavy"}, "color": "#F0F0FF", "ink_box": [62, 44, 110, 21],
                       "outline": {"color": "#100020", "thickness": 2}, "gradient": {"top": "#FFFFFF", "bottom": "#D0C0FF"},
                       "shadow": {"dy": 3, "color": "#05000A"}}],
            "images": [{"id": "panel-icon", "parent": "panel", "z": 3, "order": 3, "box": [200, 40, 40, 40], "slot": "icon", "description": "Schwert"}]}


def find(node, nid):
    if node.get("id") == nid:
        return node
    for c in node.get("children", []):
        r = find(c, nid)
        if r:
            return r
    return None


def test_build_from_spec_only(tmp_path):
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(small_spec()))
    out = tmp_path / "out"
    res = SB.build(sp, out, name="SmallSpec", render=False, log=lambda *_: None, components=False)   # gewöhnliche Knoten, nur der Balken ist Komponente
    doc = json.loads((out / "SmallSpec.rui.json").read_text())
    design = json.loads((out / "design" / "SmallSpec.design.json").read_text())
    assert res["components"] == ["ProgressBar"] and doc["imports"] == ["design/SmallSpec.design.json"]
    # jede Textur ist aus der Spez gezeichnet und liegt als Datei vor
    for a in doc["assets"]:
        assert a["source"]["generatedBy"] == "ref2ui/spec_build" and (out / a["source"]["file"]).exists()
    # Balken = Komponenten-Instanz mit Wert; in der Definition hängen Breite der Füllung und Lage des Glanzes am Wert
    bar = find(doc["root"], "panel-bar")
    assert bar["component"]["name"] == "ProgressBar" and bar["component"]["props"]["value"] == 0.3
    comp = design["components"]["ProgressBar"]
    fill = find(comp["root"], "fill")
    assert fill["properties"]["Size"]["value"][0] == {"$input": "value"} and fill["properties"]["ScaleType"]["value"] == "Slice"
    # Text: Kontur, Verlauf und Schatten aus der Spez
    title = find(doc["root"], "panel-title")
    assert [c["className"] for c in title["children"]] == ["UIStroke", "UIGradient"] and title["children"][0]["properties"]["Thickness"] == 2
    assert find(doc["root"], "panel-title-shadow") is not None
    assert find(doc["root"], "panel-icon")["attributes"]["RuiSlot"] == "icon"
    assert find(doc["root"], "fade-gradient")["properties"]["Transparency"]["keypoints"][0]["value"] == 1.0
    # gültiges Dokument, und der React-Export macht aus dem Balken eine Komponente mit Eingabe value
    v = subprocess.run([sys.executable, os.path.join(ROOT, "schema", "validate.py"), str(out / "SmallSpec.rui.json")], capture_output=True, text=True)
    assert v.returncode == 0, v.stdout[-800:]
    e = subprocess.run([sys.executable, os.path.join(ROOT, "export", "react-luau", "export_react_luau.py"), str(out / "SmallSpec.rui.json"),
                        "--out", str(out / "react")], capture_output=True, text=True)
    assert e.returncode == 0, e.stdout[-800:]
    lua = (out / "react" / "_Design" / "ProgressBar.luau").read_text()
    assert "UDim2.new(value, " in lua and "local value = if props.value ~= nil then props.value else 0.5" in lua
    app = (out / "react" / "SmallSpec" / "App.luau").read_text()
    assert "e(Design.Components.ProgressBar, {" in app and "value = 0.3," in app
    # eingesetzt (für Renderer): Breite der Füllung = Wert
    flat = SB.resolved(doc, out / "SmallSpec.rui.json")
    assert find(flat["root"], "panel-bar-fill")["properties"]["Size"]["value"][0] == 0.3


def test_bar_layers_do_not_depend_on_value():
    bar, _ = synthetic_capsule()
    sp = S.measure(bar, kind="bar")
    by, groups = SB.bar_groups({"a": {"spec": sp}})
    lay = SB.bar_layers(sp, groups[0])
    other = SB.bar_layers(dict(sp, value=0.2), groups[0])
    assert np.allclose(lay["fill"], other["fill"]) and np.allclose(lay["track"], other["track"])
    X0, XW = lay["geom"]["area"]
    f = lay["geom"]["fill"]
    assert lay["fill"].shape[1] == XW + f["offset"]              # bei Wert 1 hat die Füllung ihre natürliche Breite
    assert lay["fill"][int(sp["capsule"]["yc"]), f["slice"][0] + 2, 3] > 250 and lay["fill"][0, 0, 3] < 1
    assert 0 < f["min"] < 0.3 and 0.8 < lay["geom"]["max"] < 1


def test_text_measure_finds_ink_outline_and_gradient():
    img = Image.new("RGBA", (260, 90), (120, 60, 170, 255))
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=44)
    d.text((30, 16), "UNITS", font=font, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(10, 0, 20, 255))
    a = np.asarray(img).astype(np.float32)
    white = a[..., :3].min(-1) > 128
    yy, xx = np.where(white)
    x0, y0, x1, y1 = xx.min(), yy.min(), xx.max() + 1, yy.max() + 1          # Tinte ohne Kontur
    ys = np.arange(90)[:, None]
    a[..., 2] = np.where(white, 255 - (ys - y0) * 2.0, a[..., 2])           # Verlauf in den Zeichen: oben weiss, unten gelblich
    r = A.text_measure(a, [x0 - 6, y0 - 6, x1 - x0 + 12, y1 - y0 + 12])
    bx, by, bw, bh = r["ink_box"]
    assert abs(bx - x0) <= 2 and abs(by - y0) <= 2 and abs(bw - (x1 - x0)) <= 3 and abs(bh - (y1 - y0)) <= 3
    assert 2 <= r["outline"]["thickness"] <= 4 and r["outline"]["color"].upper().startswith("#0")
    assert r["gradient"]["top"] != r["gradient"]["bottom"] and "shadow" not in r
    # dunkle Schrift auf heller Fläche: keine Kontur
    img2 = Image.new("RGBA", (200, 60), (240, 240, 245, 255))
    ImageDraw.Draw(img2).text((20, 14), "#tank", font=ImageFont.load_default(size=28), fill=(15, 5, 30, 255))
    r2 = A.text_measure(np.asarray(img2).astype(np.float32), [12, 8, 150, 44])
    assert r2["color"].upper() < "#40" and "outline" not in r2


def card_spec():
    """Zwei gleiche Karten (zwei Varianten) mit Titel, Balken und Bild; der zweiten fehlt der Untertitel."""
    sp = small_spec()
    psp = sp["components"]["Panel"]["spec"]
    sp["components"] = {"Card-a": {"component": "Card", "variant": "a", "size": [220, 160], "spec": psp},
                        "Card-b": {"component": "Card", "variant": "b", "size": [220, 160], "spec": psp},
                        "bar-a": sp["components"]["bar-a"]}
    bw, bh = sp["components"]["bar-a"]["size"]
    sp["source"] = {"size": [520, 220]}
    inst, texts, images = [], [], []
    for k, (cid, x, tex, title, col) in enumerate([("card-one", 20, "Card-a", "ALPHA", "#FFD070"), ("card-two", 270, "Card-b", "BETA", "#70C0FF")]):
        inst.append({"id": cid, "parent": None, "z": 1, "order": 10 * k, "box": [x, 20, 220, 160], "component": "Card", "variant": tex[-1], "spec": tex})
        inst.append({"id": cid + "-bar", "parent": cid, "z": 2, "order": 10 * k + 3, "box": [x + 10, 110, bw, bh], "component": "ProgressBar",
                     "spec": "bar-a", "value": 0.2 + 0.5 * k})
        texts.append({"id": cid + "-title", "parent": cid, "z": 2, "order": 10 * k + 1, "box": [x + 20, 30, 120, 30], "text": title, "align": "left",
                      "font": {"family": "Montserrat", "role": "heavy"}, "color": col, "ink_box": [x + 22, 34, 90 + 10 * k, 21]})
        images.append({"id": cid + "-icon", "parent": cid, "z": 2, "order": 10 * k + 2, "box": [x + 160, 30, 40, 40], "slot": "icon", "description": "Schwert"})
    texts.append({"id": "card-one-sub", "parent": "card-one", "z": 3, "order": 5, "box": [40, 70, 100, 16], "text": "common", "align": "left",
                  "font": {"family": "Montserrat", "role": "soft"}, "color": "#909090", "ink_box": [42, 72, 60, 12]})
    sp.update(instances=inst, texts=texts, images=images)
    return sp


def test_components_from_spec(tmp_path):
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(card_spec()))
    out = tmp_path / "out"
    res = SB.build(sp, out, name="Cards", render=False, log=lambda *_: None)
    assert res["components"] == ["Card", "ProgressBar"]
    doc = json.loads((out / "Cards.rui.json").read_text())
    comp = json.loads((out / "design" / "Cards.design.json").read_text())["components"]["Card"]
    ins = comp["inputs"]
    # was sich je Instanz unterscheidet, ist eine Eingabe; der Balken ist eine Komponente in der Komponente
    assert {"texture", "titleText", "titleColor", "barValue", "barTrack", "barFill", "showSub", "subText", "iconImage"} <= set(ins)
    assert ins["showSub"] == {"type": "boolean", "default": True, "description": "sub zeigen"} or ins["showSub"]["default"] is True
    bar = find(comp["root"], "bar")
    assert bar["component"] == {"name": "ProgressBar", "props": {k: {"$input": "bar" + k.capitalize()} for k in bar["component"]["props"]}}
    assert find(comp["root"], "title")["properties"]["TextColor3"] == {"$input": "titleColor"}
    one, two = find(doc["root"], "card-one"), find(doc["root"], "card-two")
    assert "children" not in one and one["component"]["name"] == "Card"
    p1, p2 = one["component"]["props"], two["component"]["props"]
    assert (p1["titleText"], p2["titleText"], p1["barValue"], p2["barValue"]) == ("ALPHA", "BETA", 0.2, 0.7)
    assert p1["texture"]["asset"] != p2["texture"]["asset"] and p2["showSub"] is False and "showSub" not in p1
    assert p1["titleColor"] == {"$type": "Color3", "value": "#FFD070"}
    v = subprocess.run([sys.executable, os.path.join(ROOT, "schema", "validate.py"), str(out / "Cards.rui.json")], capture_output=True, text=True)
    assert v.returncode == 0, v.stdout[-800:]
    # eingesetzt: Karte zwei zeigt ihren Text, ihren Wert, und der fehlende Untertitel ist unsichtbar
    flat = SB.resolved(doc, out / "Cards.rui.json")
    assert find(flat["root"], "card-two-title")["properties"]["Text"] == "BETA"
    assert find(flat["root"], "card-two-bar-fill")["properties"]["Size"]["value"][0] == 0.7
    assert find(flat["root"], "card-two-sub")["properties"]["Visible"] is False
    e = subprocess.run([sys.executable, os.path.join(ROOT, "export", "react-luau", "export_react_luau.py"), str(out / "Cards.rui.json"),
                        "--out", str(out / "react")], capture_output=True, text=True)
    assert e.returncode == 0, e.stdout[-800:]
    lua = (out / "react" / "_Design" / "Card.luau").read_text()
    assert "local Comp_ProgressBar = require(script.Parent.ProgressBar)" in lua and "e(Comp_ProgressBar, {" in lua
    assert "value = barValue," in lua and "track = barTrack," in lua and "Text = titleText," in lua and "Visible = showSub," in lua
    app = (out / "react" / "Cards" / "App.luau").read_text()
    assert app.count("e(Design.Components.Card, {") == 2 and 'titleText = "BETA",' in app
    assert 'texture = Assets["spec-card-b"],' in app                         # Content-Eingaben reisen als URI-Text
    # ohne Komponenten (--flat) bleiben die Karten gewöhnliche Knoten mit Kindern
    res2 = SB.build(sp, tmp_path / "flat", name="Cards", render=False, log=lambda *_: None, components=False)
    assert res2["components"] == ["ProgressBar"]
