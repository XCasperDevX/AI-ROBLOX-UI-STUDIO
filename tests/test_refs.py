"""Referenz-Bibliothek (ai/rui_refs.py) mit einer kleinen Ersatz-Bibliothek, ohne Netz."""
import json
import os
import sys

import pytest
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "ai"))
import rui_refs  # noqa: E402


@pytest.fixture
def lib(tmp_path, monkeypatch):
    root = tmp_path / "roblox-ai"
    shop = root / "ui-styles" / "120-community-shops"
    shop.mkdir(parents=True)
    Image.new("RGB", (64, 36), (20, 30, 200)).save(shop / "roblox-pet-shop-interface-1.webp")
    Image.new("RGB", (64, 36), (200, 30, 20)).save(shop / "medieval-sword-shop-2.webp")
    inv = root / "ui-styles" / "121-community-inventories-trading"
    inv.mkdir(parents=True)
    Image.new("RGB", (64, 36), (10, 10, 10)).save(inv / "dark-inventory-3.webp")
    game = root / "game-refs" / "adventure" / "spooky"
    game.mkdir(parents=True)
    (game / "game.json").write_text(json.dumps({"name": "Spooky", "genre": "Adventure", "note": "Green horror fog."}))
    Image.new("RGB", (32, 32)).save(game / "icon.jpg")
    (root / "x-refs").mkdir()
    (root / "x-refs" / "ui.jsonl").write_text(json.dumps({"id": "1", "url": "https://x.com/a/status/1", "handle": "a",
                                                          "category": "ui", "note": "Daily rewards panel"}) + "\n")
    monkeypatch.setenv("RUI_REFS_DIR", str(root))
    rui_refs._INDEX.clear()
    return root


def test_status_and_rule(lib):
    st = rui_refs.status()
    assert st["present"] and st["collections"]["ui-styles"] == 3
    assert "nichts kopieren" in st["rule"]


def test_search_ranks_and_translates(lib):
    r = rui_refs.search("pet shop")
    assert r["results"][0]["path"].endswith("roblox-pet-shop-interface-1.webp")
    assert "nichts kopieren" in r["rule"]
    assert rui_refs.search("inventar")["results"][0]["path"].endswith("dark-inventory-3.webp")
    g = rui_refs.search("horror", kind="game")["results"][0]
    assert g["name"] == "Spooky" and g["images"] == ["game-refs/adventure/spooky/icon.jpg"]
    p = rui_refs.search("daily rewards", kind="post")["results"][0]
    assert p["url"].startswith("https://x.com/")


def test_palette_and_view(lib, tmp_path, monkeypatch):
    monkeypatch.setattr(rui_refs, "VIEW_DIR", str(tmp_path / "view"))
    pal = rui_refs.palette("ui-styles/120-community-shops/roblox-pet-shop-interface-1.webp")
    assert len(pal["colors"]) == 1 and pal["colors"][0]["share"] == 1.0 and pal["colors"][0]["tone"] == "dunkel"
    v = rui_refs.view(["ui-styles/121-community-inventories-trading/dark-inventory-3.webp"])
    assert os.path.isfile(v["images"][0]["out"]) and v["images"][0]["size"] == [64, 36]


def test_paths_outside_library_refused(lib):
    with pytest.raises(rui_refs.RefsError):
        rui_refs.palette("../outside.png")


def test_missing_library(tmp_path, monkeypatch):
    monkeypatch.setenv("RUI_REFS_DIR", str(tmp_path / "nichts"))
    rui_refs._INDEX.clear()
    assert rui_refs.status()["present"] is False
    with pytest.raises(rui_refs.RefsError):
        rui_refs.search("shop")


def test_bench_manifest_has_no_images_and_unique_ids():
    cfg = rui_refs.load_bench()
    ids = [s["id"] for s in cfg["screens"]]
    assert len(ids) == len(set(ids)) >= 10
    assert all(s["path"].startswith("ui-styles/") and len(s["sha256"]) == 64 for s in cfg["screens"])
    assert not any(f.endswith((".png", ".webp", ".jpg")) for f in os.listdir(rui_refs.REFS_DIR))


def test_bench_without_scene_writes_prompt(lib, tmp_path, monkeypatch):
    monkeypatch.setattr(rui_refs, "BENCH_OUT", str(tmp_path / "out"))
    monkeypatch.setattr(rui_refs, "SCENES_DIR", str(tmp_path / "scenes"))
    monkeypatch.setattr(rui_refs, "load_bench", lambda: {"library_commit": "x" * 40, "screens": [
        {"id": "pet", "category": "shop", "path": "ui-styles/120-community-shops/roblox-pet-shop-interface-1.webp"},
        {"id": "weg", "category": "shop", "path": "ui-styles/fehlt.webp"}]})
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = rui_refs.bench()
    st = {row["id"]: row["status"] for row in r["rows"]}
    assert st == {"pet": "szene-fehlt", "weg": "bild-fehlt"}
    assert (tmp_path / "out" / "pet" / "vision-prompt.md").is_file()
    assert (tmp_path / "out" / "BENCH.md").read_text(encoding="utf-8").count("| pet |") == 1


def test_summary_reads_ref2ui_report():
    rep = {"gate": {"passed": True}, "stages": {"score": {
        "ui": {"fidelity": 0.95}, "export_full": {"fidelity": 0.9}, "geometry_px": 1.2,
        "areas": {"a": {"fidelity": 0.7, "pixels": 1}, "b": {"fidelity": 0.99, "pixels": 2}}}, "critic": [1, 2]}}
    s = rui_refs._summary_of(rep)
    assert s["gate"] and s["ui"] == 0.95 and s["worst_areas"][0]["area"] == "a" and s["critic"] == 2
