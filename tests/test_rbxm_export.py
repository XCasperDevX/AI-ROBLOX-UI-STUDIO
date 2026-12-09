"""Modelldatei-Export (.rbxm/.rbxmx) ueber Lune und Luau-Tests der React-Luau-Runtime.
Ohne Lune werden die Tests uebersprungen; die CI-Job "Luau (Lune)" installiert Lune."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
import rui_core as core  # noqa: E402

LUNE = core.lune_path()
pytestmark = pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")


def inspect(path):
    r = subprocess.run([LUNE, "run", "tests/luau/inspect_model.luau", path], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout.strip().splitlines()[-1])


def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n["children"])


@pytest.mark.parametrize("fmt", ["rbxm", "rbxmx"])
def test_shop_model(fmt):
    out = "out/test-rbxm"
    res = core.export("schema/examples/shop-ui.json", fmt, out)
    path = os.path.join(ROOT, res["out"])
    assert os.path.getsize(path) == res["bytes"] > 0
    tree = inspect(path)
    roots = {(n["class"], n["name"]) for n in tree}
    assert ("ScreenGui", "ShopUI") in roots and ("Folder", "ShopUI_Styles") in roots
    nodes = list(walk(tree))
    assert len(nodes) == res["instances"]
    rules = [n for n in nodes if n["class"] == "StyleRule"]
    assert rules and all(r["hasProperties"] for r in rules)
    links = [n for n in nodes if n["class"] == "StyleLink"]
    assert links and all(link["sheet"] for link in links)
    derive = next(n for n in nodes if n["name"] == "ActiveTheme")
    assert derive["sheet"] == "ThemeDark"
    assert next(n for n in nodes if n["name"] == "Tokens")["tokens"] > 0
    # repeat mit Mock-Daten: jede Karte hat eine eigene rui_id
    ids = [n["id"] for n in nodes if "id" in n]
    assert len(ids) == len(set(ids))
    assert any("[" in i for i in ids)
    # was Lune nicht kann, steht als Warnung im Bericht
    assert any("ParticleEmitter2D" in w for w in res["warnings"])


def test_inventory_model():
    res = core.export("schema/examples/inventory-ui.json", "rbxm", "out/test-rbxm")
    tree = inspect(os.path.join(ROOT, res["out"]))
    assert any(n["class"] == "ScreenGui" for n in tree)


def test_invalid_document_is_refused():
    doc = json.load(open(os.path.join(ROOT, "schema/examples/shop-ui.json"), encoding="utf-8"))
    doc["screens"][-1]["className"] = "Nope"
    p = os.path.join(ROOT, "out", "test-rbxm", "broken.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(doc, open(p, "w", encoding="utf-8"))
    with pytest.raises(core.RuiError):
        core.export("out/test-rbxm/broken.json", "rbxm", "out/test-rbxm")


def test_runtime_luau_spec():
    r = subprocess.run([LUNE, "run", "tests/luau/runtime.spec.luau"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "0 fehlgeschlagen" in r.stdout
