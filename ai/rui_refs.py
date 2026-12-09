"""Referenz-Bibliothek roblox-ai (github.com/isaiahagi/roblox-ai) fuer SwissUI-Studio.

Zwei Zwecke:
  1. Stilquelle (Design-Intelligenz): KIs suchen echte Roblox-UIs, Spiele und Creator-Posts als Vorbild
     (search, view, palette). Regel: nur Referenz, nichts kopieren (siehe RULE).
  2. Testsammlung fuer ref2ui (bench): ausgewaehlte UI-Screens aus refs/bench.json durch
     `python -m ref2ui run` schicken und die Treue je Bild als Benchmark-Tabelle sammeln.

Die Bilder gehoeren den Spielen und ihren Autoren. Sie werden nur lokal geholt (refs/library/, gitignored)
und nie ins Repo committet. Ebenso bleiben Szenen, Laeufe und Berichte der Benchmark lokal.

Nur Standardbibliothek + Pillow (fuer view/palette) + git (fuer fetch).
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REFS_DIR = os.path.join(ROOT, "refs")
BENCH_FILE = os.path.join(REFS_DIR, "bench.json")
BENCH_OUT = os.path.join(REFS_DIR, "bench-out")
SCENES_DIR = os.path.join(REFS_DIR, "scenes")
VIEW_DIR = os.path.join(ROOT, "out", "refs")

REPO_URL = "https://github.com/isaiahagi/roblox-ai.git"
# Fester Stand der Bibliothek, damit Benchmark-Ergebnisse vergleichbar bleiben. Neuer Stand: fetch --latest.
PINNED_COMMIT = "4a4710111bcea5dacad815818c133a7b2c8bbc3b"
DEFAULT_COLLECTIONS = ["ui-styles", "game-refs", "x-refs"]
OPTIONAL_COLLECTIONS = ["thumbnails", "logos", "visual-refs", "tools"]

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

RULE = ("Nur Referenz, nichts kopieren: Stil ablesen (Farbrollen, Kontrast, Dichte, Abstaende, Schriftcharakter, "
        "Rahmen/Ecken, Zustaende) und daraus ein eigenes Design bauen. Nie Ausschnitte, Icons, Logos, Figuren, "
        "Schriftzuege oder Texte uebernehmen und kein Layout eines fremden Spiels 1:1 nachbauen. "
        "Die Bilder gehoeren den Spielen und ihren Autoren und werden nie ins Repo oder in Exporte uebernommen.")


class RefsError(Exception):
    pass


# ---------------------------------------------------------------- Bibliothek holen

def library_dir():
    """Ort der lokalen Kopie. RUI_REFS_DIR zeigt auf einen vorhandenen Klon (z. B. fuer den roblox-refs-MCP)."""
    return os.path.abspath(os.environ.get("RUI_REFS_DIR") or os.path.join(REFS_DIR, "library"))


def _git(args, cwd=None):
    try:
        p = subprocess.run(["git", "-c", "core.longpaths=true"] + args, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise RefsError("git ist nicht installiert (noetig fuer refs fetch)")
    if p.returncode != 0:
        raise RefsError(f"git {' '.join(args)} fehlgeschlagen: {(p.stderr or p.stdout).strip()[-800:]}")
    return p.stdout.strip()


def status():
    lib = library_dir()
    if not os.path.isdir(os.path.join(lib, ".git")) and not os.path.isdir(os.path.join(lib, "ui-styles")):
        return {"library": lib, "present": False,
                "hint": "Noch nicht geholt: python ai/rui.py refs fetch (rund 60 MB, nur ui-styles, game-refs, x-refs)"}
    commit = None
    try:
        commit = _git(["rev-parse", "HEAD"], cwd=lib)
    except RefsError:
        pass
    cols = {}
    for c in DEFAULT_COLLECTIONS + OPTIONAL_COLLECTIONS:
        d = os.path.join(lib, c)
        if os.path.isdir(d):
            cols[c] = sum(1 for _ in _walk_files(d))
    return {"library": lib, "present": True, "commit": commit, "pinned": PINNED_COMMIT,
            "on_pinned": commit == PINNED_COMMIT, "collections": cols, "rule": RULE}


def fetch(collections=None, latest=False):
    """Sparse-Klon nach refs/library (oder RUI_REFS_DIR). Laedt nur die genannten Sammlungen."""
    lib = library_dir()
    cols = list(DEFAULT_COLLECTIONS)
    for c in collections or []:
        if c not in DEFAULT_COLLECTIONS + OPTIONAL_COLLECTIONS:
            raise RefsError(f"Unbekannte Sammlung {c}. Moeglich: {', '.join(DEFAULT_COLLECTIONS + OPTIONAL_COLLECTIONS)}")
        if c not in cols:
            cols.append(c)
    if not os.path.isdir(os.path.join(lib, ".git")):
        os.makedirs(os.path.dirname(lib), exist_ok=True)
        _git(["clone", "--filter=blob:none", "--sparse", "--no-checkout", REPO_URL, lib])
    _git(["sparse-checkout", "set"] + cols, cwd=lib)
    if latest:
        _git(["fetch", "origin"], cwd=lib)
        _git(["checkout", "--detach", "origin/HEAD"], cwd=lib)
    else:
        try:
            _git(["checkout", "--detach", PINNED_COMMIT], cwd=lib)
        except RefsError:
            _git(["fetch", "origin", PINNED_COMMIT], cwd=lib)
            _git(["checkout", "--detach", PINNED_COMMIT], cwd=lib)
    _INDEX.clear()
    r = status()
    r["fetched"] = cols
    return r


def _require_library():
    st = status()
    if not st["present"]:
        raise RefsError("Referenz-Bibliothek fehlt. Zuerst: python ai/rui.py refs fetch")
    return library_dir()


# ---------------------------------------------------------------- Index und Suche

def _walk_files(d):
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x != "media"]
        for f in files:
            yield os.path.join(root, f)


def _words(text):
    return [w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if w]


_INDEX = {}


def _index():
    lib = _require_library()
    if lib in _INDEX:
        return _INDEX[lib]
    items = []
    # Bilder aller vorhandenen Sammlungen (ohne game-refs: die kommen als Spiel-Eintraege)
    for c in DEFAULT_COLLECTIONS + OPTIONAL_COLLECTIONS:
        d = os.path.join(lib, c)
        if not os.path.isdir(d) or c in ("game-refs", "x-refs", "tools"):
            continue
        for p in _walk_files(d):
            if os.path.splitext(p)[1].lower() not in IMAGE_EXT:
                continue
            rel = os.path.relpath(p, lib).replace("\\", "/")
            items.append({"kind": "image", "collection": c, "path": rel,
                          "text": " ".join(_words(rel.replace(c + "/", "", 1)))})
    # Spiele: game.json mit Name, Genre, Kunst-Notiz und Bildern
    gd = os.path.join(lib, "game-refs")
    if os.path.isdir(gd):
        for root, _dirs, files in os.walk(gd):
            if "game.json" not in files:
                continue
            try:
                with open(os.path.join(root, "game.json"), encoding="utf-8") as f:
                    g = json.load(f)
            except (OSError, ValueError):
                continue
            rel = os.path.relpath(root, lib).replace("\\", "/")
            imgs = sorted(f"{rel}/{f}" for f in files if os.path.splitext(f)[1].lower() in IMAGE_EXT)
            items.append({"kind": "game", "collection": "game-refs", "path": rel, "name": g.get("name"),
                          "genre": " / ".join(x for x in (g.get("genre"), g.get("subgenre")) if x),
                          "note": g.get("note"), "url": g.get("url"), "images": imgs,
                          "text": " ".join(_words(" ".join(str(g.get(k) or "") for k in
                                                           ("name", "genre", "subgenre", "note", "creator"))))})
    # Creator-Posts auf X: nur Metadaten (Medien gehoeren den Creators und liegen nicht im Repo)
    xd = os.path.join(lib, "x-refs")
    if os.path.isdir(xd):
        for f in sorted(os.listdir(xd)):
            if not f.endswith(".jsonl"):
                continue
            with open(os.path.join(xd, f), encoding="utf-8") as fh:
                for line in fh:
                    try:
                        p = json.loads(line)
                    except ValueError:
                        continue
                    items.append({"kind": "post", "collection": "x-refs", "path": f"x-refs/{f}#{p.get('id')}",
                                  "category": p.get("category"), "note": p.get("note"), "url": p.get("url"),
                                  "handle": p.get("handle"), "date": p.get("date"), "media": p.get("media"),
                                  "text": " ".join(_words(f"{p.get('category')} {p.get('note')} {p.get('handle')}"))})
    _INDEX[lib] = items
    return items


# Deutsche Suchwoerter auf die englischen Dateinamen abbilden
SYNONYMS = {"inventar": "inventory", "laden": "shop", "belohnung": "reward", "belohnungen": "rewards",
            "taeglich": "daily", "einstellungen": "settings", "menue": "menu", "haustier": "pet",
            "haustiere": "pets", "handel": "trading", "lebensleiste": "health", "leben": "health",
            "code": "codes", "einloesen": "redeem", "wiedergeburt": "rebirth", "waffe": "sword",
            "anzeige": "hud", "dunkel": "dark", "hell": "light", "fantasie": "fantasy", "weltraum": "space",
            "mittelalter": "medieval", "garten": "garden", "fisch": "fish"}


def search(query, collection=None, kind=None, limit=10, offset=0):
    """Rangliste nach Wort-Treffern im Pfad bzw. in Name, Genre und Notiz."""
    terms = [SYNONYMS.get(t, t) for t in _words(query)]
    if not terms:
        raise RefsError("query fehlt (z. B. 'pet shop', 'daily rewards', 'inventory dark')")
    hits = []
    for it in _index():
        if collection and it["collection"] != collection:
            continue
        if kind and it["kind"] != kind:
            continue
        words = it["text"].split()
        score = 0.0
        for t in terms:
            if t in words:
                score += 2
            elif any(w.startswith(t) or (len(t) > 3 and t in w) for w in words):
                score += 1
        if score <= 0:
            continue
        # ui-styles zuerst: das sind die eigentlichen UI-Screens
        score += 0.5 if it["collection"] == "ui-styles" else 0
        hits.append((score, it))
    hits.sort(key=lambda x: (-x[0], x[1]["path"]))
    out = []
    for score, it in hits[offset:offset + int(limit)]:
        e = {k: v for k, v in it.items() if k != "text"}
        e["score"] = score
        out.append(e)
    return {"query": query, "total": len(hits), "results": out, "rule": RULE,
            "next": "refs view <pfad> zum Ansehen, refs palette <pfad> fuer Farbrollen"}


def _abs(path):
    lib = _require_library()
    p = os.path.abspath(os.path.join(lib, path))
    if not p.startswith(lib + os.sep):
        raise RefsError("Pfad liegt ausserhalb der Bibliothek")
    if not os.path.isfile(p):
        raise RefsError(f"Datei fehlt: {path}")
    return p


def view(paths, max_side=768):
    """Verkleinerte PNG-Kopien nach out/refs/ (gitignored), zum Ansehen durch die KI."""
    from PIL import Image
    if isinstance(paths, str):
        paths = [paths]
    os.makedirs(VIEW_DIR, exist_ok=True)
    res = []
    for rel in paths[:6]:
        src = _abs(rel)
        im = Image.open(src)
        im.seek(0)
        im = im.convert("RGB")
        w, h = im.size
        im.thumbnail((max_side, max_side))
        name = hashlib.sha1(rel.encode()).hexdigest()[:10] + "-" + os.path.splitext(os.path.basename(rel))[0][-40:] + ".png"
        out = os.path.join(VIEW_DIR, name)
        im.save(out)
        res.append({"path": rel, "size": [w, h], "out": out})
    return {"images": res, "rule": RULE}


def palette(path, colors=6):
    """Dominante Farben mit Anteil: Grundlage fuer eigene Farbrollen (nicht 1:1 uebernehmen)."""
    from PIL import Image
    im = Image.open(_abs(path)).convert("RGB")
    im.thumbnail((256, 256))
    q = im.quantize(colors=int(colors), method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    out = []
    for c, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        out.append({"hex": f"#{r:02X}{g:02X}{b:02X}", "share": round(c / total, 3),
                    "tone": "dunkel" if lum < 70 else ("hell" if lum > 185 else "mittel")})
    return {"path": path, "colors": out, "rule": RULE,
            "hint": "Farbrollen ableiten (Hintergrund, Flaeche, Rand, Text, Akzent, Gefahr) und als eigene Tokens setzen."}


# ---------------------------------------------------------------- Benchmark fuer ref2ui

def load_bench():
    with open(BENCH_FILE, encoding="utf-8") as f:
        return json.load(f)


def _has_api():
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.path.exists(os.path.join(os.path.expanduser("~"), ".config", "anthropic")))


def _ref2ui_cache():
    d = os.path.join(ROOT, "ref2ui", "cache")
    return set(os.listdir(d)) if os.path.isdir(d) else set()


def _pct(v):
    return "–" if v is None else f"{v * 100:.1f} %"


def _summary_of(report):
    st = report.get("stages") or {}
    sc = st.get("score") or {}
    areas = sc.get("areas") or {}
    worst = sorted(((k, v.get("fidelity")) for k, v in areas.items() if v.get("fidelity") is not None),
                   key=lambda kv: kv[1])[:3]
    return {
        "gate": bool((report.get("gate") or {}).get("passed")),
        "ui": (sc.get("ui") or {}).get("fidelity"),
        "export_full": (sc.get("export_full") or {}).get("fidelity"),
        "geometry_px": sc.get("geometry_px"),
        "worst_areas": [{"area": k, "fidelity": v} for k, v in worst],
        "critic": len(st.get("critic") or []),
        "ref2ui_version": report.get("version") or (st.get("normalize") or {}).get("version"),
    }


def bench(ids=None, limit=None, rounds=None, use_api=False, python=None, timeout=1800):
    """Jeden ausgewaehlten Screen durch ref2ui schicken und die Treue sammeln.

    Szenen (Vision-Ergebnis) liegen pro Screen in refs/scenes/<id>.scene.json (lokal, gitignored).
    Fehlt eine Szene: mit use_api ruft ref2ui die Claude-API auf, sonst wird ein Vision-Prompt
    nach refs/bench-out/<id>/vision-prompt.md geschrieben (eine KI fuellt ihn aus und legt die Szene ab).
    """
    lib = _require_library()
    cfg = load_bench()
    screens = cfg["screens"]
    if ids:
        want = set(ids)
        screens = [s for s in screens if s["id"] in want]
        missing = want - {s["id"] for s in screens}
        if missing:
            raise RefsError(f"Unbekannte Screens: {', '.join(sorted(missing))}")
    if limit:
        screens = screens[:int(limit)]
    py = python or sys.executable
    os.makedirs(BENCH_OUT, exist_ok=True)
    os.makedirs(SCENES_DIR, exist_ok=True)
    rows = []
    for s in screens:
        row = {"id": s["id"], "category": s.get("category"), "path": s["path"]}
        img = os.path.join(lib, s["path"])
        out = os.path.join(BENCH_OUT, s["id"])
        os.makedirs(out, exist_ok=True)
        if not os.path.isfile(img):
            row.update(status="bild-fehlt", detail="Bild fehlt in der Bibliothek (refs fetch?)")
            rows.append(row)
            continue
        if s.get("sha256"):
            with open(img, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != s["sha256"]:
                    row["warning"] = "Bild weicht vom Stand in bench.json ab (anderer Bibliotheks-Commit?)"
        scene = os.path.join(SCENES_DIR, s["id"] + ".scene.json")
        cmd = [py, "-m", "ref2ui", "run", img, "--out", out, "--thread", "ref2ui-Benchmark"]
        if rounds:
            cmd += ["--rounds", str(rounds)]
        if os.path.isfile(scene):
            cmd += ["--vision", scene]
        elif not (use_api and _has_api()):
            p = subprocess.run([py, "-m", "ref2ui", "prompt", img], cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            with open(os.path.join(out, "vision-prompt.md"), "w", encoding="utf-8") as f:
                f.write(f"# Vision-Szene fuer {s['id']}\n\nBild: {img}\n\n"
                        f"Szene als JSON nach {scene} schreiben, dann `python ai/rui.py refs bench --only {s['id']}`.\n\n"
                        + (p.stdout or p.stderr))
            row.update(status="szene-fehlt", detail=os.path.relpath(os.path.join(out, "vision-prompt.md"), ROOT))
            rows.append(row)
            continue
        before = _ref2ui_cache()
        t0 = datetime.datetime.now()
        try:
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout)
            code, log = p.returncode, (p.stdout or "") + (p.stderr or "")
        except subprocess.TimeoutExpired:
            code, log = -1, f"Zeitlimit {timeout} s"
        row["seconds"] = round((datetime.datetime.now() - t0).total_seconds())
        with open(os.path.join(out, "bench.log"), "w", encoding="utf-8") as f:
            f.write(log)
        # ref2ui legt Szenen in seinen versionierten Cache. Fremde Screens gehoeren nicht ins Repo:
        # neue Cache-Dateien in den lokalen Szenen-Ordner verschieben.
        cache_dir = os.path.join(ROOT, "ref2ui", "cache")
        for f in sorted(_ref2ui_cache() - before):
            src = os.path.join(cache_dir, f)
            if not os.path.isfile(scene):
                shutil.move(src, scene)
            else:
                os.remove(src)
        rep = os.path.join(out, "report.json")
        if code in (0, 2) and os.path.isfile(rep):
            with open(rep, encoding="utf-8") as f:
                row.update(_summary_of(json.load(f)))
            row["status"] = "bestanden" if code == 0 else "nicht-bestanden"
            heat = [x for x in os.listdir(out) if "heatmap" in x.lower() and x.endswith(".png")]
            row["report"] = os.path.relpath(os.path.join(out, "report.md"), ROOT)
            if heat:
                row["heatmap"] = os.path.relpath(os.path.join(out, sorted(heat)[0]), ROOT)
        else:
            lines = [x.strip() for x in log.splitlines() if x.strip()]
            err = [x for x in lines if re.search(r"Error|Exception|FEHLER|Keine Szene", x)]
            row.update(status="fehler", detail=((err or lines or [f"Exit {code}"])[-1])[:300])
        rows.append(row)
    result = _write_summary(rows, cfg)
    return result


def _write_summary(rows, cfg):
    scored = [r for r in rows if r.get("ui") is not None]
    agg = {
        "screens": len(rows),
        "scored": len(scored),
        "gate_passed": sum(1 for r in scored if r.get("gate")),
        "ui_median": statistics.median([r["ui"] for r in scored]) if scored else None,
        "ui_mean": statistics.fmean([r["ui"] for r in scored]) if scored else None,
        "export_median": statistics.median([r["export_full"] for r in scored if r.get("export_full") is not None])
        if any(r.get("export_full") is not None for r in scored) else None,
        "missing_scenes": [r["id"] for r in rows if r.get("status") == "szene-fehlt"],
        "errors": [r["id"] for r in rows if r.get("status") in ("fehler", "bild-fehlt")],
    }
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prev = _last_history()
    hist = os.path.join(BENCH_OUT, "history.jsonl")
    with open(hist, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": stamp, "aggregate": agg,
                            "rows": [{k: r.get(k) for k in ("id", "status", "ui", "export_full", "geometry_px", "gate")}
                                     for r in rows]}, ensure_ascii=False) + "\n")
    prev_ui = {r["id"]: r.get("ui") for r in (prev or {}).get("rows", [])}
    L = [f"# ref2ui-Benchmark ({stamp})", "",
         f"Bibliothek: roblox-ai @ {cfg.get('library_commit', PINNED_COMMIT)[:10]}. "
         f"Die Bilder gehoeren den Spielen und ihren Autoren; sie und alle Ergebnisse bleiben lokal.", "",
         f"- Gewertet: {agg['scored']} von {agg['screens']}, Gate bestanden: {agg['gate_passed']}",
         f"- UI-Treue Median {_pct(agg['ui_median'])}, Mittel {_pct(agg['ui_mean'])}; "
         f"Gesamtbild (Export) Median {_pct(agg['export_median'])}"]
    if agg["missing_scenes"]:
        L.append(f"- Ohne Szene ({len(agg['missing_scenes'])}): Vision-Prompt liegt je Screen in vision-prompt.md")
    L += ["", "| Screen | Art | Status | UI-Treue | Δ letzter Lauf | Gesamtbild | Geometrie | schwächste Bereiche | Heatmap |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        d = ""
        if r.get("ui") is not None and prev_ui.get(r["id"]) is not None:
            d = f"{(r['ui'] - prev_ui[r['id']]) * 100:+.1f} Pkt"
        worst = ", ".join(f"{w['area']} {_pct(w['fidelity'])}" for w in r.get("worst_areas") or [])
        geo = f"{r['geometry_px']} px" if r.get("geometry_px") is not None else "–"
        heat = f"[Bild]({os.path.relpath(os.path.join(ROOT, r['heatmap']), BENCH_OUT)})" if r.get("heatmap") else "–"
        status = r.get("status")
        if r.get("detail") and status != "bestanden":
            status += f" ({r['detail']})"
        L.append(f"| {r['id']} | {r.get('category') or ''} | {status} | {_pct(r.get('ui'))} | {d} | "
                 f"{_pct(r.get('export_full'))} | {geo} | {worst} | {heat} |")
    md = os.path.join(BENCH_OUT, "BENCH.md")
    with open(md, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(BENCH_OUT, "bench.json"), "w", encoding="utf-8") as f:
        json.dump({"at": stamp, "aggregate": agg, "rows": rows}, f, ensure_ascii=False, indent=1)
    return {"summary": os.path.relpath(md, ROOT), "aggregate": agg, "rows": rows}


def _last_history():
    hist = os.path.join(BENCH_OUT, "history.jsonl")
    if not os.path.isfile(hist):
        return None
    last = None
    with open(hist, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last = json.loads(line)
    return last


def bench_list():
    cfg = load_bench()
    lib = library_dir()
    out = []
    for s in cfg["screens"]:
        out.append({"id": s["id"], "category": s.get("category"), "path": s["path"],
                    "present": os.path.isfile(os.path.join(lib, s["path"])),
                    "scene": os.path.isfile(os.path.join(SCENES_DIR, s["id"] + ".scene.json"))})
    return {"library_commit": cfg.get("library_commit"), "screens": out}
