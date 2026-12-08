"""Tests fuer das Studio-Plugin (studio-plugin/): Build, Registry-Modul und die Patch-Ops, die es sendet."""
import json
import os
import subprocess
import sys
import xml.dom.minidom

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
sys.path.insert(0, os.path.join(ROOT, "studio-plugin"))
import build as plugin_build  # noqa: E402
import rui_core as core  # noqa: E402


@pytest.fixture
def doc_path():
    name = "pytest-studio-plugin"
    p = os.path.join(core.DOCS_DIR, name + ".json")
    if os.path.exists(p):
        os.remove(p)
    yield core.new(name)["path"]
    os.remove(p)


def test_build_rbxmx(tmp_path):
    out = plugin_build.build(str(tmp_path / "p.rbxmx"))
    dom = xml.dom.minidom.parse(out)
    items = dom.getElementsByTagName("Item")
    names = {}
    for it in items:
        props = it.getElementsByTagName("Properties")[0]
        name = [s for s in props.getElementsByTagName("string") if s.getAttribute("name") == "Name"][0].firstChild.data
        src = props.getElementsByTagName("ProtectedString")[0]
        names[name] = (it.getAttribute("class"), "".join(n.data for n in src.childNodes))
    assert names["AIRobloxUIStudio"][0] == "Script"
    for m in ("Importer", "Serializer", "Http", "Registry", "Version"):
        assert names[m][0] == "ModuleScript", m
    # Importer ist derselbe wie in den E2E-Tests und im Instances-Export
    with open(os.path.join(ROOT, "e2e", "studio", "importer.luau"), encoding="utf-8") as f:
        assert names["Importer"][1] == f.read()
    # alle require() im Plugin zeigen auf vorhandene Module
    import re
    for src in (names["AIRobloxUIStudio"][1], names["Serializer"][1]):
        for mod in re.findall(r"require\(script(?:\.Parent)?\.(\w+)\)", src):
            assert mod in names, mod


def test_cdata_escape():
    assert plugin_build.cdata("a]]>b") == "<![CDATA[a]]]]><![CDATA[>b]]>"
    dom = xml.dom.minidom.parseString("<x>" + plugin_build.cdata("x = t[[1]]>2") + "</x>")
    assert "".join(n.data for n in dom.documentElement.childNodes) == "x = t[[1]]>2"


def test_registry_module_lists_writable_properties():
    src = plugin_build.registry_module()
    frame = next(l for l in src.splitlines() if l.strip().startswith('["Frame"]'))
    assert 's = "GuiObject"' in frame and "c = true" in frame
    gui = next(l for l in src.splitlines() if l.strip().startswith('["GuiObject"]'))
    for p in ('"Size","UDim2"', '"BackgroundColor3","Color3"', '"AnchorPoint","Vector2"', '"LayoutOrder","int"'):
        assert p in gui, p
    # schreibgeschuetzt, veraltet oder Instance-Verweis: nicht im Diff
    assert '"AbsoluteSize"' not in src
    assert '"BackgroundColor",' not in src
    assert '"NextSelectionUp"' not in src
    text = next(l for l in src.splitlines() if l.strip().startswith('["TextLabel"]'))
    assert '"Text","string"' in text and '"FontFace","Font"' in text


def test_patch_attr_renames_node(doc_path):
    r = core.patch(doc_path, [{"op": "attr", "id": "title", "key": "name", "value": "Ueberschrift"},
                              {"op": "set", "id": "title", "property": "Text", "value": "Neu"}])
    assert r["ok"], r["errors"]
    d = json.dumps(core.read(doc_path)["document"])
    assert '"name": "Ueberschrift"' in d and '"Text": "Neu"' in d


def test_patch_attr_rejects_other_keys(doc_path):
    with pytest.raises(core.RuiError):
        core.patch(doc_path, [{"op": "attr", "id": "title", "key": "children", "value": []}])


def test_cli_patch_reads_ops_from_stdin(doc_path):
    """So ruft die Web-App den Patch fuer das Plugin auf (app/server/ruiPlugin.ts, runRui)."""
    ops = [{"op": "set", "id": "title", "property": "Text", "value": "Aus Studio"}]
    p = subprocess.run([sys.executable, os.path.join(ROOT, "ai", "rui.py"), "patch", doc_path],
                       input=json.dumps(ops), capture_output=True, text=True, cwd=ROOT, timeout=60)
    r = json.loads(p.stdout)
    assert r["ok"], r
    assert '"Text": "Aus Studio"' in json.dumps(core.read(doc_path)["document"], ensure_ascii=False)


def test_cli_write_from_stdin_like_plugin(tmp_path):
    """Neues Dokument aus Studio: so speichert die Web-App es (rui.py write <pfad> -)."""
    doc = {"$schema": "../schema/roblox-ui-document.schema.json", "schemaVersion": 2, "target": "roblox",
           "meta": {"name": "StudioUi", "generator": "ai-roblox-ui-studio/studio-plugin"},
           "screens": [{"id": "studio-ui", "className": "ScreenGui", "name": "StudioUi", "children": [
               {"id": "panel", "className": "Frame", "name": "Panel", "properties": {
                   "Size": {"$type": "UDim2", "value": [0.5, 0, 0.5, 0]},
                   "BackgroundColor3": {"$type": "Color3", "value": "#181C29"}}}]}]}
    rel = "documents/pytest-studio-new.json"
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT, "ai", "rui.py"), "write", rel, "-"],
                           input=json.dumps(doc), capture_output=True, text=True, cwd=ROOT, timeout=60)
        r = json.loads(p.stdout)
        assert r["written"] and r["ok"], r
    finally:
        f = os.path.join(ROOT, rel)
        if os.path.exists(f):
            os.remove(f)
