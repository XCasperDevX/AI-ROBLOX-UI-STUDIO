"""Generiertes Sprite exakt in eine Slot-Box einpassen (freistellen, seitentreu skalieren, zentrieren).

    python assets/tools/fit_sprite.py <sprite.png> <breite> <hoehe> <ziel.png> [--pad 0]

Die Masse kommen aus der Szene bzw. dem Layout, die Bild-KI liefert nur die Textur.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ref2ui.slots import fit_sprite  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("sprite")
ap.add_argument("width", type=int)
ap.add_argument("height", type=int)
ap.add_argument("out")
ap.add_argument("--pad", type=int, default=0)
a = ap.parse_args()
print(json.dumps(fit_sprite(a.sprite, (a.width, a.height), a.out, a.pad)))
