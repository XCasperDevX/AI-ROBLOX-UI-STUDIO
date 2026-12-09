"""Ausbaustufe 10: ui.flow.json, Pruefung ueber Dateien (V15/W22), Navigator-Modul, Luau-Tests mit Lune."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
import rui_core as core  # noqa: E402
import rui_flow  # noqa: E402

SHOP = os.path.join(ROOT, "schema", "examples", "shop-ui.json")
LUNE = core.lune_path()


def small_ui(name, signal):
    """Kleine UI mit einem Knopf, der ein Signal meldet."""
    return {
        "schemaVersion": 2, "target": "roblox", "meta": {"name": name},
        "signals": {signal: {}},
        "safeAreas": {"disable": [{"zone": z, "reason": "Test des Navigators, kein Spiel-UI"}
                                  for z in ("touch-thumbstick", "touch-jump")]},
        "actions": [{"id": "fire", "kind": "fireSignal", "signal": signal}],
        "screens": [{"id": "sg", "className": "ScreenGui", "name": name,
                     "properties": {"ResetOnSpawn": False},
                     "children": [{"id": "btn", "className": "TextButton", "name": "Button",
                                   "properties": {"Text": "Los",
                                                  "Size": {"$type": "UDim2", "value": [0, 200, 0, 60]},
                                                  "Position": {"$type": "UDim2", "value": [0.5, -100, 0, 20]}},
                                   "events": {"Activated": ["fire"]}}]}],
    }


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("SWISSUI_PROJECTS", str(tmp_path / "store.json"))
    g = tmp_path / "Game"
    (g / "ui").mkdir(parents=True)
    core.project_add(str(g))
    cfg = json.loads((g / "rui.project.json").read_text(encoding="utf-8"))
    cfg["flow"] = "ui.flow.json"
    (g / "rui.project.json").write_text(json.dumps(cfg), encoding="utf-8")
    (g / "ui" / "hud.json").write_text(json.dumps(small_ui("HUD", "OpenShop")), encoding="utf-8")
    (g / "ui" / "confirm.json").write_text(json.dumps(small_ui("ConfirmDialog", "Cancel")), encoding="utf-8")
    shop = json.load(open(SHOP, encoding="utf-8"))
    (g / "ui" / "shop.json").write_text(json.dumps(shop), encoding="utf-8")
    flow = {
        "uis": {
            "HUD": {"document": "ui/hud.json", "kind": "hud"},
            "ShopUI": {"document": "ui/shop.json", "kind": "page"},
            "ConfirmDialog": {"document": "ui/confirm.json", "kind": "modal"},
        },
        "transitions": [
            {"from": "HUD", "signal": "OpenShop", "open": "ShopUI"},
            {"from": "ShopUI", "signal": "PurchaseRequested", "open": "ConfirmDialog"},
            {"from": "ConfirmDialog", "signal": "Cancel", "close": True},
        ],
        "toasts": {"max": 3, "duration": 2.5},
    }
    (g / "ui.flow.json").write_text(json.dumps(flow), encoding="utf-8")
    return g


def write_flow(game, change):
    p = game / "ui.flow.json"
    flow = json.loads(p.read_text(encoding="utf-8"))
    change(flow)
    p.write_text(json.dumps(flow), encoding="utf-8")


def test_check_ok(game):
    r = rui_flow.check(str(game))
    assert r["ok"], r["errors"]
    assert r["warnings"] == []


def test_check_errors(game):
    def bad(flow):
        flow["transitions"].append({"from": "HUD", "signal": "Gibtsnicht", "open": "ShopUI"})
        flow["transitions"].append({"from": "ShopUI", "signal": "PurchaseRequested", "open": "Fehlt"})
        flow["uis"]["Orphan"] = {"document": "ui/confirm.json", "kind": "page"}
    write_flow(game, bad)
    r = rui_flow.check(str(game))
    assert not r["ok"]
    assert any("V15" in e and "Gibtsnicht" in e for e in r["errors"])
    assert any("V15" in e and "Ziel Fehlt" in e for e in r["errors"])
    assert any("V15 Orphan" in e and "ConfirmDialog" in e for e in r["errors"])  # Modulname passt nicht
    assert any("W22 Orphan" in w and "erreichbar" in w for w in r["warnings"])


def test_schema_error(game):
    write_flow(game, lambda f: f["uis"]["HUD"].update(kind="popup"))
    with pytest.raises(core.RuiError, match="ungueltig"):
        rui_flow.check(str(game))


def test_navigator_export_and_map(game):
    r = rui_flow.export(str(game))
    nav = os.path.join(r["out"])
    init = open(os.path.join(nav, "init.luau"), encoding="utf-8").read()
    assert '["ShopUI"] = { kind = "page"' in init
    assert '{ from = "HUD", signal = "OpenShop", action = "open", to = "ShopUI" }' in init
    assert '{ from = "ConfirmDialog", signal = "Cancel", action = "close" }' in init
    assert "toasts = { max = 3, duration = 2.5 }" in init
    assert os.path.exists(os.path.join(nav, "Core.luau"))
    m = rui_flow.flow_map(str(game))
    assert {n["id"] for n in m["nodes"]} == {"HUD", "ShopUI", "ConfirmDialog"}
    assert {"from": "HUD", "signal": "OpenShop", "action": "open", "to": "ShopUI"} in m["edges"]


def test_export_into_writes_navigator(game):
    res = core.export(str(game / "ui" / "hud.json"), into=str(game))
    assert res["navigator"]["out"].endswith("_Navigator")


@pytest.mark.skipif(not LUNE, reason="Lune nicht installiert")
def test_navigator_luau(game):
    r = subprocess.run([LUNE, "run", "tests/luau/navigator.spec.luau"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    out = rui_flow.export(str(game))["out"]
    c = subprocess.run([LUNE, "run", "tests/luau/compile_check.luau", os.path.join(out, "init.luau"),
                        os.path.join(out, "Core.luau")], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert c.returncode == 0, c.stdout
