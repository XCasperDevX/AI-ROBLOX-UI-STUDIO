"""Lokale Referenz-Sammlung (refs/sammlung, gitignored): einlesen, Credits, Schutz vor Kopien ins Repo."""
import json
import os
import pathlib
import subprocess
import sys

import pytest
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai"))
import rui_sammlung as s  # noqa: E402


def _img(path, fmt="PNG", color=(200, 30, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (8, 6), color + (255,)).save(path, fmt)
    return path


def test_einlesen_kategorie_webp_und_doppelte(tmp_path):
    base = tmp_path / "sammlung"
    _img(base / "eingang" / "effekte" / "sunburst.png", "WEBP")  # WebP mit .png-Endung
    _img(base / "eingang" / "a-rays.png", color=(1, 2, 3))
    _img(base / "eingang" / "b-rays-kopie.png", color=(1, 2, 3))
    r = s.einlesen(base=str(base), quelle="https://example.org/x")
    assert sorted(r["neu"]) == ["a-rays", "sunburst"] and r["doppelt"] == ["b-rays-kopie"]
    assert set(r["ohne_angaben"]) == {"a-rays", "sunburst"}
    e = {x["id"]: x for x in s.liste(base=str(base))["eintraege"]}
    assert e["sunburst"]["kategorie"] == "effekte" and e["sunburst"]["datei"] == "effekte/sunburst.png"
    assert "WEBP" in e["sunburst"]["hinweis"]
    with Image.open(e["sunburst"]["pfad"]) as im:
        assert im.format == "PNG" and im.size == (8, 6)
    assert e["a-rays"]["kategorie"] == "unsortiert" and e["a-rays"]["nutzung"] == "referenz"
    assert not list((base / "eingang").rglob("*.png"))


def test_setze_und_credits(tmp_path):
    base = str(tmp_path / "s")
    src = _img(tmp_path / "a.png")
    s.add(str(src), "texturen", titel="Stud texture", base=base)
    r = s.setze("stud-texture", base=base, urheber="Anna", quelle="https://example.org/stud", lizenz="unklar")
    assert r["fehlt"] == []
    _img(tmp_path / "b.png", color=(9, 9, 9))
    s.add(str(tmp_path / "b.png"), "effekte", base=base)
    c = s.credits(base=base)
    text = pathlib.Path(c["datei"]).read_text(encoding="utf-8")
    assert "## Anna" in text and "Stud texture (https://example.org/stud)" in text
    assert "Urheber noch offen" in text and c["offen"] == ["b"]


def test_frei_nur_mit_lizenz(tmp_path):
    with pytest.raises(s.SammlungError):
        s.add(str(_img(tmp_path / "a.png")), "icons", nutzung="frei", base=str(tmp_path / "s"))
    r = s.add(str(_img(tmp_path / "a.png")), "icons", nutzung="frei", lizenz="CC0", base=str(tmp_path / "s"))
    assert r["eintrag"]["nutzung"] == "frei"


def test_testbild_und_regel(tmp_path):
    base = str(tmp_path / "s")
    s.add(str(_img(tmp_path / "shop.png")), "ui-screens", base=base)
    r = s.testbild("shop", base=base)
    assert r["befehl"].startswith("python -m ref2ui run") and "--own-assets" in r["hinweis"]
    assert "Nur Referenz" in r["regel"]


def test_sammlung_ist_gitignored():
    r = subprocess.run(["git", "check-ignore", "-q", "refs/sammlung/x.png"], cwd=ROOT)
    assert r.returncode == 0


def test_cli_list_ohne_sammlung():
    r = subprocess.run([sys.executable, str(ROOT / "ai" / "rui.py"), "sammlung", "list", "--offen"],
                       capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["ok"] is True


def test_einlesen_unterordner_werden_tags(tmp_path):
    base = tmp_path / "s"
    _img(base / "eingang" / "vfx" / "Fire" / "12.png")
    r = s.einlesen(base=str(base), urheber="Sammlung", lizenz="keine Angabe")
    e = s.liste(base=str(base))["eintraege"][0]
    assert r["neu"] == ["fire-12"] and e["kategorie"] == "vfx" and e["tags"] == ["fire"]
