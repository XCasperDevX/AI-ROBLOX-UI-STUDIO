"""Ausbaustufe 11 (Juice): effects[] werden zu Animationen, countUp, playSound/haptic, Ton-Satz der
Design-Datei (Klick-Ton fuer Knopf-Komponenten), V16 und W23."""
import copy
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "schema"))
import rui_core as core  # noqa: E402
import effects  # noqa: E402
from test_design_system import game, with_component  # noqa: E402,F401

SHOP = os.path.join(ROOT, "schema", "examples", "shop-ui.json")
LUNE = core.lune_path()


def shop():
    return json.load(open(SHOP, encoding="utf-8"))


def juicy():
    d = shop()
    d["effects"] = [
        {"effect": "press", "target": "buy-btn"},
        {"effect": "pop", "target": "shop-container", "trigger": "mount"},
        {"effect": "shine", "target": "buy-btn"},
        {"effect": "shake", "target": "coin-balance", "id": "coins-shake"},
    ]
    d["assets"].append({"id": "snd-buy", "kind": "sound", "source": {"uri": "rbxassetid://12222"}})
    d["actions"] += [{"id": "buy-sound", "kind": "playSound", "sound": "snd-buy", "volume": 0.4},
                     {"id": "buy-buzz", "kind": "haptic", "strength": "medium"}]
    buy = find(d, "buy-btn")
    buy["events"]["Activated"] = ["buy-sound", "buy-buzz", *buy["events"]["Activated"]]
    find(d, "coin-balance")["properties"]["Text"]["countUp"] = 0.6
    return d


def find(d, nid):
    stack = list(d["screens"])
    while stack:
        n = stack.pop()
        if n["id"] == nid:
            return n
        stack += n.get("children", [])
    raise KeyError(nid)


def write(tmp_path, d):
    """Dokumente muessen im Repo liegen (rui_core.resolve): out/test-juice/<testname>.json"""
    p = os.path.join(ROOT, "out", "test-juice", tmp_path.name + ".json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return p


def test_expand_press_pop_shine():
    d = juicy()
    out, errs = effects.expand(d, None)
    assert errs == []
    ids = {a["id"] for a in out["animations"]}
    assert {"fx-press-buy-btn", "fx-pop-shop-container", "fx-shine-buy-btn", "coins-shake"} <= ids
    btn = find(out, "buy-btn")
    assert any(c["className"] == "UIScale" for c in btn["children"])
    assert any(c["className"] == "Frame" and c["name"].startswith("FxShine") for c in btn["children"])
    press = next(a for a in out["animations"] if a["id"] == "fx-press-buy-btn")
    assert press["trigger"] == {"event": "MouseButton1Down", "node": "buy-btn"}
    assert "effects" not in d or d is not out  # Eingabe bleibt unveraendert
    assert not any(c["className"] == "UIScale" for c in find(d, "buy-btn")["children"])


def test_no_effects_same_object():
    d = shop()
    out, errs = effects.expand(d, None)
    assert out is d and errs == []


def test_validate_ok(tmp_path):
    r = core.validate(write(tmp_path, juicy()))
    assert r["ok"], r["errors"]


def test_v16_errors(tmp_path):
    d = shop()
    d["effects"] = [{"effect": "press", "target": "shop-container"},
                    {"effect": "pop", "target": "item-card"},
                    {"effect": "pop", "target": "nope"}]
    find(d, "item-price")["properties"]["Text"]["countUp"] = 0.5
    errs = core.validate(write(tmp_path, d))["errors"]
    text = "\n".join(errs)
    assert "press braucht" in text and "repeat" in text and "nope" in text, text
    assert all(e.startswith("V16") for e in errs), errs


def test_v16_countup_on_item_field(tmp_path):
    d = shop()
    find(d, "item-price")["properties"]["Text"]["countUp"] = 0.5
    errs = core.validate(write(tmp_path, d))["errors"]
    assert any(e.startswith("V16") and "countUp" in e for e in errs), errs


def test_play_sound_needs_sound_asset(tmp_path):
    d = shop()
    d["actions"].append({"id": "s", "kind": "playSound", "sound": "icon-coin"})
    d["actions"].append({"id": "t", "kind": "playSound", "sound": "click"})
    errs = core.validate(write(tmp_path, d))["errors"]
    assert any("nicht sound" in e for e in errs) and any("'click'" in e for e in errs), errs


def test_w23_long_wait(tmp_path):
    d = shop()
    anim = next(a for a in d["animations"] if a["id"] == "anim-close")
    anim["tween"]["time"] = 0.8
    r = core.validate(write(tmp_path, d))
    assert any(w.startswith("W23") and "close-btn" in w for w in r["warnings"]), r["warnings"]


def test_react_export(tmp_path):
    r = core.export(write(tmp_path, juicy()), "react-luau", "out/test-juice/react")
    app = open(os.path.join(ROOT, r["out"], "App.luau"), encoding="utf-8").read()
    assert "local coinsShown = Runtime.useCountUp(React, coins, 0.6)" in app
    assert 'Runtime.format("{value} Coins", coinsShown)' in app
    assert 'Runtime.playSound(Assets["snd-buy"], 0.4)' in app
    assert 'Runtime.haptic("medium", 0.08)' in app
    assert '"fx-press-buy-btn"' in app and "MouseButton1Down" in app


def test_luau_export(tmp_path):
    r = core.export(write(tmp_path, juicy()), "luau", "out/test-juice/luau")
    app = open(os.path.join(ROOT, r["out"], "App.luau"), encoding="utf-8").read()
    assert '{ from = "coins", name = "coins__shown1", duration = 0.6 },' in app
    assert 'S.coins__shown1' in app
    assert 'Runtime.playSound(Assets["snd-buy"], 0.4)' in app


def test_design_sounds_click(game):  # noqa: F811
    with_component(game)
    dp = game / "design" / "game.design.json"
    d = json.loads(dp.read_text(encoding="utf-8"))
    d["sounds"] = {"click": "rbxassetid://111", "purchase": "rbxassetid://222"}
    dp.write_text(json.dumps(d), encoding="utf-8")
    p = game / "ui" / "shop.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["actions"].append({"id": "buy-sfx", "kind": "playSound", "sound": "purchase"})
    p.write_text(json.dumps(doc), encoding="utf-8")
    merged, errs = core._design().resolve(copy.deepcopy(doc), str(p))
    assert errs == []
    assets = {a["id"]: a for a in merged["assets"]}
    assert assets["sound-click"]["source"]["uri"] == "rbxassetid://111"
    assert assets["sound-purchase"]["kind"] == "sound"
    assert next(a for a in merged["actions"] if a["id"] == "buy-sfx")["sound"] == "sound-purchase"
    assert find(merged, "buy-btn")["events"]["Activated"][0] == "sfx-click"
    r = core.validate(str(p))
    assert r["ok"], r["errors"]


@pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")
def test_exports_compile(tmp_path):
    src = write(tmp_path, juicy())
    paths = []
    for fmt in ("react-luau", "luau"):
        r = core.export(src, fmt, f"out/test-juice/compile-{fmt}")
        paths += [os.path.join(ROOT, r["out"], f) for f in r["files"] if f.endswith(".luau")]
    paths.append(os.path.join(ROOT, "export", "luau", "Mount.luau"))
    res = subprocess.run([LUNE, "run", "tests/luau/compile_check.luau", *paths], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stdout[-3000:] + res.stderr[-2000:]
