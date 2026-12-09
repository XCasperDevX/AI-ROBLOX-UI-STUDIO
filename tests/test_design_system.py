"""Issue #13, Stufe 1: Design-Datei, imports, gemeinsames Modul _Design, ein Theme-Schalter, W12, Umzugshilfe."""
import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
import rui_core as core  # noqa: E402
import rui_design  # noqa: E402

SHOP = os.path.join(ROOT, "schema", "examples", "shop-ui.json")


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("SWISSUI_PROJECTS", str(tmp_path / "store.json"))
    g = tmp_path / "Game"
    g.mkdir()
    core.project_add(str(g))
    cfg = json.loads((g / "rui.project.json").read_text(encoding="utf-8"))
    cfg["design"] = "design/game.design.json"
    (g / "rui.project.json").write_text(json.dumps(cfg), encoding="utf-8")
    return g


def two_uis(game):
    """Shop und ein zweiter Shop (anderer Name) teilen sich eine Design-Datei."""
    shop = json.load(open(SHOP, encoding="utf-8"))
    (game / "ui").mkdir()
    (game / "ui" / "shop.json").write_text(json.dumps(shop), encoding="utf-8")
    daily = copy.deepcopy(shop)
    daily["meta"]["name"] = "DailyShopUI"
    (game / "ui" / "daily.json").write_text(json.dumps(daily), encoding="utf-8")
    r1 = rui_design.extract(str(game / "ui" / "shop.json"), into=str(game))
    r2 = rui_design.extract(str(game / "ui" / "daily.json"), into=str(game))
    return r1, r2


def test_extract_and_validate(game):
    r1, r2 = two_uis(game)
    assert r1["ok"] and r2["ok"], (r1, r2)
    assert r1["moved"] == ["tokens", "theme-dark", "theme-light"]
    assert r2["merged"] is True
    design = json.loads((game / "design" / "game.design.json").read_text(encoding="utf-8"))
    assert design["name"] == "game" and design["themes"]["default"] == "theme-dark"
    doc = json.loads((game / "ui" / "shop.json").read_text(encoding="utf-8"))
    assert doc["imports"] == ["../design/game.design.json"]
    assert [s["id"] for s in doc["stylesheets"]] == ["design"] and "themes" not in doc


def test_extract_refuses_examples():
    with pytest.raises(core.RuiError, match="schema/examples"):
        rui_design.extract(SHOP)


def test_extract_conflict(game):
    two_uis(game)
    other = json.load(open(SHOP, encoding="utf-8"))
    other["meta"]["name"] = "OtherUI"
    other["stylesheets"][0]["tokens"]["Indigo500"] = {"$type": "Color3", "value": "#000001"}
    (game / "ui" / "other.json").write_text(json.dumps(other), encoding="utf-8")
    with pytest.raises(core.RuiError, match="Indigo500"):
        rui_design.extract(str(game / "ui" / "other.json"), into=str(game))


def test_import_errors(game):
    two_uis(game)
    p = game / "ui" / "shop.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    bad = dict(doc, imports=["../design/fehlt.design.json"])
    p.write_text(json.dumps(bad), encoding="utf-8")
    assert any(e.startswith("V12") and "nicht gefunden" in e for e in core.validate(str(p))["errors"])
    dup = dict(doc, themes={"default": "theme-dark", "available": ["theme-dark"]})
    dup["stylesheets"] = dup["stylesheets"] + [{"id": "tokens", "name": "T2", "role": "tokens"}]
    p.write_text(json.dumps(dup), encoding="utf-8")
    errs = core.validate(str(p))["errors"]
    assert any("V12 StyleSheet-id 'tokens'" in e for e in errs)
    assert any("V12 themes" in e for e in errs)


def test_w12_token_hint(game):
    two_uis(game)
    p = game / "ui" / "shop.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["stylesheets"][0]["rules"][0]["properties"]["BackgroundColor3"] = {"$type": "Color3", "value": "#6366F1"}
    p.write_text(json.dumps(doc), encoding="utf-8")
    warns = [w for w in core.validate(str(p))["warnings"] if w.startswith("W12")]
    assert warns and "$Indigo500" in warns[0] and "$Primary" in warns[0], warns


def test_shared_export_and_theme_switch(game):
    two_uis(game)
    a = core.export(str(game / "ui" / "shop.json"), into=str(game))
    b = core.export(str(game / "ui" / "daily.json"), into=str(game))
    out = os.path.join(str(game), json.loads((game / "rui.project.json").read_text())["exportDir"])
    assert a["design"]["written"] and b["design"]["written"] == []  # zweite UI: _Design unveraendert
    design_init = open(os.path.join(out, "_Design", "init.luau"), encoding="utf-8").read()
    assert design_init.count('Instance.new("StyleSheet")') == 3  # tokens, theme-dark, theme-light genau einmal
    assert "function Design.setTheme(themeId: string)" in design_init and "listener(themeId)" in design_init
    for mod in ("ShopUI", "DailyShopUI"):
        styles = open(os.path.join(out, mod, "Styles.luau"), encoding="utf-8").read()
        assert "require(script.Parent.Parent._Design)" in styles
        assert "Color3.fromHex" not in styles  # keine eigene Kopie der Tokens
        assert 'sheets["tokens"] = design.sheets["tokens"]' in styles
        assert "Design.setTheme(themeId)" in styles and "Design.onTheme(" in styles and "disconnect()" in styles
    # Token-Farbe aendern: nur _Design aendert sich, beide UIs bekommen sie ueber das gemeinsame Modul
    dp = game / "design" / "game.design.json"
    d = json.loads(dp.read_text(encoding="utf-8"))
    d["stylesheets"][0]["tokens"]["Indigo500"] = {"$type": "Color3", "value": "#4F46E5"}
    dp.write_text(json.dumps(d), encoding="utf-8")
    a2 = core.export(str(game / "ui" / "shop.json"), into=str(game))
    assert "init.luau" in a2["design"]["written"]
    assert "Styles.luau" not in a2["written"] and "App.luau" not in a2["written"]
    assert "#4F46E5" in open(os.path.join(out, "_Design", "init.luau"), encoding="utf-8").read()


def test_without_imports_unchanged():
    doc = json.load(open(SHOP, encoding="utf-8"))
    merged, errs = core._design().resolve(doc, SHOP)
    assert merged is doc and errs == []
