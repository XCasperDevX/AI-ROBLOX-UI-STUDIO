"""Lokale Referenz-Sammlung: Bilder, Texturen und Effekte, die die Person selbst von Hand herunterlaedt.

Alles liegt in refs/sammlung/ (gitignored) und dient nur als Stil-Referenz und als ref2ui-Testbild.
Nichts davon kommt ins Repo, in Exporte oder ins Spiel, ausser die Lizenz erlaubt es ausdruecklich
(Eintrag nutzung = "frei", mit Lizenzangabe). Wir laden nichts automatisch von fremden Seiten.

  refs/sammlung/eingang/[<kategorie>/]<datei>   hier legt die Person Downloads ab
  refs/sammlung/<kategorie>/<id>.<ext>          einsortiert (WebP mit falscher Endung -> PNG)
  refs/sammlung/sammlung.json                   Manifest: Quelle, Urheber, Lizenz, Nutzung, Hash, Masse
  refs/sammlung/CREDITS.md                      aus dem Manifest erzeugt (sammlung credits)
"""
import datetime
import hashlib
import json
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "refs", "sammlung")
INBOX = "eingang"
MANIFEST = "sammlung.json"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tga", ".gif"}
NUTZUNG = ("referenz", "frei")
RULE = ("Nur Referenz: Dateien aus refs/sammlung nicht ins Repo, in Exporte oder ins Spiel kopieren, nicht "
        "vektorisieren oder ausschneiden. Ausnahme nur bei nutzung=frei (Lizenz erlaubt es ausdruecklich, "
        "Urheber in CREDITS nennen). Credits ersetzen keine Erlaubnis.")
FIELDS = ("quelle", "urheber", "lizenz")


class SammlungError(Exception):
    pass


def _base(base=None):
    return base or BASE


def _load(base=None):
    p = os.path.join(_base(base), MANIFEST)
    if not os.path.exists(p):
        return {"version": 1, "eintraege": []}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _save(data, base=None):
    os.makedirs(_base(base), exist_ok=True)
    p = os.path.join(_base(base), MANIFEST)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, p)


def _slug(text):
    s = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60] or "eintrag"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _image_info(path):
    """(echtes Format, Breite, Hoehe) oder (None, None, None), wenn kein Bild."""
    try:
        from PIL import Image
    except ImportError:
        return None, None, None
    try:
        with Image.open(path) as im:
            return (im.format or "").upper(), im.width, im.height
    except Exception:
        return None, None, None


def _missing(e):
    return [k for k in FIELDS if not e.get(k)]


def _check_nutzung(nutzung, lizenz):
    if nutzung not in NUTZUNG:
        raise SammlungError(f"nutzung muss {' oder '.join(NUTZUNG)} sein")
    if nutzung == "frei" and not lizenz:
        raise SammlungError("nutzung=frei nur mit Lizenzangabe (z. B. CC0, MIT, CC BY 4.0)")


def add(path, kategorie, quelle=None, urheber=None, lizenz=None, tags=None, titel=None, nutzung="referenz",
        base=None, move=False):
    """Datei einsortieren. Gleicher Inhalt (Hash) wird nicht doppelt aufgenommen."""
    if not os.path.isfile(path):
        raise SammlungError(f"Datei nicht gefunden: {path}")
    if not kategorie:
        raise SammlungError("--kategorie fehlt (z. B. effekte, hintergruende, texturen, icons, ui-screens)")
    _check_nutzung(nutzung, lizenz)
    data = _load(base)
    digest = _sha256(path)
    for e in data["eintraege"]:
        if e["sha256"] == digest:
            return {"ok": True, "neu": False, "eintrag": e, "regel": RULE}
    kat = _slug(kategorie)
    name, ext = os.path.splitext(os.path.basename(path))
    ext = ext.lower()
    ids = {e["id"] for e in data["eintraege"]}
    eid, i = _slug(titel or name), 2
    while eid in ids:
        eid, i = f"{_slug(titel or name)}-{i}", i + 1
    fmt, w, h = _image_info(path)
    folder = os.path.join(_base(base), kat)
    os.makedirs(folder, exist_ok=True)
    hinweis = None
    if fmt == "WEBP" or (fmt and ext not in IMAGE_EXT):
        # Roblox nimmt nur PNG/JPG/BMP/TGA; WebP mit .png-Endung kommt oft vor
        from PIL import Image
        target = os.path.join(folder, eid + ".png")
        with Image.open(path) as im:
            im.save(target, "PNG")
        hinweis = f"war {fmt} mit Endung {ext or '(keine)'}, als PNG gespeichert"
        if move:
            os.remove(path)
    else:
        target = os.path.join(folder, eid + (ext or ""))
        (shutil.move if move else shutil.copy2)(path, target)
    e = {
        "id": eid,
        "titel": titel or name,
        "kategorie": kat,
        "datei": os.path.relpath(target, _base(base)).replace(os.sep, "/"),
        "tags": sorted({t.strip() for t in (tags or []) if t.strip()}),
        "quelle": quelle or "",
        "urheber": urheber or "",
        "lizenz": lizenz or "",
        "nutzung": nutzung,
        "sha256": digest,
        "format": fmt or ext.lstrip(".").upper(),
        "breite": w,
        "hoehe": h,
        "hinzugefuegt": datetime.date.today().isoformat(),
    }
    if hinweis:
        e["hinweis"] = hinweis
    data["eintraege"].append(e)
    _save(data, base)
    return {"ok": True, "neu": True, "eintrag": e, "fehlt": _missing(e), "regel": RULE}


def einlesen(base=None, quelle=None, urheber=None, lizenz=None):
    """Alles aus refs/sammlung/eingang/ einsortieren. Unterordner = Kategorie, sonst 'unsortiert'."""
    inbox = os.path.join(_base(base), INBOX)
    os.makedirs(inbox, exist_ok=True)
    neu, doppelt = [], []
    for dirpath, _, files in os.walk(inbox):
        rel = os.path.relpath(dirpath, inbox)
        parts = [] if rel == "." else rel.split(os.sep)
        kat = parts[0] if parts else "unsortiert"
        tags = [_slug(x) for x in parts[1:]]  # tiefere Ordner (z. B. Fire, Smoke) werden Tags
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            r = add(os.path.join(dirpath, fn), kat, quelle=quelle, urheber=urheber, lizenz=lizenz,
                    base=base, move=True, tags=tags,
                    titel="-".join(tags + [os.path.splitext(fn)[0]]) if tags else None)
            if r["neu"]:
                neu.append(r["eintrag"]["id"])
            else:
                doppelt.append(os.path.splitext(fn)[0])
                os.remove(os.path.join(dirpath, fn))
    data = _load(base)
    offen = [e["id"] for e in data["eintraege"] if _missing(e)]
    return {"ok": True, "neu": neu, "doppelt": doppelt, "ohne_angaben": offen,
            "hinweis": "Fehlende Quelle/Urheber/Lizenz mit 'sammlung setze <id> --quelle URL --urheber NAME "
                       "--lizenz TEXT' nachtragen" if offen else None, "regel": RULE}


def setze(eid, base=None, **werte):
    data = _load(base)
    for e in data["eintraege"]:
        if e["id"] == eid:
            for k, v in werte.items():
                if v is None:
                    continue
                if k == "tags":
                    e["tags"] = sorted({t.strip() for t in v if t.strip()})
                else:
                    e[k] = v
            _check_nutzung(e["nutzung"], e.get("lizenz"))
            _save(data, base)
            return {"ok": True, "eintrag": e, "fehlt": _missing(e), "regel": RULE}
    raise SammlungError(f"kein Eintrag '{eid}'")


def liste(base=None, kategorie=None, tag=None, suche=None, nur_offen=False):
    out = []
    for e in _load(base)["eintraege"]:
        if kategorie and e["kategorie"] != _slug(kategorie):
            continue
        if tag and tag.lower() not in [t.lower() for t in e["tags"]]:
            continue
        if suche and suche.lower() not in json.dumps(e, ensure_ascii=False).lower():
            continue
        if nur_offen and not _missing(e):
            continue
        out.append(dict(e, pfad=os.path.join(_base(base), e["datei"])))
    kats = {}
    for e in _load(base)["eintraege"]:
        kats[e["kategorie"]] = kats.get(e["kategorie"], 0) + 1
    return {"ok": True, "anzahl": len(out), "kategorien": kats, "eintraege": out, "regel": RULE}


def credits(base=None, out=None):
    """CREDITS.md: Urheber mit ihren Werken und Quellen, gruppiert. Ohne Urheber: als offen aufgefuehrt."""
    data = _load(base)
    by = {}
    offen = []
    for e in data["eintraege"]:
        if not e.get("urheber"):
            offen.append(e)
            continue
        by.setdefault(e["urheber"], []).append(e)
    lines = ["# Credits: Referenzen", "",
             "Diese Urheberinnen und Urheber haben Material geschaffen, das SwissUI-Studio als Stil-Referenz",
             "oder Testbild benutzt. Ihre Werke sind nicht Teil des Produkts, ausser bei Lizenz \"frei\" vermerkt.",
             "Danke!", ""]
    for name in sorted(by, key=str.lower):
        lines.append(f"## {name}")
        for e in sorted(by[name], key=lambda x: x["titel"].lower()):
            src = f" ({e['quelle']})" if e.get("quelle") else ""
            lic = f", Lizenz: {e['lizenz']}" if e.get("lizenz") else ""
            frei = ", im Produkt verwendet" if e["nutzung"] == "frei" else ""
            lines.append(f"- {e['titel']}{src}{lic}{frei}")
        lines.append("")
    if offen:
        lines += ["## Urheber noch offen", ""]
        lines += [f"- {e['titel']}" + (f" ({e['quelle']})" if e.get("quelle") else "") for e in offen]
        lines.append("")
    target = out or os.path.join(_base(base), "CREDITS.md")
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return {"ok": True, "datei": target, "urheber": len(by), "offen": [e["id"] for e in offen]}


def testbild(eid, base=None):
    """Pfad und Befehl fuer ref2ui. Das Bild bleibt Massband: nichts daraus uebernehmen."""
    for e in _load(base)["eintraege"]:
        if e["id"] == eid:
            p = os.path.join(_base(base), e["datei"])
            return {"ok": True, "pfad": p, "befehl": f'python -m ref2ui run "{p}"',
                    "hinweis": "ref2ui ohne --own-assets laufen lassen (fremde Grafik)." if e["nutzung"] != "frei" else None,
                    "regel": RULE}
    raise SammlungError(f"kein Eintrag '{eid}'")


def pruefen(base=None, roots=("documents", "assets", "export", "schema", "design", "app", "studio-plugin")):
    """Findet Verweise auf refs/sammlung in versionierten Ordnern und Kopien (gleicher Hash) von Referenz-Dateien."""
    data = _load(base)
    ref_hash = {e["sha256"]: e["id"] for e in data["eintraege"] if e["nutzung"] != "frei"}
    funde = []
    for r in roots:
        top = os.path.join(ROOT, r)
        if not os.path.isdir(top):
            continue
        for dirpath, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "__pycache__", "out")]
            for fn in files:
                p = os.path.join(dirpath, fn)
                rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
                ext = os.path.splitext(fn)[1].lower()
                if ext in IMAGE_EXT and ref_hash:
                    h = _sha256(p)
                    if h in ref_hash:
                        funde.append({"datei": rel, "grund": f"Kopie der Referenz '{ref_hash[h]}'"})
                elif ext in (".json", ".luau", ".lua", ".md", ".ts", ".tsx", ".js", ".py"):
                    try:
                        with open(p, encoding="utf-8") as f:
                            if "refs/sammlung" in f.read():
                                funde.append({"datei": rel, "grund": "verweist auf refs/sammlung"})
                    except (UnicodeDecodeError, OSError):
                        pass
    return {"ok": not funde, "funde": funde, "regel": RULE}
