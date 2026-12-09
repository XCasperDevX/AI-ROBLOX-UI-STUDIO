"""Design-Dateien (Issue #13, Stufe 1): gemeinsame Tokens, Themes und Library-StyleSheets eines Spiels.

Ein Dokument nennt die Design-Datei unter `imports` (Pfad relativ zum Dokument). `resolve()` liefert
eine zusammengefuehrte Kopie, mit der Validator, Renderer und Exporter wie mit einem normalen
Dokument arbeiten. Was importiert wurde, steht danach in `extensions["rui.design"]`, damit der
Exporter die importierten StyleSheets nicht in jede UI kopiert, sondern aus dem Modul `_Design` holt.

Ein Dokument ohne `imports` bleibt unveraendert (resolve gibt es unveraendert zurueck).
"""
import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DOC_SCHEMA = os.path.join(HERE, "roblox-ui-document.schema.json")
DESIGN_SCHEMA = os.path.join(HERE, "rui.design.schema.json")
EXT_KEY = "rui.design"
# Rollen, die in eine Design-Datei gehoeren (design-Sheets mit den Regeln einer UI bleiben im Dokument)
DESIGN_ROLES = ("tokens", "theme", "library")


class DesignError(Exception):
    pass


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def schema_errors(design):
    """Prueft eine Design-Datei gegen rui.design.schema.json (die $defs kommen aus dem Dokument-Schema)."""
    import jsonschema
    from referencing import Registry, Resource
    doc_schema = _load(DOC_SCHEMA)
    reg = Registry().with_resource(doc_schema["$id"], Resource.from_contents(doc_schema))
    ds = _load(DESIGN_SCHEMA)
    # relativer $ref in rui.design.schema.json wird gegen dessen $id aufgeloest
    reg = reg.with_resource(ds["$id"].rsplit("/", 1)[0] + "/roblox-ui-document.schema.json", Resource.from_contents(doc_schema))
    v = jsonschema.Draft202012Validator(ds, registry=reg)
    return [f"{'/'.join(str(x) for x in e.absolute_path) or '(root)'}: {e.message[:300]}" for e in v.iter_errors(design)]


def import_path(doc_path, imp):
    base = os.path.dirname(os.path.abspath(doc_path)) if doc_path else os.getcwd()
    return os.path.realpath(imp if os.path.isabs(imp) else os.path.join(base, imp))


def load_design(path):
    if not os.path.exists(path):
        raise DesignError(f"Design-Datei nicht gefunden: {path}")
    try:
        design = _load(path)
    except json.JSONDecodeError as e:
        raise DesignError(f"Design-Datei {path}: kein gueltiges JSON ({e})")
    errs = schema_errors(design)
    if errs:
        raise DesignError(f"Design-Datei {path} ungueltig:\n  " + "\n  ".join(errs))
    return design


def resolve(doc, doc_path=None):
    """(zusammengefuehrtes Dokument, Fehlerliste). Fehler beginnen mit 'V12'."""
    imports = doc.get("imports") or []
    if not imports:
        return doc, []
    errs = []
    merged = copy.deepcopy(doc)
    merged.pop("imports")  # aufgeloest; was importiert wurde, steht in extensions["rui.design"]
    own_ids = {s["id"] for s in doc.get("stylesheets", [])}
    sheets, info = [], None
    for imp in imports:
        path = import_path(doc_path, imp)
        try:
            design = load_design(path)
        except DesignError as e:
            errs.append(f"V12 imports '{imp}': {e}")
            continue
        for s in design.get("stylesheets", []):
            if s["id"] in own_ids:
                errs.append(f"V12 StyleSheet-id '{s['id']}' gibt es im Dokument und in der Design-Datei '{imp}'")
        sheets += design.get("stylesheets", [])
        if design.get("themes"):
            if doc.get("themes"):
                errs.append(f"V12 themes stehen im Dokument und in der Design-Datei '{imp}': nur an einer Stelle")
            else:
                merged["themes"] = copy.deepcopy(design["themes"])
        info = {"import": imp, "path": path, "name": design["name"],
                "sheets": [s["id"] for s in design.get("stylesheets", [])],
                "themes": bool(design.get("themes")),
                "imageStyle": design.get("imageStyle")}
    merged["stylesheets"] = copy.deepcopy(sheets) + merged.get("stylesheets", [])
    if info:
        merged.setdefault("extensions", {})[EXT_KEY] = info
    return merged, errs


def resolve_file(doc_path):
    return resolve(_load(doc_path), doc_path)


def info_of(doc):
    return (doc.get("extensions") or {}).get(EXT_KEY)


# ---------------------------------------------------------------- Umzugshilfe

def _merge_sheet(existing, new, errs):
    """Gleiche id in Design-Datei und Dokument: Tokens vereinigen, Widersprueche melden."""
    if existing.get("role") != new.get("role"):
        errs.append(f"StyleSheet '{new['id']}': Rolle {new.get('role')} statt {existing.get('role')}")
        return
    for k, v in new.get("tokens", {}).items():
        old = existing.setdefault("tokens", {}).get(k)
        if old is None:
            existing["tokens"][k] = copy.deepcopy(v)
        elif old != v:
            errs.append(f"StyleSheet '{new['id']}', Token {k}: {json.dumps(old)} in der Design-Datei, {json.dumps(v)} im Dokument")
    if new.get("rules") and new.get("rules") != existing.get("rules"):
        errs.append(f"StyleSheet '{new['id']}': Regeln weichen von der Design-Datei ab")
    if new.get("derives", []) != existing.get("derives", []):
        errs.append(f"StyleSheet '{new['id']}': derives weichen von der Design-Datei ab")
    if existing.get("tokens"):
        existing["tokens"] = dict(sorted(existing["tokens"].items()))


def extract(doc, doc_path, design_path, existing=None, name=None):
    """Zieht tokens-, theme- und library-StyleSheets, themes und meta.imageStyle in eine Design-Datei.
    existing = schon vorhandene Design-Datei (wird ergaenzt). Gibt (neues Dokument, Design) zurueck."""
    if doc.get("imports"):
        raise DesignError("Dokument hat schon imports")
    errs = []
    design = copy.deepcopy(existing) if existing else {
        "$schema": os.path.relpath(DESIGN_SCHEMA, os.path.dirname(os.path.abspath(design_path))).replace(os.sep, "/"),
        "designVersion": 1, "name": name or doc["meta"]["name"], "stylesheets": []}
    by_id = {s["id"]: s for s in design["stylesheets"]}
    keep = []
    for s in doc.get("stylesheets", []):
        if s["role"] not in DESIGN_ROLES:
            keep.append(s)
        elif s["id"] in by_id:
            _merge_sheet(by_id[s["id"]], s, errs)
        else:
            design["stylesheets"].append(copy.deepcopy(s))
            by_id[s["id"]] = design["stylesheets"][-1]
    if doc.get("themes"):
        if design.get("themes") and design["themes"] != doc["themes"]:
            errs.append(f"themes: {json.dumps(design['themes'])} in der Design-Datei, {json.dumps(doc['themes'])} im Dokument")
        design.setdefault("themes", copy.deepcopy(doc["themes"]))
    style = doc.get("meta", {}).get("imageStyle")
    if style:
        if design.get("imageStyle") and design["imageStyle"] != style:
            errs.append("meta.imageStyle weicht von imageStyle der Design-Datei ab")
        design.setdefault("imageStyle", style)
    if errs:
        raise DesignError("Design-Datei und Dokument passen nicht zusammen:\n  " + "\n  ".join(errs))
    new = {}
    rel = os.path.relpath(os.path.abspath(design_path), os.path.dirname(os.path.abspath(doc_path))).replace(os.sep, "/")
    for k, v in doc.items():
        if k == "stylesheets":
            continue
        if k == "themes":
            continue
        new[k] = copy.deepcopy(v)
        if k == "meta":
            new["imports"] = [rel]
            new["meta"].pop("imageStyle", None)
    if keep:
        new["stylesheets"] = copy.deepcopy(keep)
    return new, design
