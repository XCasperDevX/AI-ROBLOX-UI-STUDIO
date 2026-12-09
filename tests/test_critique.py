"""Ausbaustufe 13, Punkt 4: rui_critique findet absichtlich eingebaute Fehler; Punkt 3: Kurzbrief."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
import rui_core as core  # noqa: E402
import rui_critique  # noqa: E402


def U2(sx, ox, sy, oy):
    return {"$type": "UDim2", "value": [sx, ox, sy, oy]}


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("SWISSUI_PROJECTS", str(tmp_path / "store.json"))
    g = tmp_path / "Game"
    g.mkdir()
    core.project_add(str(g))
    return g


def doc_with(labels):
    return {"schemaVersion": 2, "target": "roblox", "meta": {"name": "CritiqueTest"},
            "root": {"id": "sg", "className": "ScreenGui", "name": "CritiqueTest",
                     "children": [{"id": "panel", "className": "Frame", "name": "Panel",
                                   "properties": {"Size": U2(0, 600, 0, 400), "Position": U2(0, 400, 0, 200)},
                                   "children": labels}]}}


def label(i, x, y, size=16):
    return {"id": f"l{i}", "className": "TextLabel", "name": f"L{i}",
            "properties": {"Text": f"Text {i}", "TextSize": size, "Position": U2(0, x, 0, y), "Size": U2(0, 200, 0, 32)}}


def run(game, doc):
    p = game / "doc.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return rui_critique.critique(str(p))


def test_finds_3px_offset(game):
    r = run(game, doc_with([label(1, 40, 40), label(2, 43, 88)]))
    near = [f for f in r["findings"] if f["kind"] == "nearAligned"]
    assert near and "um 3 px versetzt" in near[0]["message"] and "links" in near[0]["message"]
    clean = run(game, doc_with([label(1, 40, 40), label(2, 40, 88)]))
    assert not [f for f in clean["findings"] if f["kind"] == "nearAligned"]


def test_finds_seven_font_sizes(game):
    labels = [label(i, 40, 40 + i * 48, s) for i, s in enumerate((12, 14, 16, 18, 20, 24, 28))]
    r = run(game, doc_with(labels))
    fs = [f for f in r["findings"] if f["kind"] == "fontSizes"]
    assert fs and fs[0]["message"].startswith("7 verschiedene Schriftgroessen")
    ok = run(game, doc_with([label(i, 40, 40 + i * 48, 16 if i % 2 else 24) for i in range(7)]))
    assert not [f for f in ok["findings"] if f["kind"] == "fontSizes"]


def test_grid_and_checklist(game):
    r = run(game, doc_with([label(1, 41, 40)]))
    assert any(f["kind"] == "grid" and "41" in f["message"] for f in r["findings"])
    assert len(r["checklist"]) >= 5 and "drei" in r["checklistNote"]


def test_primary_action_ratio():
    r = rui_critique.critique("schema/examples/shop-ui.json")
    assert r["devices"]["desktop"]["primaryAction"] == "buy-btn"
    assert r["devices"]["desktop"]["primaryRatio"] > 1.5


def test_brief_checked(game):
    d = doc_with([label(1, 40, 40)])
    d["brief"] = {"purpose": "Test", "primaryAction": "fehlt", "inputs": ["coins"], "signals": ["Buy"], "devices": ["phone"]}
    p = game / "doc.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    errs = core.validate(str(p))["errors"]
    assert any("brief.primaryAction 'fehlt'" in e for e in errs)
    assert any("brief.inputs nennt 'coins'" in e for e in errs)
    assert any("brief.signals nennt 'Buy'" in e for e in errs)
