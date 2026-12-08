"""Erzeugt die Rohbilder aus assets/manifest.json ueber die OpenAI-Bild-API.

Nur Standardbibliothek. Der Schluessel kommt aus der Umgebungsvariable
OPENAI_API_KEY und wird nie geschrieben oder ausgegeben.

    python assets/tools/generate.py --dry-run          # zeigt nur, was erzeugt wuerde
    python assets/tools/generate.py --only icon-atk     # ein einzelnes Asset
    python assets/tools/generate.py                     # alles, was in raw/ noch fehlt
    python assets/tools/generate.py --force --only bg-galaxy

Bereits vorhandene Dateien in assets/raw/ werden uebersprungen, damit ein
zweiter Lauf nichts doppelt bezahlt.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_URL = "https://api.openai.com/v1/images/generations"


def build_prompt(manifest: dict, asset: dict) -> str:
    style = manifest["styles"][asset["kind"]]
    if asset.get("prompt"):
        return f"{style}\n\nSubject: {asset['prompt']}."
    return style


def request_image(key: str, body: dict, retries: int = 3) -> bytes:
    data = json.dumps(body).encode()
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            API_URL,
            data=data,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                payload = json.load(resp)
            return base64.b64decode(payload["data"][0]["b64_json"])
        except urllib.error.HTTPError as err:
            detail = err.read().decode(errors="replace")[:500]
            # 4xx ausser 429 sind Eingabefehler: nicht wiederholen
            if err.code != 429 and err.code < 500:
                raise SystemExit(f"API-Fehler {err.code}: {detail}")
            print(f"  Versuch {attempt}: HTTP {err.code}, warte ...", file=sys.stderr)
        except (urllib.error.URLError, TimeoutError) as err:
            print(f"  Versuch {attempt}: {err}, warte ...", file=sys.stderr)
        time.sleep(5 * attempt)
    raise SystemExit("API nach mehreren Versuchen nicht erreichbar")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="nur diese Asset-IDs")
    ap.add_argument("--kind", nargs="*", help="nur diese Arten (icon, rarity, frame, background)")
    ap.add_argument("--force", action="store_true", help="vorhandene Rohbilder neu erzeugen")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--model", help="Modell aus dem Manifest ueberschreiben")
    args = ap.parse_args()

    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    raw_dir = ROOT / "raw"
    raw_dir.mkdir(exist_ok=True)

    todo = []
    for asset in manifest["assets"]:
        if args.only and asset["id"] not in args.only:
            continue
        if args.kind and asset["kind"] not in args.kind:
            continue
        out = raw_dir / f"{asset['id']}.png"
        if out.exists() and not args.force:
            continue
        todo.append((asset, out))

    print(f"{len(todo)} Bild(er) zu erzeugen")
    if args.dry_run:
        for asset, _ in todo:
            print(f"- {asset['id']}: {build_prompt(manifest, asset)[:120]} ...")
        return

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("OPENAI_API_KEY ist nicht gesetzt")

    for asset, out in todo:
        body = {
            "model": args.model or manifest["model"],
            "prompt": build_prompt(manifest, asset),
            "size": asset.get("size", "1024x1024"),
            "quality": asset.get("quality", manifest.get("quality", "high")),
            "background": asset.get("background", "transparent"),
            "output_format": "png",
            "n": 1,
        }
        print(f"- {asset['id']} ({body['size']}, {body['background']})", flush=True)
        out.write_bytes(request_image(key, body))
        meta = {k: v for k, v in body.items()}
        (raw_dir / f"{asset['id']}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("fertig")


if __name__ == "__main__":
    main()
