"""Nachbau allein aus spec.json: UI-Dokument mit Komponenten, deren Texturen per Code aus den Zahlen gezeichnet sind.

Eingabe ist nur die Spez der Analyse (ref2ui/analyze.py). Die Vorlage wird hier nie gelesen, ausser am Schluss zum
Messen (reference), und dann nur als Vergleichsbild.

  Tafel / Viereck   ein ImageLabel, Textur = spec.draw(spec)
  Balken            Instanz der Komponente ProgressBar (Design-Datei, im Export eine React-Komponente mit Eingabe
                    value): Track (Schiene), FillArea > Fill (9-Slice, Breite = Wert), Glint (Glanz, Lage = Wert).
                    Fill.Size.X.Scale und Glint.Position.X.Scale sind der Wert 0..1. Form = Median der gemessenen Balken.
  Schleier          Frame mit Farbe und UIGradient (Transparenz)
  Text              TextLabel; Schnitt je Rolle (ROLE_FACE, Annahme), Grösse und Lage aus dem Kasten der Tinte,
                    Kontur (UIStroke), Verlauf (UIGradient), Schatten (zweiter TextLabel)
  Bild / Icon       Platzhalter-Frame mit RuiSlot und Beschreibung (eigenes Bild oder Vektor nötig)

  build(spec.json, out)   schreibt <out>/<name>.rui.json, assets/spec/*.png, optional render.png und Messung
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from . import build as B
from . import config
from . import layers as L
from . import spec as S

# Montserrat (Schrift der Rollen, wenn die Spez nichts Genaueres sagt): Masse in em
ASC, DESC, CAP, XH, TALL, DEEP = 0.968, 0.251, 0.700, 0.53, 0.742, 0.20
# Schnitt je Rolle: Annahme aus dem Stil der Vorlage, bis die Analyse den Schnitt je Text misst
ROLE_FACE = {"heavy": ("Heavy", "Italic"), "name": ("ExtraBold", "Italic"), "name-gold": ("Heavy", "Italic"),
             "rarity": ("ExtraBold", "Italic"), "caps": ("Bold", "Normal"), "soft": ("Medium", "Italic"),
             "plain": ("SemiBold", "Normal")}
TEXT_PAD = 40                                # Luft je Seite, damit ein Text nie umbricht
SLOT_COLOR = "#9A96B4"


def _save(rgba, path):
    Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA").save(path)


def _ink(text):
    """Wie weit ein Text über und unter die Grundlinie reicht (em), aus den Zeichen."""
    top = max([TALL if ch in "bdfhklt/()[]{}|" else CAP if (ch.isupper() or ch.isdigit() or ch in "#%&$?!") else XH
               for ch in text if not ch.isspace()] or [CAP])
    deep = max([DEEP if ch in "gjpqy,;/()[]{}|" else 0.0 for ch in text] or [0.0])
    return top, deep


def text_style(t):
    """Satz eines Textes aus seiner Spez: Schriftgrad (em), Grundlinie und Anker im Bild, Schnitt, Farben, Kontur."""
    font = t.get("font") or {}
    role = font.get("role") or "plain"
    bx, by, bw, bh = t.get("ink_box") or t["box"]
    top, deep = _ink(t.get("text") or "")
    em = max(4.0, bh / (top + deep))
    align = {"left": "Left", "right": "Right", "center": "Center"}.get(t.get("align") or "left", "Left")
    return {"em": em, "base": by + top * em, "top": top, "deep": deep, "align": align, "ink_w": bw,
            "anchor": bx if align == "Left" else bx + bw / 2.0 if align == "Center" else bx + bw,
            "family": font.get("family") or "Montserrat", "role": role,
            "weight": font.get("weight") or ROLE_FACE.get(role, ("Bold", "Normal"))[0],
            "style": font.get("style") or ROLE_FACE.get(role, ("Bold", "Normal"))[1],
            "color": t.get("color") or "#FFFFFF", "gradient": t.get("gradient"), "outline": t.get("outline"),
            "shadow": t.get("shadow") if t.get("outline") else None}


def text_label(st, nid, name, origin, text, color=None, top=None, bottom=None):
    """TextLabel(s) aus einem Satz (text_style): Grösse aus dem Schriftgrad, Lage so, dass die Tinte am gemessenen
    Ort sitzt; Kontur als UIStroke, Verlauf als UIGradient, Schatten als zweiter TextLabel darunter.
    text, color, top, bottom dürfen Eingaben einer Komponente sein ({"$input": name}); sonst gelten die Werte des Satzes."""
    em = st["em"]
    size = round(em * (ASC + DESC), 1)
    lh = int(math.ceil(size))
    y = st["base"] - ASC * em - (lh - size) / 2.0
    w = st["ink_w"] + 2 * TEXT_PAD
    x = st["anchor"] - (0 if st["align"] == "Left" else w / 2.0 if st["align"] == "Center" else w)
    ol, gr, sh = st.get("outline"), st.get("gradient"), st.get("shadow")
    solid = color if color is not None else st["color"]
    props = {"Position": B.U2(x - origin[0], y - origin[1]), "Size": B.U2(w, lh), "BackgroundTransparency": 1, "BorderSizePixel": 0,
             "Text": text, "FontFace": B.font_value({"family": st["family"], "weight": st["weight"], "style": st["style"]}),
             "TextSize": size, "TextColor3": B.C3("#FFFFFF") if gr else (solid if isinstance(solid, dict) else B.C3(solid)),
             "TextXAlignment": B.E("TextXAlignment", st["align"]), "TextYAlignment": B.E("TextYAlignment", "Center")}

    def stroke(sid, col):
        return {"id": sid, "name": "Stroke", "className": "UIStroke", "properties": {
            "ApplyStrokeMode": B.E("ApplyStrokeMode", "Contextual"), "Color": B.C3(col), "Thickness": ol["thickness"],
            "LineJoinMode": B.E("LineJoinMode", "Round")}}
    node = {"id": nid, "name": name, "className": "TextLabel", "properties": props,
            "attributes": {"RuiFontRole": st["role"]}, "children": []}
    if ol:
        node["children"].append(stroke(nid + "-stroke", ol["color"]))
    if gr:
        # gemessen bei etwa 15 % und 85 % der Tintenhöhe; der Verlauf läuft über die ganze Zeile des TextLabels
        ink0, ink_h = st["base"] - st["top"] * em, (st["top"] + st["deep"]) * em
        t0, t1 = (ink0 + 0.15 * ink_h - y) / lh, (ink0 + 0.85 * ink_h - y) / lh
        c0, c1 = top if top is not None else gr["top"], bottom if bottom is not None else gr["bottom"]
        kps = [{"time": 0, "color": c0}, {"time": round(min(max(t0, 0.01), 0.98), 4), "color": c0},
               {"time": round(min(max(t1, t0 + 0.01), 0.99), 4), "color": c1}, {"time": 1, "color": c1}]
        node["children"].append({"id": nid + "-gradient", "name": "Gradient", "className": "UIGradient", "properties": {
            "Rotation": 90, "Color": {"$type": "ColorSequence", "keypoints": kps}}})
    if not node["children"]:
        del node["children"]
    out = [node]
    if sh and ol:
        sp = dict(props, TextColor3=B.C3(sh["color"]), Position=B.U2(x - origin[0], y - origin[1] + sh["dy"]))
        out.insert(0, {"id": nid + "-shadow", "name": name + "Shadow", "className": "TextLabel", "properties": sp,
                       "attributes": {"RuiShadow": True}, "children": [stroke(nid + "-shadow-stroke", sh["color"])]})
    return out


def text_nodes(t, origin):
    """TextLabel(s) eines Textes der Spez (ohne Komponente)."""
    return text_label(text_style(t), t["id"], B._inst_name(t["id"]), origin, t.get("text") or "")


BAR_EXTRA = 64
ICON_SCALE = 2                               # Icons doppelt so gross zeichnen wie ihr Kasten                               # so viel länger wird der Balken gezeichnet, damit das Ende der Füllung frei steht


def bar_groups(comps):
    """Balken der Spez zu Komponenten bündeln: gleiche Breite und gleiche Art Glanz = eine Komponente mit einer Form.
    Die Form (x0, x1, Radius, Weichheit des Endes, Höhe) ist der Median der gemessenen Balken; Farben bleiben je Balken.
    Liefert {Texturname: Gruppe} und die Gruppen (häufigste zuerst, sie heisst ProgressBar)."""
    groups = {}
    for name, e in comps.items():
        sp = e.get("spec")
        if sp and sp["kind"] == "bar":
            groups.setdefault((sp["size"][0], (sp.get("glint") or {}).get("kind")), []).append(name)
    out, by_tex = [], {}
    for k, (key, names) in enumerate(sorted(groups.items(), key=lambda q: (-len(q[1]), q[0][0]))):
        sps = [comps[n]["spec"] for n in names]
        med = lambda f: float(np.median([f(sp) for sp in sps]))
        h = max(sp["size"][1] for sp in sps)
        g = {"name": "ProgressBar" if k == 0 else f"ProgressBar{key[0]}x{h}", "textures": names, "size": [key[0], h],
             "capsule": {"x0": round(med(lambda sp: sp["capsule"]["x0"]), 2), "x1": round(med(lambda sp: sp["capsule"]["x1"]), 2),
                         "yc": round(float(np.median([sp["capsule"]["yc"] for sp in sps if sp["size"][1] == h])) * 2) / 2,
                         "radius": round(med(lambda sp: sp["capsule"]["radius"]) * 2) / 2},
             "end_softness": round(med(lambda sp: sp["fill"]["end_softness"]), 2)}
        out.append(g)
        for n in names:
            by_tex[n] = g
    return by_tex, out


def bar_layers(sp, group):
    """Funktionale Ebenen eines Balkens aus der Spez, in der Form der Gruppe und unabhängig vom Wert gezeichnet:

    track: Schiene in voller Grösse.
    fill:  Füllung bei Wert 1 mit frei stehendem weichem Ende, 9-Slice (linkes Ende fest, Mitte mit Verlauf gestreckt,
           Ende fest). Liegt in FillArea (x0..x1): Breite = Wert * Breite(FillArea) + offset.
    glint: Glanz in einem festen Fenster um die Füllgrenze: Lage = Wert * Breite(FillArea) + dx.
    """
    w, h = group["size"]
    c = group["capsule"]
    x0, x1, R, soft = c["x0"], c["x1"], c["radius"], group["end_softness"]
    cut = dict(sp, size=[w, h], capsule=dict(c), fill=dict(sp["fill"], end_softness=soft))
    track = S.bar_parts(cut, 0.5)[0]
    long = dict(cut, size=[w + BAR_EXTRA, h], capsule=dict(c, x1=x1 + BAR_EXTRA))
    _, fill, glint = S.bar_parts(long, (x1 - x0) / (x1 + BAR_EXTRA - x0))     # Füllgrenze genau bei x1
    X0, XW = int(round(x0)), int(round(x1 - x0))
    fx0, fx1 = max(0, int(math.floor(x0 - 1))), int(math.ceil(x1 + soft / 2 + 1))
    cw = fx1 - fx0
    left, right = int(math.ceil(x0 + R + 1)) - fx0, fx1 - int(math.floor(x1 - soft / 2 - 1))
    off = cw - XW
    out = {"track": track, "fill": fill[:, fx0:fx1],
           "geom": {"area": [X0, XW], "fill": {"x": fx0 - X0, "offset": off, "slice": [left, 0, cw - right, h],
                                               "min": round(max(0.0, (left + right - off) / XW), 4)},
                    # darüber ragt das gerade Ende der Füllung aus dem runden Ende der Schiene
                    "max": round((x1 - R - x0) / (x1 - x0), 4)}}
    if glint is not None:
        gl, gr = 28, 20                                          # festes Fenster um die Füllgrenze (alle Varianten gleich gross)
        gx0 = int(round(x1)) - gl
        out["glint"] = glint[:, gx0:gx0 + gl + gr]
        out["geom"]["glint"] = {"dx": gx0 - X0 - XW, "px": [gl + gr, h]}
    return out


def bar_value(sp):
    return round(float(sp["value"]), 4)


def bar_component(group, geom):
    """Definition der React-Komponente eines Balkens (Design-Datei): Eingaben value (0..1) und die drei Texturen."""
    w, h = group["size"]
    X0, XW = geom["area"]
    f = geom["fill"]
    base = {"BackgroundTransparency": 1, "BorderSizePixel": 0}
    val = {"$input": "value"}
    kids = [{"id": "fill", "name": "Fill", "className": "ImageLabel", "properties": {
        **base, "Image": {"$input": "fill"}, "Position": B.U2(f["x"], 0), "ZIndex": 1,
        "Size": {"$type": "UDim2", "value": [val, f["offset"], 1, 0]},
        "ScaleType": B.E("ScaleType", "Slice"), "SliceCenter": {"$type": "Rect", "value": f["slice"]}},
        "attributes": {"RuiLayer": "fill", "RuiValueMin": f["min"], "RuiValueMax": geom["max"]}}]
    inputs = {"value": {"type": "number", "default": 0.5, "description": "Füllstand 0..1: Fill.Size.X.Scale und Glint.Position.X.Scale"},
              "track": {"type": "Content", "required": True, "description": "Schiene (Textur aus der Spez gezeichnet)"},
              "fill": {"type": "Content", "required": True, "description": "Füllung, 9-Slice (Textur aus der Spez gezeichnet)"}}
    if geom.get("glint"):
        g = geom["glint"]
        kids.append({"id": "glint", "name": "Glint", "className": "ImageLabel", "properties": {
            **base, "Image": {"$input": "glint"}, "ZIndex": 2,
            "Position": {"$type": "UDim2", "value": [val, g["dx"], 0, 0]}, "Size": B.U2(g["px"][0], g["px"][1])},
            "attributes": {"RuiLayer": "glint"}})
        inputs["glint"] = {"type": "Content", "required": True, "description": "Glanz an der Füllgrenze (Textur aus der Spez gezeichnet)"}
    root = {"id": "root", "name": group["name"], "className": "Frame", "properties": {**base, "Size": B.U2(w, h)},
            "attributes": {"RuiComponent": "ProgressBar"},
            "children": [
                {"id": "track", "name": "Track", "className": "ImageLabel", "properties": {
                    **base, "Image": {"$input": "track"}, "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "ZIndex": 1},
                    "attributes": {"RuiLayer": "track"}},
                {"id": "fillarea", "name": "FillArea", "className": "Frame", "properties": {
                    **base, "Position": B.U2(X0, 0), "Size": {"$type": "UDim2", "value": [1, XW - w, 1, 0]}, "ZIndex": 2},
                    "attributes": {"RuiLayer": "area"}, "children": kids}]}
    c = group["capsule"]
    return {"description": f"Balken mit Wert, allein aus der Spez gebaut ({len(group['textures'])} gemessene Balken, Form = Median: "
                           f"x0 {c['x0']}, x1 {c['x1']}, Radius {c['radius']}). Breiter machen geht: die Enden bleiben fest.",
            "inputs": inputs, "root": root}


def build_doc(spec, out, name="SpecUI", components=True, info=None):
    """UI-Dokument allein aus der Spez. Schreibt die Texturen nach <out>/assets/spec und gibt (Dokument, Design-Datei)
    zurück. components=False: nur die Balken sind Komponenten, alles andere gewöhnliche Knoten."""
    from .slots import file_url
    out = Path(out)
    adir = out / "assets" / "spec"
    adir.mkdir(parents=True, exist_ok=True)
    W, H = spec["source"]["size"]
    comps = spec["components"]
    assets, seen, bars = [], set(), {}
    bar_of, groups = bar_groups(comps)
    design = {}

    def asset(tex, role, make):
        aid = f"spec-{tex}-{role}".lower() if role else f"spec-{tex}".lower()
        if aid not in seen:
            seen.add(aid)
            rgba = make()
            rel = f"assets/spec/{tex}{'-' + role if role else ''}.png"
            _save(rgba, out / rel)
            assets.append({"id": aid, "kind": "image", "name": tex + (role.capitalize() if role else ""),
                           "source": {"file": rel, "preview": file_url(out / rel), "generatedBy": "ref2ui/spec_build"},
                           "size": {"$type": "Vector2", "value": [int(rgba.shape[1]), int(rgba.shape[0])]}})
        return aid

    items = ([("inst", i) for i in spec["instances"]] + [("image", i) for i in spec["images"]] + [("text", t) for t in spec["texts"]])
    kids = {}
    for kind, it in items:
        kids.setdefault(it.get("parent"), []).append((it.get("z") or 0, it.get("order") or 0, kind, it))

    def bar_use(it):
        """Balken als Instanz der React-Komponente: (Name, Eingaben, Versatz in y). Legt Definition und Texturen an."""
        tex, g = it["spec"], bar_of[it["spec"]]
        sp = comps[tex]["spec"]
        if tex not in bars:
            bars[tex] = bar_layers(sp, g)
        lay = bars[tex]
        if g["name"] not in design:
            design[g["name"]] = bar_component(g, lay["geom"])
        cprops = {"value": round(it["value"] if it.get("value") is not None else bar_value(sp), 4)}
        for role in ("track", "fill") + (("glint",) if "glint" in lay else ()):
            cprops[role] = {"$type": "Content", "asset": asset(tex, role, lambda role=role: lay[role])}
        return g["name"], cprops, int(round(sp["capsule"]["yc"] - g["capsule"]["yc"]))

    icons = spec.get("icons") or {}

    def icon_use(it):
        """Icon eines Bild-Eintrags als Content-Wert: allein aus den Vielecken der Spez gezeichnet (doppelt so gross, bleibt scharf)."""
        ic = icons.get(it.get("icon") or "")
        if not ic:
            return None
        from . import icon_spec
        return {"$type": "Content", "asset": asset("icon-" + it["icon"], "", lambda: icon_spec.draw(ic, ICON_SCALE))}

    plan = None
    if components:
        from .spec_components import Planner
        ordered = {p: [(k, it) for _, _, k, it in sorted(lst, key=lambda q: (q[0], q[1]))] for p, lst in kids.items()}
        plan = Planner(spec, ordered, bar_use, lambda tex: {"$type": "Content", "asset": asset(tex, "", lambda: S.draw(comps[tex]["spec"]))},
                       design, icon_use).plan()
        if info is not None:
            info["skipped"] = plan.skipped

    def make(kind, it, origin, zi):
        nid = it["id"]
        x, y, w, h = [int(round(v)) for v in it["box"]]
        if plan and kind == "inst" and nid in plan.member:
            # Instanz einer Komponente: Aufbau und Kinder stehen in der Design-Datei, hier nur die Eingaben
            cname = plan.member[nid]
            at = {"RuiComponent": cname, "RuiSpec": it["spec"]}
            if it.get("variant"):
                at["RuiVariant"] = it["variant"]
            return [{"id": nid, "name": B._inst_name(nid), "className": plan.defs[cname]["root"]["className"],
                     "component": {"name": cname, "props": plan.props(cname, it)},
                     "properties": {"Position": B.U2(x - origin[0], y - origin[1]), "ZIndex": zi}, "attributes": at}]
        if kind == "text":
            nodes = text_nodes(it, origin)
            for nd in nodes:
                nd["properties"]["ZIndex"] = zi
            return nodes
        props = {"Position": B.U2(x - origin[0], y - origin[1]), "Size": B.U2(w, h), "BackgroundTransparency": 1,
                 "BorderSizePixel": 0, "ZIndex": zi}
        node = {"id": nid, "name": B._inst_name(nid), "className": "Frame", "properties": props}
        at, own = {}, []
        if kind == "image":
            at = {"RuiSlot": it.get("slot") or "image", "RuiDescription": it.get("description") or ""}
            img = icon_use(it)
            if img:                                              # Icon: aus den Vielecken der Spez gezeichnet
                node["className"] = "ImageLabel"
                props["Image"] = img
                at["RuiIcon"] = it["icon"]
            else:                                                # Bild: nicht aus Zahlen baubar. Sichtbarer Platzhalter
                props.update({"BackgroundTransparency": 0.86, "BackgroundColor3": B.C3(SLOT_COLOR)})
            if it.get("component"):
                at["RuiComponent"] = it["component"]
                if it.get("variant"):
                    at["RuiVariant"] = it["variant"]
        elif it.get("veil"):
            v = it["veil"]
            a0, a1 = v["alpha_0_at"], v["alpha_1_at"]
            ts = sorted({0.0, 1.0} | {round(a / h, 4) for a in (a0, a1) if 0.0 < a / h < 1.0})
            kp = [(t, round(1.0 - min(max((t * h - a0) / (a1 - a0), 0.0), 1.0), 4)) for t in ts]
            props.update({"BackgroundTransparency": 0, "BackgroundColor3": B.C3(v["color"])})
            own.append({"id": nid + "-gradient", "name": "Gradient", "className": "UIGradient", "properties": {
                "Rotation": 90 if v.get("direction", "down") == "down" else 270, "Transparency": B.NS(kp)}})
            at = {"RuiComponent": "Veil"}
        else:
            e = comps.get(it.get("spec") or "")
            sp = (e or {}).get("spec")
            if it.get("component") and it["component"] != "group":
                at["RuiComponent"] = it["component"]
                if it.get("variant"):
                    at["RuiVariant"] = it["variant"]
            if sp and sp["kind"] == "bar":
                # Balken = Instanz der React-Komponente: Wert und Texturen als Eingaben, Aufbau in der Design-Datei
                cname, cprops, dy = bar_use(it)
                return [{"id": nid, "name": B._inst_name(nid), "className": "Frame",
                         "component": {"name": cname, "props": cprops},
                         "properties": {"Position": B.U2(x - origin[0], y + dy - origin[1]), "ZIndex": zi},
                         "attributes": {"RuiComponent": "ProgressBar", "RuiSpec": it["spec"], "RuiValue": cprops["value"]}}]
            elif sp:
                tex = it["spec"]
                node["className"] = "ImageLabel"
                props["Image"] = {"$type": "Content", "asset": asset(tex, "", lambda: S.draw(sp))}
                at["RuiSpec"] = tex
            elif it.get("clip"):
                props["ClipsDescendants"] = True
        if at:
            node["attributes"] = at
        ch = [nd for j, (_, _, k, c) in enumerate(sorted(kids.get(nid, []), key=lambda q: (q[0], q[1])))
              for nd in make(k, c, (x, y), j + 1 + len([o for o in own if o["className"] != "UIGradient"]))]
        if own or ch:
            node["children"] = own + ch
        return [node]

    top = [{"id": "background", "name": "Background", "className": "Frame", "properties": {
        "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "BackgroundTransparency": 0, "BackgroundColor3": B.C3("#0C0A12"),
        "BorderSizePixel": 0}, "attributes": {"RuiSlot": "background", "RuiDescription": "Hintergrundbild: eigenes Bild nötig"}}]
    for j, (_, _, k, it) in enumerate(sorted(kids.get(None, []), key=lambda q: (q[0], q[1]))):
        top += make(k, it, (0, 0), j + 2)
    root = {"id": "ref-gui", "className": "ScreenGui", "name": name,
            "properties": {"ResetOnSpawn": False, "ZIndexBehavior": B.E("ZIndexBehavior", "Sibling"),
                           "IgnoreGuiInset": True, "ScreenInsets": B.E("ScreenInsets", "None")},
            "children": top}
    root, sheets = B._stage(root, W, H)
    doc = {"$schema": "../roblox-ui-document.schema.json", "schemaVersion": 2, "target": "roblox",
           "meta": {"name": name, "description": "Allein aus spec.json gebaut (ref2ui spec-build): Texturen per Code aus Zahlen, "
                                                  "kein Pixel der Vorlage. Bilder und Icons sind Platzhalter (RuiSlot).",
                    "generator": f"swissui-studio/ref2ui-{config.VERSION}",
                    "designViewport": {"$type": "Vector2", "value": [W, H]}},
           "stylesheets": sheets, "assets": assets, "root": root}
    if plan:
        design.update(plan.defs)
    dfile = None
    if design:
        dfile = {"$schema": "../../schema/rui.design.schema.json", "designVersion": 1, "name": name,
                 "description": "Komponenten allein aus spec.json (ref2ui spec-build). Texturen stehen als Assets im Dokument.",
                 "stylesheets": [], "components": design}
        doc["imports"] = [f"design/{name}.design.json"]
    return B._order(doc), dfile


def resolved(doc, doc_path):
    """Dokument mit eingesetzten Komponenten (schema/design.py), für Renderer und Messung."""
    import importlib.util
    f = Path(__file__).resolve().parent.parent / "schema" / "design.py"
    sp = importlib.util.spec_from_file_location("rui_schema_design", f)
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    merged, errs = mod.resolve(doc, str(doc_path))
    if errs:
        raise ValueError("Design-Datei: " + "; ".join(errs[:5]))
    return merged


def measure(render_png, reference, spec, out):
    """Rendering des Nachbaus gegen die Vorlage: Treue (dE < 8) im ganzen Bild und auf der Fläche der Komponenten
    (ohne Text- und Bild-Kästen, dort stehen Platzhalter). Schreibt vergleich.jpg und abweichung.png."""
    import tempfile
    from . import analyze
    W, H = spec["source"]["size"]
    ref = np.asarray(Image.open(reference).convert("RGB").resize((W, H))).astype(np.float32)
    img = np.asarray(Image.open(render_png).convert("RGB").resize((W, H))).astype(np.float32)
    de = L.delta_e(L.srgb_to_lab(img / 255.0), L.srgb_to_lab(ref / 255.0))
    with tempfile.TemporaryDirectory() as tmp:
        mask = analyze.preview(spec, tmp, reference).get("mask")
    res = {"all": round(float((de < 8).mean()), 4)}
    if mask is not None and mask.any():
        res.update({"components": round(float((de[mask] < 8).mean()), 4), "covered": round(float(mask.mean()), 3)})
    out = Path(out)
    side = np.concatenate([ref, np.full((8, W, 3), 10.0, np.float32), img], 0)
    Image.fromarray(side.astype(np.uint8)).save(out / "vergleich.jpg", quality=90)
    heat = np.clip(de * 12, 0, 255)[..., None].repeat(3, -1)
    if mask is not None:
        heat[~mask] *= 0.35                                      # ausserhalb der gemessenen Fläche gedimmt
    Image.fromarray(heat.astype(np.uint8)).save(out / "abweichung.png")
    res["files"] = [str(out / "vergleich.jpg"), str(out / "abweichung.png")]
    return res


def build(spec_path, out, name="SpecUI", render=True, reference=None, log=print, components=True):
    spec = json.loads(Path(spec_path).read_text())
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    info = {}
    doc, design = build_doc(spec, out, name, components, info)
    dp = out / f"{name}.rui.json"
    dp.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    res = {"doc": str(dp), "assets": len(doc["assets"])}
    if design:
        (out / "design").mkdir(exist_ok=True)
        (out / "design" / f"{name}.design.json").write_text(json.dumps(design, ensure_ascii=False, indent=1))
        res["design"] = str(out / "design" / f"{name}.design.json")
        res["components"] = sorted(design["components"])
        if info.get("skipped"):
            res["not_components"] = info["skipped"]
    log(f"[spec-build] Dokument {dp} ({len(doc['assets'])} Texturen aus der Spez gezeichnet"
        + (f", Komponenten: {', '.join(sorted(design['components']))}" if design else "") + ")")
    if render:
        from .render import Renderer
        W, H = spec["source"]["size"]
        flat = dp
        if design:                                               # der Renderer kennt keine imports: Komponenten vorher einsetzen
            flat = out / f"{name}.resolved.rui.json"
            flat.write_text(json.dumps(resolved(doc, dp), ensure_ascii=False))
        r = Renderer("")
        try:
            r.render(flat, out / "render.png", W, H)
        finally:
            r.close()
        res["render"] = str(out / "render.png")
        if reference:
            m = measure(out / "render.png", reference, spec, out)
            res["measure"] = m
            log(f"[spec-build] Treue gegen die Vorlage: ganzes Bild {m['all'] * 100:.1f} %"
                + (f", Fläche der Komponenten {m['components'] * 100:.1f} % ({m['covered'] * 100:.0f} % des Bildes)" if "components" in m else ""))
    return res
