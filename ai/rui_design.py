"""Design-Datei eines Spiels (Issue #13, Stufe 1).

  show(pfad)                             Tokens, Themes und StyleSheets einer Design-Datei oder eines Dokuments mit imports
  extract(dok, design=, into=, out=)     Tokens, Themes und Library-StyleSheets eines Dokuments in eine Design-Datei
                                         ziehen und im Dokument durch imports ersetzen. Gibt es die Design-Datei schon,
                                         wird sie ergaenzt (gleiche Werte werden zusammengelegt, Widersprueche gemeldet).
"""
import json
import os

import rui_core as core

DESIGN_DIR = "design"
EXAMPLES = os.path.join(core.ROOT, "schema", "examples")


def _dm():
    return core._design()


def default_design_path(doc, into=None):
    if into:
        root, cfg = core.load_project(into)
        if cfg.get("design"):
            return os.path.realpath(os.path.join(root, cfg["design"]))
        return os.path.join(root, DESIGN_DIR, core.slug(doc["meta"]["name"]) + ".design.json")
    return os.path.join(core.ROOT, DESIGN_DIR, core.slug(doc["meta"]["name"]) + ".design.json")


def extract(path, design=None, into=None, out=None, name=None):
    p = core.resolve(path)
    doc = core._load_json(p)
    target = core.resolve(out, must_exist=False) if out else p
    if os.path.realpath(target).startswith(os.path.realpath(EXAMPLES) + os.sep):
        raise core.RuiError("schema/examples/ sind Referenzen und bleiben unveraendert: mit --out ein neues Dokument angeben")
    if not target.endswith(".json"):
        raise core.RuiError("Dokumente enden auf .json")
    dpath = core.resolve(design, must_exist=False) if design else default_design_path(doc, into)
    if not dpath.endswith(".design.json"):
        raise core.RuiError("Design-Dateien enden auf .design.json")
    dm = _dm()
    existing = None
    if os.path.exists(dpath):
        try:
            existing = dm.load_design(dpath)
        except dm.DesignError as e:
            raise core.RuiError(str(e))
    try:
        new_doc, new_design = dm.extract(doc, target, dpath, existing,
                                         name=name or os.path.basename(dpath)[:-len(".design.json")])
    except dm.DesignError as e:
        raise core.RuiError(str(e))
    errs = dm.schema_errors(new_design)
    if errs:
        raise core.RuiError("Design-Datei waere ungueltig:\n  " + "\n  ".join(errs))
    moved = [s["id"] for s in doc.get("stylesheets", []) if s["role"] in dm.DESIGN_ROLES]
    core._write_atomic(dpath, json.dumps(new_design, indent=2, ensure_ascii=False) + "\n")
    core._write_atomic(target, json.dumps(new_doc, indent=2, ensure_ascii=False) + "\n")
    res = core.validate(core.rel(target))
    return {"design": core.rel(dpath), "document": core.rel(target), "moved": moved,
            "merged": existing is not None, "imports": new_doc["imports"], **res}


def show(path):
    p = core.resolve(path)
    data = core._load_json(p)
    dm = _dm()
    if p.endswith(".design.json"):
        design = data
    else:
        if not data.get("imports"):
            raise core.RuiError("Dokument hat keine imports (keine Design-Datei eingebunden)")
        design = dm.load_design(dm.import_path(p, data["imports"][0]))
    sheets = []
    for s in design.get("stylesheets", []):
        sheets.append({"id": s["id"], "role": s["role"], "tokens": sorted(s.get("tokens", {})),
                       "rules": len(s.get("rules", []))})
    return {"name": design["name"], "themes": design.get("themes"), "imageStyle": design.get("imageStyle"),
            "stylesheets": sheets,
            "hint": "Nur diese Tokens benutzen ({\"$token\": \"Name\"}); Theme-Namen (z. B. Primary) vor Grundfarben."}
