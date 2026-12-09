"""Ausbaustufe 7: Export als reines Luau (ohne Pakete), gleiche Schnittstelle und gleicher Vertrag wie
der React-Export. Verhalten wird mit Lune geprueft (tests/luau/luau_export.spec.luau), falls installiert."""
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import rui_core as core  # noqa: E402
from test_design_system import game, with_component  # noqa: E402,F401

LUNE = core.lune_path()
OUT = "out/test-luau"


def contract_json(path):
    text = open(path, encoding="utf-8").read()
    return re.search(r"^-- contract-json: (.*)$", text, re.M).group(1)


@pytest.mark.parametrize("example", ["shop-ui", "inventory-ui"])
def test_no_packages_same_contract(example):
    lu = core.export(f"schema/examples/{example}.json", "luau", OUT + "/luau", debug_ids=True)
    rx = core.export(f"schema/examples/{example}.json", "react-luau", OUT + "/react")
    ldir, rdir = os.path.join(ROOT, lu["out"]), os.path.join(ROOT, rx["out"])
    assert "Mount.luau" in lu["files"]
    for f in lu["files"]:
        text = open(os.path.join(ldir, f), encoding="utf-8").read()
        assert "Packages" not in text and "require(React" not in text and "React.createElement" not in text, f
    assert contract_json(os.path.join(ldir, "Contract.luau")) == contract_json(os.path.join(rdir, "Contract.luau"))
    init = open(os.path.join(ldir, "init.luau"), encoding="utf-8").read()
    for api in ("function handle.update(", "function handle.patch(", "function handle.setTheme(", "function handle.unmount("):
        assert api in init


def test_design_components_expanded(game):  # noqa: F811
    with_component(game)
    res = core.export(str(game / "ui" / "shop.json"), "luau", into=str(game))
    out = os.path.join(str(game), json.loads((game / "rui.project.json").read_text())["exportDir"])
    assert not os.path.exists(os.path.join(out, "_Design")), "Luau-Export braucht kein _Design-Modul"
    app = open(os.path.join(out, "ShopUI", "App.luau"), encoding="utf-8").read()
    assert 'name = "BuyButton", id = "buy-btn"' in app and "Design.Components" not in app
    styles = open(os.path.join(out, "ShopUI", "Styles.luau"), encoding="utf-8").read()
    assert "theme-dark" in styles  # StyleSheets der Design-Datei stecken in Styles.luau
    assert res["format"] == "luau"


def run_spec(path):
    r = subprocess.run([LUNE, "run", "tests/luau/luau_export.spec.luau", path], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    return r


@pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")
def test_behavior_with_lune():
    lu = core.export("schema/examples/shop-ui.json", "luau", OUT + "/luau", debug_ids=True)
    r = run_spec(lu["out"])
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "7 Tests, 0 fehlgeschlagen" in r.stdout


@pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")
def test_behavior_with_design_component(game):  # noqa: F811
    with_component(game)
    core.export(str(game / "ui" / "shop.json"), "luau", into=str(game), debug_ids=True)
    out = os.path.join(str(game), json.loads((game / "rui.project.json").read_text())["exportDir"], "ShopUI")
    r = run_spec(out)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]


@pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")
def test_luau_export_compiles():
    paths = []
    for ex in ("shop-ui", "inventory-ui"):
        lu = core.export(f"schema/examples/{ex}.json", "luau", OUT + "/compile", debug_ids=True)
        paths += [os.path.join(ROOT, lu["out"], f) for f in lu["files"]]
    r = subprocess.run([LUNE, "run", "tests/luau/compile_check.luau", *paths], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout
