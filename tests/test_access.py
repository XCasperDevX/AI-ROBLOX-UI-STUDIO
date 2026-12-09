"""Ausbaustufe 12: Gamepad (Erreichbarkeit W24, Startauswahl V17), Tasten-Hinweise ($keyHint),
Fernseher (W26/W27), Touch-Ziele (W25), Vorschau mit langen Texten und Farbsehschwaeche."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
import rui_core as core  # noqa: E402

SHOP = os.path.join(ROOT, "schema", "examples", "shop-ui.json")
LUNE = core.lune_path()


def shop():
    return json.load(open(SHOP, encoding="utf-8"))


def find(d, nid):
    stack = list(d["screens"])
    while stack:
        n = stack.pop()
        if n["id"] == nid:
            return n
        stack += n.get("children", [])
    raise KeyError(nid)


def write(tmp_path, d):
    """Dokumente muessen im Repo liegen (rui_core.resolve)."""
    p = os.path.join(ROOT, "out", "test-access", tmp_path.name + ".json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return p


def with_hints():
    d = shop()
    d["gamepad"] = {"start": "buy-btn"}
    find(d, "buy-btn")["children"] += [
        {"id": "pad-hint", "className": "ImageLabel", "name": "PadHint",
         "properties": {"Image": {"$keyHint": {"gamepad": "ButtonA"}},
                        "Visible": {"$keyHint": {"gamepad": "ButtonA", "keyboard": "Return"}},
                        "BackgroundTransparency": 1,
                        "Size": {"$type": "UDim2", "value": [0, 36, 0, 36]},
                        "Position": {"$type": "UDim2", "value": [0, 8, 0.5, -18]}}},
        {"id": "key-hint", "className": "TextLabel", "name": "KeyHint",
         "properties": {"Text": {"$keyHint": {"keyboard": "Return"}}, "BackgroundTransparency": 1, "TextSize": 24,
                        "Size": {"$type": "UDim2", "value": [0, 80, 0, 36]},
                        "Position": {"$type": "UDim2", "value": [1, -88, 0.5, -18]}}},
    ]
    return d


def test_examples_have_no_errors_and_expected_warnings():
    r = core.validate(SHOP)
    assert r["ok"], r["errors"]
    warns = "\n".join(r["warnings"])
    assert "W25" in warns and "close-btn" in warns  # 40x40 auf phone
    assert "W26" in warns and "item-price" in warns  # 20 px auf dem Fernseher
    assert "W24" not in warns


def test_w24_unreachable_button(tmp_path):
    d = shop()
    # Weg testweise entfernt: vom Start (close-btn, oben) zeigen alle Richtungen auf sich selbst
    find(d, "close-btn")["properties"].update({f"NextSelection{x}": {"$type": "Ref", "node": "close-btn"}
                                               for x in ("Up", "Down", "Left", "Right")})
    r = core.validate(write(tmp_path, d))
    w24 = [w for w in r["warnings"] if w.startswith("W24")]
    assert w24 and "buy-btn" in w24[0], r["warnings"]


def test_v17_start_and_key_hints(tmp_path):
    d = shop()
    d["gamepad"] = {"start": "shop-container"}
    find(d, "title")["properties"]["Size"] = {"$keyHint": {"gamepad": "ButtonA"}}
    find(d, "coin-balance")["properties"]["Text"] = {"$keyHint": {"gamepad": "ButtonQ"}}
    errs = core.validate(write(tmp_path, d))["errors"]
    text = "\n".join(errs)
    assert "nicht auswaehlbar" in text and "Size" in text, text
    d["gamepad"] = {"start": "item-card"}
    errs = core.validate(write(tmp_path, d))["errors"]
    assert any("Liste" in e for e in errs), errs
    d["gamepad"] = {"start": "nope"}
    errs = core.validate(write(tmp_path, d))["errors"]
    assert any("nope" in e for e in errs), errs


def test_key_hints_validate(tmp_path):
    r = core.validate(write(tmp_path, with_hints()))
    assert r["ok"], r["errors"]


def test_react_export(tmp_path):
    r = core.export(write(tmp_path, with_hints()), "react-luau", "out/test-access/react")
    app = open(os.path.join(ROOT, r["out"], "App.luau"), encoding="utf-8").read()
    assert "local inputKind = Runtime.useInputKind(React)" in app
    assert 'Runtime.content(Runtime.keyHint(inputKind, { gamepad = "ButtonA" }, "image"))' in app
    assert 'Runtime.keyHint(inputKind, { keyboard = "Return" }, "text")' in app
    assert 'RUI_SelectStart"' in app


def test_luau_export(tmp_path):
    r = core.export(write(tmp_path, with_hints()), "luau", "out/test-access/luau")
    app = open(os.path.join(ROOT, r["out"], "App.luau"), encoding="utf-8").read()
    assert "App.usesInput = true" in app
    assert 'Runtime.keyHint(S.__input, { keyboard = "Return" }, "text")' in app
    assert '"__input"' in app and "RUI_SelectStart" in app


@pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")
def test_exports_compile(tmp_path):
    src = write(tmp_path, with_hints())
    paths = []
    for fmt in ("react-luau", "luau"):
        r = core.export(src, fmt, f"out/test-access/compile-{fmt}")
        paths += [os.path.join(ROOT, r["out"], f) for f in r["files"] if f.endswith(".luau")]
    paths += [os.path.join(ROOT, "export", "luau", "Mount.luau"), os.path.join(ROOT, "export", "navigator", "Core.luau")]
    res = subprocess.run([LUNE, "run", "tests/luau/compile_check.luau", *paths], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stdout[-3000:] + res.stderr[-2000:]


CAN_RENDER = any(os.path.isdir(os.path.join(ROOT, d, "node_modules", "playwright-core")) for d in ("e2e", "ai"))


@pytest.mark.skipif(not CAN_RENDER, reason="playwright-core fehlt (cd e2e && npm install)")
def test_render_tv_pseudo_vision(tmp_path):
    src = write(tmp_path, with_hints())
    r = core.render(src, ["tv", "phone"], pseudo=True, text_scale=1.3, vision="deuteranopia",
                    out_dir="out/test-access/render")
    assert [i["device"] for i in r["images"]] == ["tv", "phone"]
    for img in r["images"]:
        assert not img["errors"], img["errors"]
        assert os.path.exists(os.path.join(ROOT, img["out"]))
        assert any("deuteranopia" in x for x in img["log"])
    assert any("abgeschnitten" in x for x in r["images"][1]["log"]), r["images"][1]["log"]
    with pytest.raises(core.RuiError):
        core.render(src, ["tv"], vision="blau")
