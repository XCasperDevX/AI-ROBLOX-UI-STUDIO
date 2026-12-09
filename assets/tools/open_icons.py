"""Offene Icon-Sets (Lucide, Bootstrap, Phosphor, Material Symbols) laden, suchen und als PNG fuer Roblox ausgeben.

Nur Sets mit Lizenzen, die Weitergabe auch in Open-Source-Repos erlauben (ISC, MIT, Apache 2.0). Feste Versionen
aus der npm-Registry (offizieller Vertriebsweg der Projekte), geprueft per integrity. Liste: assets/open-icons.json.
Die SVGs landen in assets/open-icons/<set>/<stil>/<name>.svg (gitignored, jederzeit neu ladbar), die Lizenztexte
liegen versioniert in third_party/icons/<set>/LICENSE, die Nennungen in CREDITS.md.

  python assets/tools/open_icons.py fetch [--set lucide,phosphor]
  python assets/tools/open_icons.py search <wort> [--set phosphor] [--style fill] [--limit 40]
  python assets/tools/open_icons.py png <set>/<stil>/<name> [--size 256] [--color #FFFFFF] [--out datei.png]
  python assets/tools/open_icons.py list
"""
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MANIFEST = os.path.join(ROOT, "assets", "open-icons.json")
STORE = os.path.join(ROOT, "assets", "open-icons")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]*$")


class IconError(Exception):
    pass


def manifest():
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)["sets"]


def _check_integrity(data, integrity):
    algo, _, want = integrity.partition("-")
    got = base64.b64encode(hashlib.new(algo, data).digest()).decode()
    if got != want:
        raise IconError(f"integrity stimmt nicht ({algo}): Download verworfen")


def extract(data, sid, spec, store=STORE):
    """Nur *.svg unter den Stil-Praefixen, flach, mit geprueften Namen (keine Pfade aus dem Archiv)."""
    counts = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or not m.name.endswith(".svg"):
                continue
            for style, prefix in spec["styles"].items():
                if not m.name.startswith(prefix) or "/" in m.name[len(prefix):]:
                    continue
                name = m.name[len(prefix):-4].lower()
                if name.endswith("-" + style) and sid == "phosphor":
                    name = name[: -len(style) - 1]
                if not NAME_RE.match(name):
                    continue
                svg = tar.extractfile(m).read()
                if b"<script" in svg.lower() or b"<foreignobject" in svg.lower():
                    continue
                folder = os.path.join(store, sid, style)
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, name + ".svg"), "wb") as f:
                    f.write(svg)
                counts[style] = counts.get(style, 0) + 1
    with open(os.path.join(store, sid, "VERSION"), "w", encoding="utf-8") as f:
        f.write(f"{spec['package']}@{spec['version']} {spec['license']}\n")
    return counts


def fetch(only=None, store=STORE):
    out = {}
    for sid, spec in manifest().items():
        if only and sid not in only:
            continue
        req = urllib.request.Request(spec["tarball"], headers={"User-Agent": "SwissUI-Studio open_icons"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        _check_integrity(data, spec["integrity"])
        out[sid] = {"version": spec["version"], "license": spec["license"], "icons": extract(data, sid, spec, store)}
    return {"ok": True, "sets": out, "ordner": store}


def search(word, only_set=None, style=None, limit=40, store=STORE):
    word = word.lower().strip()
    hits = []
    if not os.path.isdir(store):
        raise IconError("noch nichts geladen: python assets/tools/open_icons.py fetch")
    for sid in sorted(os.listdir(store)):
        if only_set and sid != only_set or not os.path.isdir(os.path.join(store, sid)):
            continue
        for st in sorted(os.listdir(os.path.join(store, sid))):
            d = os.path.join(store, sid, st)
            if not os.path.isdir(d) or (style and st != style):
                continue
            for fn in sorted(os.listdir(d)):
                name = fn[:-4]
                if word in name:
                    exact = name == word or name.split("-")[0] == word
                    hits.append((0 if exact else 1, len(name), f"{sid}/{st}/{name}"))
    hits.sort()
    return {"ok": True, "anzahl": len(hits), "treffer": [h[2] for h in hits[:limit]]}


def list_sets(store=STORE):
    sets = manifest()
    out = {}
    for sid, spec in sets.items():
        d = os.path.join(store, sid)
        styles = {st: len(os.listdir(os.path.join(d, st))) for st in sorted(os.listdir(d))
                  if os.path.isdir(os.path.join(d, st))} if os.path.isdir(d) else {}
        out[sid] = {"title": spec["title"], "license": spec["license"], "version": spec["version"],
                    "geladen": styles, "credit": spec["credit"]}
    return {"ok": True, "sets": out}


def colorize(svg, color):
    """currentColor (Lucide, Bootstrap, Phosphor) bzw. fehlende Fuellung (Material) auf eine Farbe setzen."""
    if not re.match(r"^#[0-9a-fA-F]{6}$", color):
        raise IconError("Farbe als #RRGGBB")
    s = svg.replace("currentColor", color)
    if "fill=" not in s.split(">", 1)[0]:
        s = s.replace("<svg", f'<svg fill="{color}"', 1)
    return s


def png(ref, size=256, color="#FFFFFF", out=None, store=STORE):
    parts = ref.split("/")
    if len(parts) != 3 or not all(NAME_RE.match(p) for p in parts):
        raise IconError("Icon als <set>/<stil>/<name>, z. B. phosphor/fill/heart")
    src = os.path.join(store, *parts) + ".svg"
    if not os.path.exists(src):
        raise IconError(f"nicht gefunden: {ref} (erst fetch, dann search)")
    with open(src, encoding="utf-8") as f:
        svg = colorize(f.read(), color)
    out = out or os.path.join(ROOT, "out", "icons", f"{parts[0]}-{parts[1]}-{parts[2]}-{size}.png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    job = json.dumps([{"svg": svg, "out": os.path.abspath(out), "size": int(size)}])
    r = subprocess.run(["node", os.path.join(HERE, "svg2png.js")], input=job, capture_output=True, text=True,
                       encoding="utf-8")
    if r.returncode != 0:
        raise IconError((r.stderr or r.stdout).strip()[-400:])
    sid = parts[0]
    return {"ok": True, "datei": out, "lizenz": manifest()[sid]["license"], "credit": manifest()[sid]["credit"]}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    opt, pos = {}, []
    i = 0
    while i < len(rest):
        if rest[i].startswith("--"):
            opt[rest[i][2:]] = rest[i + 1] if i + 1 < len(rest) else ""
            i += 2
        else:
            pos.append(rest[i])
            i += 1
    try:
        if cmd == "fetch":
            r = fetch(opt["set"].split(",") if opt.get("set") else None)
        elif cmd == "search":
            r = search(pos[0], opt.get("set"), opt.get("style"), int(opt.get("limit", 40)))
        elif cmd == "png":
            r = png(pos[0], int(opt.get("size", 256)), opt.get("color", "#FFFFFF"), opt.get("out"))
        elif cmd == "list":
            r = list_sets()
        else:
            print(__doc__)
            return 2
    except (IconError, IndexError, KeyError) as e:
        r = {"ok": False, "error": str(e) or "Argument fehlt"}
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
