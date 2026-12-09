"""Eigene UI-Effekt-Texturen (prozedural, vfxtex MIT): erzeugbar, transparent, deterministisch."""
import pathlib
import sys

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "assets" / "tools"))
import ui_fx  # noqa: E402


def test_all_effects_render(tmp_path):
    paths = ui_fx.build(out=str(tmp_path), size=128)
    assert len(paths) == len(ui_fx.EFFECTS)
    for p in paths:
        with Image.open(p) as im:
            assert im.size == (128, 128) and im.mode == "RGBA"
            lo, hi = im.getchannel("A").getextrema()
            assert lo == 0 and hi > 100, p


def test_committed_fx_match_generator(tmp_path):
    """assets/fx/ entspricht dem Generator. Kleine Rundungsunterschiede je numpy-Version/Plattform sind erlaubt."""
    for p in ui_fx.build(out=str(tmp_path), size=512):
        name = pathlib.Path(p).name
        committed = ROOT / "assets" / "fx" / name
        assert committed.exists(), name
        a = Image.open(p).tobytes()
        b = Image.open(committed).tobytes()
        assert len(a) == len(b), name
        diffs = [abs(x - y) for x, y in zip(a, b)]
        assert max(diffs) <= 32 and sum(diffs) / len(diffs) < 0.5, name
