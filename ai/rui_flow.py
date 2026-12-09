"""Bildschirm-Fluss eines Spiels (Ausbaustufe 10): ui.flow.json pruefen, Navigator erzeugen, Karte.

    python ai/rui.py flow check  <spielprojekt>   Pruefung ueber alle Dateien (V15 Fehler, W22 Warnungen)
    python ai/rui.py flow export <spielprojekt>   schreibt <exportDir>/_Navigator (init.luau + Core.luau)
    python ai/rui.py flow map    <spielprojekt>   Knoten und Pfeile als JSON (Web-App, Fluss-Karte)

Die Fluss-Datei nennt rui.project.json unter "flow" (z. B. "ui.flow.json").
"""
import json
import os

import rui_core as core
from rui_core import RuiError

FLOW_SCHEMA = os.path.join(core.ROOT, "schema", "rui.flow.schema.json")
CORE_FILE = os.path.join(core.ROOT, "export", "navigator", "Core.luau")
NAV_MODULE = "_Navigator"


def load(project):
    """(wurzel, config, flow-pfad, flow) eines freigegebenen Spielprojekts."""
    import jsonschema
    root, cfg = core.load_project(project)
    if not cfg.get("flow"):
        raise RuiError('rui.project.json nennt keine Fluss-Datei ("flow": "ui.flow.json")')
    path = os.path.realpath(os.path.join(root, cfg["flow"]))
    if not core._inside(path, root):
        raise RuiError(f"Fluss-Datei {cfg['flow']} liegt ausserhalb des Spielprojekts")
    if not os.path.exists(path):
        raise RuiError(f"Fluss-Datei fehlt: {cfg['flow']}")
    flow = core._load_json(path)
    errs = [f"{list(e.absolute_path)}: {e.message}" for e in
            jsonschema.Draft202012Validator(core._load_json(FLOW_SCHEMA)).iter_errors(flow)]
    if errs:
        raise RuiError("ui.flow.json ungueltig:\n  " + "\n  ".join(errs))
    return root, cfg, path, flow


def _doc_info(path):
    """Modulname und Signale eines UI-Dokuments (signals-Abschnitt und fireSignal-Aktionen)."""
    doc = core._load_json(path)
    x = core._exporter()
    module = x.pascal(doc.get("meta", {}).get("name", "")) or "UI"
    signals = set((doc.get("signals") or {}).keys())
    signals |= {a["signal"] for a in doc.get("actions", []) if a.get("kind") == "fireSignal"}
    return module, signals


def _action(t):
    for k in ("open", "replace"):
        if k in t:
            return k, t[k]
    return ("close", None) if t.get("close") else ("back", None)


def check(project):
    """V15: Datei fehlt, Modulname passt nicht, Uebergang von/auf unbekannte UI, unbekanntes Signal.
    W22: UI ist von nirgends erreichbar (keine hud, kein Ziel eines Uebergangs, nicht entry)."""
    root, cfg, path, flow = load(project)
    base = os.path.dirname(path)
    errors, warnings, info = [], [], {}
    for name, ui in sorted(flow["uis"].items()):
        p = os.path.realpath(os.path.join(base, ui["document"]))
        if not core._inside(p, root) or not os.path.exists(p):
            errors.append(f"V15 {name}: Dokument {ui['document']} fehlt")
            continue
        try:
            module, signals = _doc_info(p)
        except (ValueError, OSError) as e:
            errors.append(f"V15 {name}: Dokument nicht lesbar ({e})")
            continue
        if module != name:
            errors.append(f"V15 {name}: Dokument exportiert als {module}; Name in ui.flow.json muss gleich sein")
        info[name] = {"path": p, "signals": signals}
        if ui.get("duration") and ui["kind"] != "toast":
            warnings.append(f"W22 {name}: duration gilt nur fuer kind toast")
    targets = set()
    for i, t in enumerate(flow.get("transitions", [])):
        where = f"transitions[{i}] ({t['from']}.{t['signal']})"
        if t["from"] not in flow["uis"]:
            errors.append(f"V15 {where}: UI {t['from']} steht nicht in uis")
        elif t["from"] in info and t["signal"] not in info[t["from"]]["signals"]:
            known = ", ".join(sorted(info[t["from"]]["signals"])) or "keine"
            errors.append(f"V15 {where}: {t['from']} meldet kein Signal {t['signal']} (bekannt: {known})")
        kind, to = _action(t)
        if to is not None:
            if to not in flow["uis"]:
                errors.append(f"V15 {where}: Ziel {to} steht nicht in uis")
            else:
                targets.add(to)
                if flow["uis"][to]["kind"] == "hud":
                    warnings.append(f"W22 {where}: {to} ist hud und immer offen; {kind} hat keine Wirkung")
    for name, ui in sorted(flow["uis"].items()):
        if ui["kind"] != "hud" and not ui.get("entry") and name not in targets:
            warnings.append(f"W22 {name}: von nirgends erreichbar (kein Uebergang oeffnet die UI, nicht entry)")
    return {"ok": not errors, "flow": core.rel(path) if core._inside(path, core.ROOT) else path,
            "errors": errors, "warnings": warnings, "uis": sorted(flow["uis"])}


def navigator_files(flow):
    """init.luau (aus der Fluss-Datei) und Core.luau (fest)."""
    x = core._exporter()
    lstr = x.lstr
    c = ["-- _Navigator: Bildschirm-Fluss des Spiels (open, close, back, replace, toast).",
         "-- Erzeugt von swissui-studio aus ui.flow.json. Nicht von Hand aendern: ui.flow.json bearbeiten und",
         "-- `python ai/rui.py flow export <spielprojekt>` ausfuehren.",
         "-- Im Spiel: local Navigator = require(<exportDir>._Navigator); Navigator.start(player.PlayerGui, { ShopUI = { coins = 10 } })",
         "",
         "local Core = require(script.Core)",
         "local UI = script.Parent",
         "",
         "return Core.new({",
         "\tuis = {"]
    for name in sorted(flow["uis"]):
        ui = flow["uis"][name]
        parts = [f"kind = {lstr(ui['kind'])}",
                 f"module = function() return require(UI:WaitForChild({lstr(name)}) :: any) end"]
        if ui.get("keep"):
            parts.append("keep = true")
        if "duration" in ui:
            parts.append(f"duration = {x.lnum(ui['duration'])}")
        if ui.get("initialSelection"):
            parts.append(f"initialSelection = {lstr(ui['initialSelection'])}")
        c.append(f"\t\t[{lstr(name)}] = {{ {', '.join(parts)} }},")
    c.append("\t},")
    c.append("\ttransitions = {")
    for t in flow.get("transitions", []):
        kind, to = _action(t)
        to_part = f", to = {lstr(to)}" if to else ""
        c.append(f"\t\t{{ from = {lstr(t['from'])}, signal = {lstr(t['signal'])}, action = {lstr(kind)}{to_part} }},")
    c.append("\t},")
    toasts = flow.get("toasts") or {}
    tparts = []
    if "max" in toasts:
        tparts.append(f"max = {toasts['max']}")
    if "duration" in toasts:
        tparts.append(f"duration = {x.lnum(toasts['duration'])}")
    if toasts.get("colors"):
        tparts.append("colors = { " + ", ".join(f"{k} = {lstr(v)}" for k, v in sorted(toasts["colors"].items())) + " }")
    c.append("\ttoasts = { " + ", ".join(tparts) + " },")
    if flow.get("backKeys"):
        c.append("\tbackKeys = { " + ", ".join(lstr(k) for k in flow["backKeys"]) + " },")
    c.append("})")
    with open(CORE_FILE, encoding="utf-8") as f:
        core_text = f.read().replace("\r\n", "\n")
    return {"init.luau": "\n".join(c) + "\n", "Core.luau": core_text}


def export(project):
    """Prueft den Fluss und schreibt <exportDir>/_Navigator. Bricht bei V15-Fehlern ab."""
    res = check(project)
    if not res["ok"]:
        raise RuiError("Fluss hat Fehler:\n  " + "\n  ".join(res["errors"]))
    root, cfg, _, flow = load(project)
    target = os.path.join(root, cfg["exportDir"], NAV_MODULE)
    out = core._exporter().write_export(target, navigator_files(flow))
    return {"out": target, **out, "warnings": res["warnings"],
            "hint": "Im Spiel: Navigator.start(player.PlayerGui, { <UI> = props }). Die UIs selbst mit rui export --into exportieren."}


def flow_map(project):
    """Knoten (UIs mit Art) und Pfeile (Signal -> Aktion) fuer die Fluss-Karte."""
    root, cfg, path, flow = load(project)
    base = os.path.dirname(path)
    nodes = [{"id": n, "kind": u["kind"], "document": os.path.realpath(os.path.join(base, u["document"])),
              "entry": bool(u.get("entry"))} for n, u in sorted(flow["uis"].items())]
    edges = []
    for t in flow.get("transitions", []):
        kind, to = _action(t)
        edges.append({"from": t["from"], "signal": t["signal"], "action": kind, "to": to})
    return {"nodes": nodes, "edges": edges, "check": check(project)}
