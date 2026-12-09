"""Ausbaustufe 6: Listeneintraege als React.memo-Komponenten, virtuelle Listen (repeat.virtual, V14),
Exportbericht mit Messwerten. Luau-Syntax der Exporte wird mit Lune geprueft (falls installiert)."""
import copy
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
sys.path.insert(0, os.path.join(ROOT, "export", "react-luau"))
import rui_core as core  # noqa: E402
import export_react_luau as x  # noqa: E402

SHOP = os.path.join(ROOT, "schema", "examples", "shop-ui.json")


def shop(virtual=False):
    doc = json.load(open(SHOP, encoding="utf-8"))
    if virtual:
        for n, _ in x.walk(doc["screens"][1]):
            if "repeat" in n:
                n["repeat"]["virtual"] = True
    return doc


def app_of(doc, **opts):
    _, files, _ = x.export_document(doc, core._registry(), core._load_json(core.SCHEMA), **opts)
    return files



def test_rows_are_memo_components_without_unrelated_state():
    app = app_of(shop())["App.luau"]
    assert "local RowItemCard = React.memo(function(p: any)" in app
    call = next(ln for ln in app.splitlines() if "e(RowItemCard," in ln)
    # coins wird im Eintrag nicht gelesen: also kein Prop, eine Aenderung von coins rendert keinen Eintrag neu
    assert "coins" not in call
    assert "setSelectedItem = setSelectedItem" in call
    assert "item = item" in call and "index = index" in call


def test_debug_ids_count_renders():
    app = app_of(shop(), debug_ids=True)["App.luau"]
    assert 'Runtime.countRender("item-card")' in app


def test_virtual_list_export():
    app = app_of(shop(virtual=True))["App.luau"]
    assert "local itemsWindow, itemsContainer = Runtime.useVirtual(React, #items, 2)" in app
    assert "Runtime.range(items, itemsWindow, function(" in app
    assert "ref = itemsContainer," in app


def run_validate(doc, tmp_path):
    p = tmp_path / "doc.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "schema", "validate.py"), str(p)],
                       capture_output=True, text=True, encoding="utf-8")
    return r.stdout + r.stderr


def test_v14_rejects_virtual_outside_scroller(tmp_path):
    doc = shop()
    header = next(n for n, _ in x.walk(doc["screens"][1]) if n["id"] == "header")
    card = next(n for n, _ in x.walk(doc["screens"][1]) if n["id"] == "item-card")
    moved = copy.deepcopy(card)
    moved["id"] = "card-2"
    for i, (n, _) in enumerate(x.walk(moved)):
        if i:
            n["id"] = n["id"] + "-2"
    moved["repeat"]["virtual"] = True
    header["children"].append(moved)
    out = run_validate(doc, tmp_path)
    assert "V14" in out and "card-2" in out


def test_v14_ok_for_frame_in_scroller(tmp_path):
    out = run_validate(shop(virtual=True), tmp_path)
    assert "V14" not in out


def test_virtual_counts_window_in_budget(tmp_path):
    doc = shop(virtual=True)
    doc["state"]["variables"]["items"]["mock"] = doc["state"]["variables"]["items"]["mock"] * 500
    p = os.path.join(ROOT, "out", "test-perf", "big.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(doc, open(p, "w", encoding="utf-8"))
    res = core.validate("out/test-perf/big.json")
    assert res["instances"]["lists"]["item-card"]["entries"] == 30
    assert not any(w.startswith("W13") for w in res["warnings"])


def test_export_report_names_performance():
    res = core.export("schema/examples/shop-ui.json", "react-luau", "out/test-perf")
    perf = res["performance"]
    assert "measured" in perf
    if not perf["measured"]:
        assert "perf-react.luau" in perf["hint"]


@pytest.mark.skipif(not core.lune_path(), reason="Lune nicht installiert")
def test_exported_luau_compiles(tmp_path):
    paths = []
    for name, doc in (("shop", shop()), ("virtual", shop(virtual=True)),
                      ("inventory", json.load(open(os.path.join(ROOT, "schema/examples/inventory-ui.json"), encoding="utf-8")))):
        for fname, text in app_of(doc, debug_ids=True).items():
            if fname.endswith(".luau"):
                p = tmp_path / f"{name}-{fname.replace('/', '_')}"
                p.write_text(text, encoding="utf-8")
                paths.append(str(p))
    paths.append(os.path.join(ROOT, "export", "react-luau", "runtime", "Runtime.luau"))
    r = subprocess.run([core.lune_path(), "run", "tests/luau/compile_check.luau", *paths], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
