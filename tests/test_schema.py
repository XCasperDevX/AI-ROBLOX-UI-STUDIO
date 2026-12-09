"""Tests für Schema, Beispiel-Dokumente und Validator-Regeln."""
import copy
import json
import pathlib
import subprocess
import sys

import jsonschema
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema" / "roblox-ui-document.schema.json"
VALIDATE = ROOT / "schema" / "validate.py"
REGISTRY = ROOT / "api-registry" / "ui-registry.json"
EXAMPLES = sorted((ROOT / "schema" / "examples").glob("*.json"))


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def run_validator(doc_path, *extra):
    r = subprocess.run([sys.executable, "-I", str(VALIDATE), str(doc_path), *extra],
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


@pytest.mark.parametrize("schema_path", [SCHEMA, ROOT / "schema" / "v1" / "roblox-ui-document.schema.json"])
def test_schema_is_valid_draft_2020_12(schema_path):
    jsonschema.Draft202012Validator.check_schema(load(schema_path))


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda p: p.name)
def test_examples_pass_validator(example):
    code, out = run_validator(example)
    assert code == 0, out
    assert "OK" in out


def test_v1_example_valid_against_v1_schema():
    doc = load(ROOT / "schema" / "v1" / "shop-ui.v1.json")
    jsonschema.Draft202012Validator(load(ROOT / "schema" / "v1" / "roblox-ui-document.schema.json")).validate(doc)


def test_v1_example_fails_v2_rules():
    """Das v1-Beispiel verletzt bekannte v2-Regeln; der Validator muss sie finden."""
    code, out = run_validator(ROOT / "schema" / "v1" / "shop-ui.v1.json",
                              "--schema", str(ROOT / "schema" / "v1" / "roblox-ui-document.schema.json"))
    assert code == 1
    for rule in ("V5", "V8", "V4b"):
        assert f"FEHLER  {rule} " in out, f"{rule} nicht gemeldet:\n{out}"


def _mutated(tmp_path, mutate):
    doc = copy.deepcopy(load(ROOT / "schema" / "examples" / "shop-ui.json"))
    mutate(doc)
    p = tmp_path / "doc.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return run_validator(p)


def test_duplicate_id_is_v1_error(tmp_path):
    def m(doc):
        kids = doc["screens"][1]["children"]
        kids[1]["id"] = kids[0]["id"]
    code, out = _mutated(tmp_path, m)
    assert code == 1 and "V1 " in out, out


def test_unknown_class_is_v2_error(tmp_path):
    def m(doc):
        doc["screens"][1]["children"][1]["className"] = "NoSuchGuiClass"
    code, out = _mutated(tmp_path, m)
    assert code == 1 and "V2 " in out, out


def test_undeclared_beta_feature_is_v5_error(tmp_path):
    def m(doc):
        doc["features"] = []
    code, out = _mutated(tmp_path, m)
    assert code == 1 and "V5 " in out, out


def _inventory_with(tmp_path, mutate=None):
    doc = copy.deepcopy(load(ROOT / "schema" / "examples" / "inventory-ui.json"))
    if mutate:
        mutate(doc)
    p = tmp_path / "inv.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return run_validator(p)


def test_w10_backdrop_covering_content(tmp_path):
    """Issue #7/#9: deckender Backdrop und Inhalt ohne Layout mit gleichem ZIndex -> W10."""
    code, out = _inventory_with(tmp_path)
    assert code == 0, out
    assert "W10 inventory-gui: backdrop deckt safe" in out, out


def test_w10_gone_with_explicit_zindex(tmp_path):
    def m(doc):
        for s in doc["stylesheets"]:
            for r in s.get("rules", []):
                if r["id"] in ("r-backdrop", "r-glow"):
                    r["properties"]["ZIndex"] = 0
    code, out = _inventory_with(tmp_path, m)
    assert code == 0, out
    assert "backdrop deckt" not in out and "glow deckt" not in out, out


def test_w10_not_for_layout_children(tmp_path):
    code, out = _mutated(tmp_path, lambda d: None)
    assert "W10" not in out, out


def _walk(n):
    yield n
    for c in n.get("children", []):
        yield from _walk(c)


def _node(doc, nid):
    for s in doc.get("screens") or [doc["root"]]:
        for n in _walk(s):
            if n["id"] == nid:
                return n
    raise KeyError(nid)


def test_w14_reset_on_spawn(tmp_path):
    """Gemessene Engine-Falle (roclicks-skills ROBLOX_FACTS): ResetOnSpawn baut die UI beim Respawn neu."""
    def m(doc):
        for s in doc.get("screens") or [doc["root"]]:
            s.get("properties", {}).pop("ResetOnSpawn", None)
    code, out = _inventory_with(tmp_path, m)
    assert code == 0, out
    assert "W14 " in out and "ResetOnSpawn" in out, out
    code, out = _inventory_with(tmp_path)
    assert "W14" not in out, out


def test_w15_scale_on_scroll_axis(tmp_path):
    """Scale auf der Scroll-Achse bei AutomaticCanvasSize -> W15; Scale quer zur Achse ist erlaubt."""
    def m(doc):
        _node(doc, "xp-bar")["properties"]["Size"] = {"$type": "UDim2", "value": [1, 0, 0.2, 0]}
        for sh in doc["stylesheets"]:
            for r in sh.get("rules", []):
                if r["id"] == "r-grid-layout":
                    r["properties"]["CellSize"] = {"$type": "UDim2", "value": [0.25, -15, 0.4, 0]}
    code, out = _inventory_with(tmp_path, m)
    assert code == 0, out
    assert "W15 details: xp-bar.Size" in out, out
    assert "W15 grid: grid-layout.CellSize" in out, out
    code, out = _inventory_with(tmp_path)
    assert "W15" not in out, out


# ---------------------------------------------------------------- W16-W20 Gestaltungs-Tipps (ui-resources.com/tips)
def _u(s, o):
    return {"$type": "UDim", "value": [s, o]}


def _u2(*v):
    return {"$type": "UDim2", "value": list(v)}


def _c(h):
    return {"$type": "Color3", "value": h}


def _tip_doc(tmp_path, inner_radius=24, pad_right=12, inner_arc=True, colors=(), card_color="#000000"):
    doc = copy.deepcopy(load(ROOT / "ai" / "templates" / "blank.json"))
    inner = {"id": "inner", "className": "Frame", "properties": {"Size": _u2(1, 0, 1, 0), "BackgroundColor3": _c("#1D1F21")},
             "children": [{"id": "inner-corner", "className": "UICorner", "properties": {"CornerRadius": _u(0, inner_radius)}}]}
    if inner_arc:
        inner["children"].append({"id": "inner-arc", "className": "UIAspectRatioConstraint", "properties": {}})
    card = {"id": "card", "className": "Frame",
            "properties": {"Size": _u2(0, 400, 0, 300), "Position": _u2(0, 100, 0, 100), "BackgroundColor3": _c(card_color),
                           "BackgroundTransparency": 0},
            "children": [
                {"id": "card-corner", "className": "UICorner", "properties": {"CornerRadius": _u(0, 24)}},
                {"id": "card-pad", "className": "UIPadding", "properties": {
                    "PaddingLeft": _u(0, 12), "PaddingRight": _u(0, pad_right), "PaddingTop": _u(0, 12), "PaddingBottom": _u(0, 12)}},
                {"id": "card-arc", "className": "UIAspectRatioConstraint", "properties": {}},
                inner]}
    for i, col in enumerate(colors):
        card["children"].append({"id": f"dot{i}", "className": "Frame", "properties": {
            "Size": _u2(0, 10, 0, 10), "Position": _u2(0, 20 * i, 0, 0), "BackgroundColor3": _c(col)}})
    def named(n):
        n.setdefault("name", "".join(x.capitalize() for x in n["id"].split("-")))
        for ch in n.get("children", []):
            named(ch)
    named(card)
    root = (doc.get("screens") or [doc["root"]])[0]
    root["children"].append(card)
    p = tmp_path / "tips.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return run_validator(p)


def test_w16_to_w20_fire(tmp_path):
    code, out = _tip_doc(tmp_path, pad_right=30, colors=("#FF0000", "#FFD400", "#00C853", "#2962FF", "#AA00FF"))
    assert code == 0, out
    assert "W16 inner: Ecke 24 px in card (Ecke 24 px, Abstand 12 px)" in out and "= 12 px" in out, out
    assert "W17 card: Padding links/rechts ungleich (12 / 30 px)" in out, out
    assert "W18 inner: UIAspectRatioConstraint, obwohl card" in out, out
    assert "W19 6 verschiedene Farbtoene" in out, out  # 5 Punkte + Knopffarbe der Vorlage
    assert "W20 reines Schwarz #000000 als Flaeche bei card" in out, out


def test_w16_to_w20_quiet_when_followed(tmp_path):
    code, out = _tip_doc(tmp_path, inner_radius=12, inner_arc=False, colors=("#6366F1", "#22C55E"), card_color="#121212")
    assert code == 0, out
    for rule in ("W16", "W17", "W18", "W19", "W20"):
        assert rule not in out, out
