"""Aus den herausgerechneten Texturen echte Komponenten machen (Design-Datei, schema/design.py).

Eine Komponente ist hier ein fester Aufbau: Wurzel-Textur plus Kinder an immer derselben Stelle relativ zur Wurzel.
Was sich je Instanz unterscheidet (Rahmen je Variante, Kartenbild, Text-Stücke, Status-Icon), wird eine Eingabe.

  plan(scene, layers, textures)   wählt, welche Bausteine der Szene Komponenten-Instanzen werden, legt die Kinder
                                  auf eine gemeinsame Lage (das verändert die Platzierung: danach neu messen) und
                                  gibt die Definitionen zurück.
  design_file(plan, name)         Design-Datei mit components.

Regeln:
  - Kinder einer Instanz heissen "<id der Instanz>-<rolle>"; gleiche Rolle = gleiches Kind der Komponente.
  - Verschachtelte Komponenten gibt es in Definitionen nicht: Die Komponente mit mehr Instanzen gewinnt, bei
    Gleichstand die äussere. Was innen liegt, wird ein gewöhnliches Kind (LevelBadge in UnitCard).
  - Behälter, in denen andere Komponenten liegen (Fenster, Detail-Tafel), bleiben gewöhnliche Knoten.
  - Instanzen einer Komponente müssen gleich gross sein (9-Slice-Komponenten bleiben vorerst gewöhnliche Knoten).
"""
from __future__ import annotations

import numpy as np

from . import build


def _camel(role):
    parts = role.split("-")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def _tag(comp, variant):
    return comp + "_" + "".join(p.capitalize() for p in variant.split("-"))


def plan(scene, layers, textures):
    by_id = {u["id"]: (t, u) for t in textures for u in t["uses"]}
    nodes = {n["id"]: n for n in scene["nodes"]}
    kids = {}
    for n in scene["nodes"]:
        kids.setdefault(n["parent"], []).append(n)
    paint = {l["id"]: k for k, l in enumerate(layers)}

    def desc(nid):
        for c in kids.get(nid, []):
            yield c
            yield from desc(c["id"])

    def is_comp(n):
        return n["kind"] == "panel" and n.get("component") and n["id"] in by_id

    # 1 Gruppen, die sich als Komponente eignen: gleiche Grösse, kein 9-Slice, Kinder nach Rollen benannt
    groups = {}
    for n in scene["nodes"]:
        if is_comp(n):
            groups.setdefault(n["component"], []).append(n)
    eligible = {}
    for comp, inst in groups.items():
        sizes = {(by_id[n["id"]][1]["w"], by_id[n["id"]][1]["h"]) for n in inst}
        ok = len(sizes) == 1 and not any(by_id[n["id"]][0].get("slice") for n in inst)
        for n in inst:
            for d in desc(n["id"]):
                if not d["id"].startswith(n["id"] + "-") or d["kind"] == "group":
                    ok = False
                elif d["id"] in by_id and by_id[d["id"]][0].get("slice"):
                    ok = False
        if ok:
            eligible[comp] = inst
    count = {c: len(i) for c, i in eligible.items()}

    # 2 Auswahl von oben nach unten: mehr Instanzen gewinnt, bei Gleichstand die äussere
    chosen = []

    def visit(pid):
        for n in kids.get(pid, []):
            if is_comp(n) and n["component"] in eligible:
                inner = max([count.get(d.get("component"), 0) for d in desc(n["id"]) if is_comp(d)] + [0])
                if count[n["component"]] >= inner:
                    chosen.append(n)
                    continue
            visit(n["id"])
    visit(None)
    by_comp = {}
    for n in chosen:
        by_comp.setdefault(n["component"], []).append(n)

    # 3 Definitionen: gemeinsame Lage je Rolle, Eingaben für alles, was sich unterscheidet
    defs, instances, moved = {}, {}, 0
    for comp, inst in by_comp.items():
        roles, order = {}, []
        tmpl = max(inst, key=lambda n: sum(1 for d in desc(n["id"]) if d["id"] in by_id))
        for n in [tmpl] + [i for i in inst if i is not tmpl]:
            for d in sorted((d for d in desc(n["id"]) if d["id"] in by_id), key=lambda d: paint[d["id"]]):
                r = d["id"][len(n["id"]) + 1:]
                if r not in roles:
                    roles[r] = {}
                    order.append(r)
                roles[r][n["id"]] = d
        t0, u0 = by_id[inst[0]["id"]]
        w, h = int(u0["w"]), int(u0["h"])
        inputs, children, props = {}, [], {n["id"]: {} for n in inst}
        root_tex = {by_id[n["id"]][0]["name"] for n in inst}
        if len(root_tex) > 1:
            inputs["texture"] = {"type": "Content", "required": True, "description": "Textur der Wurzel (je Variante)"}
            for n in inst:
                props[n["id"]]["texture"] = by_id[n["id"]][0]["name"]
        bad = False
        for z, r in enumerate(order, 1):
            members = roles[r]
            kind = {d["kind"] for d in members.values()}
            tex_names = {by_id[d["id"]][0]["name"] for d in members.values()}
            rel = {}
            for iid, d in members.items():
                t, u = by_id[d["id"]]
                ru = by_id[iid][1]
                rel[iid] = (int(round(u["x"])) - int(round(ru["x"])), int(round(u["y"])) - int(round(ru["y"])), int(u["w"]), int(u["h"]))
            sizes = {(v[2], v[3]) for v in rel.values()}
            if len(sizes) == 1:
                rx = int(np.median([v[0] for v in rel.values()]))
                ry = int(np.median([v[1] for v in rel.values()]))
                rw, rh = next(iter(sizes))
            else:
                # verschieden grosse Stücke (Texte): gemeinsame Box, jede Textur wird darauf erweitert
                rx, ry = min(v[0] for v in rel.values()), min(v[1] for v in rel.values())
                rw = max(v[0] + v[2] for v in rel.values()) - rx
                rh = max(v[1] + v[3] for v in rel.values()) - ry
                for iid, d in members.items():
                    t, u = by_id[d["id"]]
                    if len(t["uses"]) != 1:
                        bad = True
                        break
                    ox, oy = rel[iid][0] - rx, rel[iid][1] - ry
                    rgb = np.zeros((rh, rw, 3), np.float32)
                    a = np.zeros((rh, rw), np.float32)
                    rgb[oy:oy + rel[iid][3], ox:ox + rel[iid][2]] = t["rgb"]
                    a[oy:oy + rel[iid][3], ox:ox + rel[iid][2]] = t["a"]
                    for key in ("seen_mask", "shape"):
                        if t.get(key) is not None:
                            m = np.zeros((rh, rw), bool)
                            m[oy:oy + rel[iid][3], ox:ox + rel[iid][2]] = t[key]
                            t[key] = m
                    t["rgb"], t["a"] = rgb, a
                    u["w"], u["h"] = rw, rh
            if bad:
                break
            for iid, d in members.items():
                t, u = by_id[d["id"]]
                ru = by_id[iid][1]
                nx, ny = int(round(ru["x"])) + rx, int(round(ru["y"])) + ry
                if (nx, ny) != (int(round(u["x"])), int(round(u["y"]))):
                    moved += 1
                u["x"], u["y"] = nx, ny
            child = {"id": r, "name": build._inst_name(r), "className": "ImageLabel", "properties": {
                "Position": build.U2(rx, ry), "Size": build.U2(rw, rh), "BackgroundTransparency": 1,
                "BorderSizePixel": 0, "ZIndex": z}}
            at = {}
            if len(tex_names) == 1 and len(members) == len(inst):
                child["properties"]["Image"] = {"$tex": next(iter(tex_names))}
            else:
                key = _camel(r) + "Image"
                inputs[key] = {"type": "Content", "description": f"Bild für {r}"}
                if len(members) == len(inst):
                    inputs[key]["required"] = True
                child["properties"]["Image"] = {"$input": key}
                for iid, d in members.items():
                    props[iid][key] = by_id[d["id"]][0]["name"]
            if kind == {"text"}:
                tkey = _camel(r) + "Text"
                inputs[tkey] = {"type": "string", "description": f"Wortlaut von {r} (in dieser Stufe ein Bild-Stück)"}
                at["RuiText"] = {"$input": tkey}
                roles_font = {d.get("font_role") for d in members.values()}
                if len(roles_font) == 1 and None not in roles_font:
                    at["RuiFontRole"] = next(iter(roles_font))
                for iid, d in members.items():
                    props[iid][tkey] = d.get("text", "")
            elif kind == {"slot"}:
                at["RuiSlot"] = next(iter(members.values())).get("slot_kind", "")
            sub = {d.get("component") for d in members.values()}
            if len(sub) == 1 and None not in sub:
                at["RuiComponent"] = next(iter(sub))
            if at:
                child["attributes"] = at
            children.append(child)
        if bad:
            continue
        root = {"id": "root", "name": comp, "className": "ImageLabel", "properties": {
            "Size": build.U2(w, h), "BackgroundTransparency": 1, "BorderSizePixel": 0,
            "Image": {"$input": "texture"} if "texture" in inputs else {"$tex": next(iter(root_tex))}},
            "attributes": {"RuiComponent": comp}}
        if children:
            root["children"] = children
        variants = sorted({n.get("variant") for n in inst if n.get("variant")})
        d = {"description": f"Aus der Vorlage herausgerechnet (ref2ui components), {len(inst)} Instanz(en).", "root": root}
        if inputs:
            d["inputs"] = inputs
        if variants:
            d["variants"] = {v: {"tags": [_tag(comp, v)]} for v in variants}
        defs[comp] = d
        for n in inst:
            instances[n["id"]] = {"name": comp, "variant": n.get("variant"), "props": props[n["id"]]}
    return {"components": defs, "instances": instances, "moved": moved,
            "summary": [{"name": c, "instances": len(by_comp[c]), "inputs": sorted(defs[c].get("inputs", {})),
                         "children": len(defs[c]["root"].get("children", []))} for c in defs]}


def _resolve_tex(obj, asset_of):
    """{"$tex": Texturname} -> Content mit Asset-id (Definitionen) bzw. Texturname -> Content (Eingaben)."""
    if isinstance(obj, dict):
        if set(obj) == {"$tex"}:
            return {"$type": "Content", "asset": asset_of(obj["$tex"])}
        return {k: _resolve_tex(v, asset_of) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve_tex(v, asset_of) for v in obj]
    return obj


def design_file(pl, name, asset_of):
    return {"$schema": "../../schema/rui.design.schema.json", "designVersion": 1, "name": name,
            "description": "Komponenten aus eigener Grafik (ref2ui components). Texturen stehen als Assets im Dokument.",
            "stylesheets": [], "components": _resolve_tex(pl["components"], asset_of)}


def instance_node(nid, inst, pl, asset_of):
    """component-Angabe für einen Dokument-Knoten: Texturnamen der Eingaben werden zu Content-Werten."""
    comp = pl["components"][inst["name"]]
    props = {}
    for k, v in inst["props"].items():
        props[k] = {"$type": "Content", "asset": asset_of(v)} if comp["inputs"][k]["type"] == "Content" else v
    use = {"name": inst["name"], "props": props}
    if inst.get("variant"):
        use["variant"] = inst["variant"]
    return use
