"""Ausbaustufe 13: Stilrichtungen (ai/styles), Genre-Vorlagen (ai/templates) und Vergleichssatz (ai/benchmark)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai"))
import rui_core as core  # noqa: E402
import rui_benchmark as bench  # noqa: E402

TMP = os.path.join(ROOT, "out", "test-templates")
TEMPLATES = ["shop", "hud", "daily-reward", "settings"]
STYLES = [s["name"] for s in core.styles()]


@pytest.fixture(autouse=True, scope="module")
def clean():
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP, exist_ok=True)
    yield
    shutil.rmtree(TMP, ignore_errors=True)


def test_seven_styles_same_token_names():
    assert len(STYLES) == 7
    names = None
    for s in STYLES:
        d = json.load(open(os.path.join(core.STYLES_DIR, s + ".design.json"), encoding="utf-8"))
        keys = {(sh["role"], k) for sh in d["stylesheets"] if sh["role"] in ("tokens", "theme") for k in sh["tokens"]}
        names = names or keys
        assert keys == names, s


@pytest.mark.parametrize("tool", ["build_styles.py", "build_templates.py"])
def test_generated_files_up_to_date(tool):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", tool), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("style", STYLES)
def test_every_template_in_every_style_is_valid(template, style):
    r = core.new("T", template, os.path.join(TMP, f"{template}-{style}.json"), style)
    assert r["errors"] == [], r["errors"]
    doc = json.load(open(os.path.join(ROOT, r["path"]), encoding="utf-8"))
    assert doc["imports"] == [f"../../ai/styles/{style}.design.json"]
    assert doc.get("brief")
    if template != "hud":  # HUD ist nicht modal: keine Startauswahl
        assert doc.get("gamepad", {}).get("start")


def test_templates_have_no_warnings_in_default_style():
    for t in TEMPLATES:
        r = core.new("W", t, os.path.join(TMP, f"warn-{t}.json"))
        assert r["errors"] == [] and r["warnings"] == [], (t, r["warnings"])


def test_unknown_style_and_style_without_imports():
    with pytest.raises(core.RuiError):
        core.new("X", "shop", os.path.join(TMP, "x1.json"), "gibtsnicht")
    with pytest.raises(core.RuiError):
        core.new("X", "blank", os.path.join(TMP, "x2.json"), "horror")


def test_benchmark_tasks_and_score():
    t = bench.tasks()["tasks"]
    assert len(t) == 20 and len({x["id"] for x in t}) == 20
    for x in t:
        assert x["startTemplate"] in TEMPLATES + ["blank"] and (x.get("style") in STYLES + [None])
    run = os.path.join(TMP, "bench-a")
    os.makedirs(run)
    first = t[0]
    core.new("B", first["startTemplate"], os.path.join(run, first["id"] + ".json"), first.get("style"))
    with open(os.path.join(run, "scores.json"), "w", encoding="utf-8") as f:
        json.dump({first["id"]: 4}, f)
    res = bench.score(core.rel(run))
    row = next(r for r in res["rows"] if r["id"] == first["id"])
    assert row["exists"] and row["valid"]
    assert sum(1 for r in res["rows"] if r["exists"]) == 1
    assert os.path.exists(os.path.join(ROOT, res["report"]))
    other = os.path.join(TMP, "bench-b")
    os.makedirs(other)
    cmp = bench.score(core.rel(run), core.rel(other))
    assert "diff" in cmp["compare"]
