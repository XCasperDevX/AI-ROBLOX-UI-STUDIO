"""Stufe "build": Komponenten-Bibliothek -> Roblox-UI-Dokument (Schema v2).

Jeder Szenen-Baustein wird immer gleich übersetzt (keine freie Generierung):

  group    Frame, transparent
  panel    Frame + UICorner + UIStroke(Border) + UIGradient (Farbe und/oder Ausblenden) [+ UIScale bei Hover]
  text     TextLabel + UIStroke(Contextual, Outline) + UIGradient (Textverlauf)
  bar      Frame (Spur, rund) + Frame (Füllung, Size-Scale = Füllstand)
  divider  Frame
  slot     ImageLabel mit Asset (Ersatzbild); figure -> ViewportFrame + Ersatzbild

Positionen sind Offsets relativ zum Eltern-Element (Design-Auflösung = normalisiertes Bild).
Die Diff-Schleife verändert nur `params` (Box, TextSize, Transparenz, Radius, Konturdicke);
das Dokument wird bei jeder Runde neu aus Szene + Messung + params erzeugt.
"""
from __future__ import annotations

import copy

from . import config

FONT_FAMILY = {
    "FredokaOne": "rbxasset://fonts/families/FredokaOne.json",
    "GothamSSm": "rbxasset://fonts/families/GothamSSm.json",
    "Montserrat": "rbxasset://fonts/families/Montserrat.json",
    "LuckiestGuy": "rbxasset://fonts/families/LuckiestGuy.json",
    "Bangers": "rbxasset://fonts/families/Bangers.json",
    "Nunito": "rbxasset://fonts/families/Nunito.json",
    "Oswald": "rbxasset://fonts/families/Oswald.json",
    "Ubuntu": "rbxasset://fonts/families/Ubuntu.json",
    "TitilliumWeb": "rbxasset://fonts/families/TitilliumWeb.json",
    "BuilderSans": "rbxasset://fonts/families/BuilderSans.json",
    "Roboto": "rbxasset://fonts/families/Roboto.json",
    "Arimo": "rbxasset://fonts/families/Arimo.json",
    "SourceSansPro": "rbxasset://fonts/families/SourceSansPro.json",
    "DenkOne": "rbxasset://fonts/families/DenkOne.json",
    "Sarpanch": "rbxasset://fonts/families/Sarpanch.json",
    "Merriweather": "rbxasset://fonts/families/Merriweather.json",
    "RobotoCondensed": "rbxasset://fonts/families/RobotoCondensed.json",
    "Guru": "rbxasset://fonts/families/Guru.json",
    "AccanthisADFStd": "rbxasset://fonts/families/AccanthisADFStd.json",
    "RomanAntique": "rbxasset://fonts/families/RomanAntique.json",
    "Balthazar": "rbxasset://fonts/families/Balthazar.json",
    "Fondamento": "rbxasset://fonts/families/Fondamento.json",
    "GrenzeGotisch": "rbxasset://fonts/families/GrenzeGotisch.json",
    # Creator Marketplace (Font.fromId), in Studio geprüft 2026-12-09
    "LibreBaskerville": "rbxassetid://12187365769",
    "Lora": "rbxassetid://12187366657",
    "PTSerif": "rbxassetid://12187606624",
    "PlayfairDisplay": "rbxassetid://12187374765",
}


def font_value(font):
    v = {"$type": "Font", "family": FONT_FAMILY.get(font["family"], FONT_FAMILY["FredokaOne"]), "weight": font.get("weight", "Regular")}
    if font.get("style") == "Italic":
        v["style"] = "Italic"
    return v


def font_of(font, node):
    """Schrift eines Text-Bausteins: Rolle aus der Szene (font_role), sonst die Standard-Schrift."""
    return (font.get("roles") or {}).get(node.get("font_role") or config.FONT_ROLE_DEFAULT) or font


def U2(x, y, w=None, h=None, sx=0.0, sy=0.0):
    # Roblox speichert UDim-Offsets als ganze Zahlen
    return {"$type": "UDim2", "value": [sx, int(round(x)), sy, int(round(y))]}


def C3(h):
    return {"$type": "Color3", "value": h}


def UD(s, o):
    return {"$type": "UDim", "value": [s, int(round(o))]}


def E(enum, v):
    return {"$type": "Enum", "enum": enum, "value": v}


def CS(c0, c1):
    return {"$type": "ColorSequence", "keypoints": [{"time": 0, "color": c0}, {"time": 1, "color": c1}]}


def NS(kps):
    return {"$type": "NumberSequence", "keypoints": [{"time": float(t), "value": float(v)} for t, v in kps]}


def initial_params(scene, meas):
    """Startwerte der veränderlichen Parameter aus der Messung."""
    P = {}
    for n in scene["nodes"]:
        m = meas.get(n["id"], {})
        k = n["kind"]
        box = list(n["box"])
        p = {}
        if k == "panel":
            box = m.get("box", box)
            p.update(T=m.get("transparency", 0.0), L=0.0, corner=m.get("corner", 0),
                     stroke=(m.get("stroke") or {}).get("thickness", 0))
        elif k == "text":
            ink = m.get("ink")
            ts = m.get("text_size") or max(8, int(box[3] * 0.8))
            st = (m.get("stroke") or {}).get("thickness", 0)
            if ink:
                ix, iy, iw, ih = ink
                al = n.get("align", "left")
                # Label so legen, dass die Tinte mittig in der Höhe sitzt; Breite grosszügig
                w = max(box[2], iw + 2 * st + 8)
                if al == "left":
                    x = ix - st
                elif al == "right":
                    x = ix + iw + st - w
                else:
                    x = ix + iw / 2 - w / 2
                box = [x, iy + ih / 2 - ts / 2, w, ts]
            p.update(ts=ts, stroke=st, L=0.0)
        elif k == "bar":
            box = m.get("box", box)
            p.update(ratio=m.get("ratio", 1.0))
        elif k == "divider":
            box = m.get("box", box)
            p.update(T=m.get("transparency", 0.0))
        elif k == "slot":
            pass
        p.update(x=box[0], y=box[1], w=box[2], h=box[3])
        P[n["id"]] = {k2: (round(v, 3) if isinstance(v, float) else v) for k2, v in p.items()}
    return P


def build_doc(scene, meas, params, slots, font, mode="export", plate_preview=None, name="RefUI"):
    """mode="fit": Slots zeigen den Referenz-Ausschnitt und hinten liegt die Hintergrund-Platte (nur intern).
    mode="export": Slots zeigen Ersatzbilder bzw. hochgeladene Assets."""
    W, H = scene["image"]["width"], scene["image"]["height"]
    nodes = {n["id"]: n for n in scene["nodes"]}
    kids = {}
    for i, n in enumerate(scene["nodes"]):
        kids.setdefault(n["parent"], []).append((n.get("z", 1), i, n))
    for k in kids:
        kids[k].sort(key=lambda t: (t[0], t[1]))
    assets = []
    asset_ids = set()

    def add_asset(aid, info):
        if aid in asset_ids:
            return
        asset_ids.add(aid)
        src = {"file": info["file"]}
        if info.get("preview"):
            src["preview"] = info["preview"]
        if info.get("generatedBy"):
            src["generatedBy"] = info["generatedBy"]
        if info.get("prompt"):
            src["prompt"] = info["prompt"]
        a = {"id": aid, "kind": "image", "name": info.get("name", aid), "source": src}
        if info.get("uri"):
            a["source"] = {"uri": info["uri"]}
            if info.get("preview"):
                a["source"]["preview"] = info["preview"]
        if info.get("slice"):
            a["sliceCenter"] = {"$type": "Rect", "value": info["slice"]}
        assets.append(a)

    def abs_box(nid):
        p = params[nid]
        return p["x"], p["y"], p["w"], p["h"]

    def scale_of(nid):
        n = nodes[nid]
        return float(n.get("scale", 1.0) or 1.0)

    def make(n, origin, inherited_scale, zi=1):
        nid = n["id"]
        k = n["kind"]
        m = meas.get(nid, {})
        p = params[nid]
        x, y, w, h = abs_box(nid)
        ox, oy = origin
        s = inherited_scale
        props = {}
        children = []
        node = {"id": nid, "name": _inst_name(nid)}
        own_scale = scale_of(nid) if k in ("panel", "group") else 1.0
        if own_scale != 1.0:
            # Sichtbare Box ist vergrössert: Grundgrösse um die Mitte, UIScale = Faktor
            cx, cy = x + w / 2, y + h / 2
            bw, bh = w / own_scale, h / own_scale
            props["AnchorPoint"] = {"$type": "Vector2", "value": [0.5, 0.5]}
            props["Position"] = U2((cx - ox) / s, (cy - oy) / s)
            props["Size"] = U2(bw / s, bh / s)
            children.append({"id": nid + "-scale", "className": "UIScale", "properties": {"Scale": round(own_scale, 3)}})
            child_origin = (cx - bw * own_scale / 2, cy - bh * own_scale / 2)
        else:
            props["Position"] = U2((x - ox) / s, (y - oy) / s)
            props["Size"] = U2(w / s, h / s)
            child_origin = (x, y)
        child_scale = s * own_scale
        props["BorderSizePixel"] = 0
        props["ZIndex"] = zi

        r = (slots.get("__raster__") or {}).get(nid)
        if r:
            # Hybrid: Baustein als Bild-Stück aus der eigenen Grafik, Kinder bleiben nativ darüber
            node["className"] = "ImageLabel"
            add_asset(r["asset"], r["info"])
            props["BackgroundTransparency"] = 1
            props["Image"] = {"$type": "Content", "asset": r["asset"]}
            node["attributes"] = {"RuiRaster": True}
            if k == "text":
                node["attributes"]["RuiText"] = n.get("text", "")
        elif k == "group":
            node["className"] = "Frame"
            props["BackgroundTransparency"] = 1
        elif k in ("panel", "divider"):
            node["className"] = "Frame"
            grad = m.get("gradient")
            fade = m.get("fade")
            props["BackgroundColor3"] = C3("#FFFFFF" if grad else _lum(m.get("fill", "#FFFFFF"), p.get("L", 0.0)))
            if grad and p.get("L", 0.0):
                grad = dict(grad, c0=_lum(grad["c0"], p["L"]), c1=_lum(grad["c1"], p["L"]))
            props["BackgroundTransparency"] = round(float(p.get("T", 0.0)), 3)
            if k == "panel" and p.get("corner", 0) > 0:
                children.append({"id": nid + "-corner", "className": "UICorner", "properties": {"CornerRadius": UD(0, p["corner"] / child_scale)}})
            if k == "panel" and p.get("stroke", 0) > 0 and m.get("stroke"):
                children.append({"id": nid + "-stroke", "className": "UIStroke", "properties": {
                    "ApplyStrokeMode": E("ApplyStrokeMode", "Border"), "Color": C3(m["stroke"]["color"]),
                    "Thickness": round(p["stroke"] / child_scale, 2), "BorderStrokePosition": E("BorderStrokePosition", "Inner")}})
            if grad or fade:
                gp = {}
                if grad:
                    gp["Color"] = CS(grad["c0"], grad["c1"])
                    gp["Rotation"] = grad["rotation"]
                if fade:
                    gp["Transparency"] = NS(fade["keypoints"])
                    gp["Rotation"] = {"right": 0, "left": 180, "down": 90, "up": 270}[fade["direction"]] if not grad else gp["Rotation"]
                children.append({"id": nid + "-grad", "className": "UIGradient", "properties": gp})
        elif k == "text":
            node["className"] = "TextLabel"
            grad = m.get("gradient")
            if grad and p.get("L", 0.0):
                grad = dict(grad, c0=_lum(grad["c0"], p["L"]), c1=_lum(grad["c1"], p["L"]))
            props.update({
                "BackgroundTransparency": 1, "Text": n.get("text", ""), "FontFace": font_value(font_of(font, n)),
                "TextSize": round(p["ts"] / child_scale, 1),
                "TextColor3": C3("#FFFFFF" if grad else _lum(m.get("color", "#FFFFFF"), p.get("L", 0.0))),
                "TextXAlignment": E("TextXAlignment", {"left": "Left", "right": "Right", "center": "Center"}[n.get("align", "left")]),
                "TextYAlignment": E("TextYAlignment", "Center"),
            })
            if p.get("stroke", 0) > 0 and m.get("stroke"):
                children.append({"id": nid + "-stroke", "className": "UIStroke", "properties": {
                    "ApplyStrokeMode": E("ApplyStrokeMode", "Contextual"), "Color": C3(m["stroke"]["color"]),
                    "Thickness": round(p["stroke"] / child_scale, 2), "LineJoinMode": E("LineJoinMode", "Round")}})
            if grad:
                children.append({"id": nid + "-grad", "className": "UIGradient", "properties": {"Color": CS(grad["c0"], grad["c1"]), "Rotation": grad.get("rotation", 90)}})
            if p.get("stroke", 0) > 0 and (m.get("stroke") or {}).get("transparency") is not None:
                children[-1 if not grad else -2]["properties"]["Transparency"] = m["stroke"]["transparency"]
            sh = m.get("shadow")
            if sh:
                # Schlagschatten: dieser TextLabel wird der Schatten (versetzt, dunkel), der eigentliche Text
                # ist sein Kind "Text" (Kinder liegen in Roblox immer darüber) mit Gegenversatz
                main = {"id": nid + "-text", "name": "Text", "className": "TextLabel",
                        "properties": {kk: vv for kk, vv in props.items() if kk not in ("Position", "Size", "AnchorPoint", "ZIndex")}
                        | {"Position": {"$type": "UDim2", "value": [0, -sh["dx"] / child_scale, 0, -sh["dy"] / child_scale]},
                           "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}},
                        "children": children[:]}
                children[:] = [main]
                props["TextColor3"] = C3(sh["color"])
                props["TextTransparency"] = sh["transparency"]
                props["Position"] = U2((x - ox + sh["dx"]) / s, (y - oy + sh["dy"]) / s)
                node.setdefault("attributes", {})["RuiShadow"] = True
        elif k == "bar":
            node["className"] = "Frame"
            props["BackgroundColor3"] = C3(m.get("track", "#333333"))
            props["BackgroundTransparency"] = 0
            sq = m.get("square")
            if not sq:
                children.append({"id": nid + "-corner", "className": "UICorner", "properties": {"CornerRadius": UD(1, 0)}})
            children.append({"id": nid + "-fill", "name": "Fill", "className": "Frame", "properties": {
                "Size": {"$type": "UDim2", "value": [round(float(p.get("ratio", 1.0)), 3), 0, 1, 0]},
                "BackgroundColor3": C3(m.get("fill", "#FFFFFF")), "BorderSizePixel": 0},
                "children": [] if sq else [{"id": nid + "-fill-corner", "className": "UICorner", "properties": {"CornerRadius": UD(1, 0)}}]})
        elif k == "slot":
            sl = slots.get(nid, {})
            sk = n.get("slot_kind")
            node["className"] = "ImageLabel"
            props["BackgroundTransparency"] = 1
            aid = (sl.get("fit_asset") if mode == "fit" else sl.get("asset")) or None
            if aid:
                add_asset(aid, sl["assets"][aid])
                props["Image"] = {"$type": "Content", "asset": aid}
                if sl["assets"][aid].get("slice"):
                    props["ScaleType"] = E("ScaleType", "Slice")
                    props["SliceCenter"] = {"$type": "Rect", "value": sl["assets"][aid]["slice"]}
            if sl.get("color"):
                props["ImageColor3"] = C3(sl["color"])
            node.setdefault("attributes", {})["RuiSlot"] = sk
            if n.get("description"):
                node["attributes"]["RuiSlotPrompt"] = n["description"][:200]
            if n.get("protected"):
                node["attributes"]["RuiProtected"] = True
            if sk in ("figure", "portrait") and mode == "export":
                # 3D-Figur: ViewportFrame darüber, Ersatzbild bleibt als Vorschau darunter
                children.append({"id": nid + "-viewport", "name": "Figure", "className": "ViewportFrame", "properties": {
                    "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "BackgroundTransparency": 1,
                    "Ambient": C3("#C8C8D2"), "LightColor": C3("#FFFFFF"),
                    "LightDirection": {"$type": "Vector3", "value": [-0.4, -1, -0.6]}},
                    "attributes": {"RuiFigure": (sl.get("figure") or {}).get("rig", "R15"),
                                   "RuiCameraFov": (sl.get("figure") or {}).get("fov", 30)}})
        stripes = (m.get("material") or {}).get("stripes")
        if k == "divider" and stripes and mode == "export":
            # Linie als gestapelte 1-px-Streifen mit gemessener Farbe je Zeile (Querschnitt)
            props["BackgroundTransparency"] = 1
            for i_, col in enumerate(stripes["colors"]):
                off = stripes["start"] + i_ - (y if stripes["axis"] == "y" else x)
                pos = [0, 0, 0, round(off / child_scale, 2)] if stripes["axis"] == "y" else [0, round(off / child_scale, 2), 0, 0]
                size = [1, 0, 0, round(1 / child_scale, 3)] if stripes["axis"] == "y" else [0, round(1 / child_scale, 3), 1, 0]
                children.append({"id": f"{nid}-s{i_}", "className": "Frame", "properties": {
                    "Position": {"$type": "UDim2", "value": pos}, "Size": {"$type": "UDim2", "value": size},
                    "BackgroundColor3": C3(col), "BorderSizePixel": 0}})
        mat_ = m.get("material") or {}
        if k == "bar" and mode == "export" and mat_.get("stripes_fill"):
            # Balken als Querschnitt: Spur über die ganze Breite, Füllung bis ratio (Rahmen, Abstand, Glanz gemessen)
            props["BackgroundTransparency"] = 1
            children[:] = [c for c in children if not c["id"].endswith(("-fill", "-corner"))]
            ratio = round(float(p.get("ratio", 1.0)), 3)
            for part, sp in (("t", mat_.get("stripes_track")), ("f", mat_["stripes_fill"])):
                if not sp:
                    continue
                for i_, col in enumerate(sp["colors"]):
                    off = sp["start"] + i_ - y
                    children.append({"id": f"{nid}-{part}{i_}", "className": "Frame", "properties": {
                        "Position": {"$type": "UDim2", "value": [0, 0, 0, round(off / child_scale, 2)]},
                        "Size": {"$type": "UDim2", "value": [1 if part == "t" else ratio, 0, 0, round(1 / child_scale, 3)]},
                        "BackgroundColor3": C3(col), "BorderSizePixel": 0, "ZIndex": 1 if part == "t" else 2}})
        gt = p.get("grainT")
        if gt is not None and mode == "export" and k in ("panel", "bar") and slots.get("__grain__"):
            # Material: eigene Korn-Kachel über der Fläche (bei Balken nur über der Füllung)
            ga = slots["__grain__"]
            add_asset(ga["asset"], ga["info"])
            gprops = {"BackgroundTransparency": 1, "Image": {"$type": "Content", "asset": ga["asset"]},
                      "ImageTransparency": round(float(gt), 3), "ScaleType": E("ScaleType", "Tile"),
                      "TileSize": {"$type": "UDim2", "value": [0, round(128 / child_scale), 0, round(128 / child_scale)]},
                      "Size": {"$type": "UDim2", "value": [round(float(p.get("ratio", 1.0)), 3) if k == "bar" else 1, 0, 1, 0]},
                      "ZIndex": 3 if k == "bar" else 1}
            gkids = []
            if k == "panel" and p.get("corner", 0) > 0:
                gkids.append({"id": nid + "-grain-corner", "className": "UICorner", "properties": {"CornerRadius": UD(0, p["corner"] / child_scale)}})
            children.insert(len(children) if k == "bar" else 0, {"id": nid + "-grain", "name": "Grain", "className": "ImageLabel", "properties": gprops,
                                "children": gkids, "attributes": {"RuiMaterial": "grain"}})
        node["properties"] = props
        for j, (_, _, c) in enumerate(kids.get(nid, [])):
            children.append(make(c, child_origin, child_scale, j + 2))
        # Effekte (gebackene Glows / UIShadow) als Geschwister bzw. Kinder
        node["children"] = children
        return node

    top = []
    if mode == "fit" and plate_preview:
        add_asset("fit-plate", {"file": plate_preview, "preview": plate_preview, "name": "MessHintergrund"})
        top.append({"id": "fit-plate", "name": "FitPlate", "className": "ImageLabel", "properties": {
            "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "BackgroundTransparency": 1, "BorderSizePixel": 0,
            "Image": {"$type": "Content", "asset": "fit-plate"}}})
    bg = slots.get("__background__")
    if mode == "export" and bg:
        add_asset(bg["asset"], bg["assets"][bg["asset"]])
        top.append({"id": "background", "name": "Background", "className": "ImageLabel", "properties": {
            "Size": {"$type": "UDim2", "value": [1, 0, 1, 0]}, "BackgroundTransparency": 1, "BorderSizePixel": 0,
            "Image": {"$type": "Content", "asset": bg["asset"]}, "ScaleType": E("ScaleType", "Crop")},
            "attributes": {"RuiSlot": "background"}})
    for eff in (slots.get("__effects__") or []):
        add_asset(eff["asset"], eff["assets"][eff["asset"]])
        top.append(eff["node"])
    base = len(top) + 1
    for j, (_, _, n) in enumerate(kids.get(None, [])):
        top.append(make(n, (0, 0), 1.0, base + j))
    root = {
        "id": "ref-gui", "className": "ScreenGui", "name": name,
        "properties": {"ResetOnSpawn": False, "ZIndexBehavior": E("ZIndexBehavior", "Sibling"),
                       "IgnoreGuiInset": True, "ScreenInsets": E("ScreenInsets", "None")},
        "children": top,
    }
    sheets = []
    if mode == "export":
        root, sheets = _stage(root, W, H)
    doc = {
        "$schema": "../roblox-ui-document.schema.json",
        "schemaVersion": 2, "target": "roblox",
        "meta": {"name": name, "description": "Automatisch aus einem Referenzbild erzeugt (ref2ui).",
                 "generator": f"swissui-studio/ref2ui-{config.VERSION}",
                 "designViewport": {"$type": "Vector2", "value": [W, H]}},
        "stylesheets": sheets, "assets": assets, "root": root,
    }
    return _order(doc)


STAGE_STEPS = [round(1 - 0.05 * i, 2) for i in range(1, 15)]  # 0.95 .. 0.30


def _stage(root, W, H):
    """Export: alles ausser dem Hintergrund in eine Bühne in Designgrösse (Mitte des Bildschirms), die per
    UIScale mitskaliert. Die Stufe wählen StyleQuery-Regeln nach Bildschirmgrösse (5-%-Schritte, die Bühne passt
    immer ganz hinein). Bei Designgrösse greift keine Regel: Ergebnis pixelgleich zum Messmodus."""
    kids = root["children"]
    bg = [c for c in kids if c.get("id") == "background"]
    rest = [c for c in kids if c.get("id") != "background"]
    stage = {"id": "stage", "name": "Stage", "className": "Frame", "properties": {
        "AnchorPoint": {"$type": "Vector2", "value": [0.5, 0.5]},
        "Position": {"$type": "UDim2", "value": [0.5, 0, 0.5, 0]},
        "Size": {"$type": "UDim2", "value": [0, W, 0, H]},
        "BackgroundTransparency": 1, "BorderSizePixel": 0, "ZIndex": 2},
        "children": [{"id": "stage-scale", "name": "StageScale", "className": "UIScale"}] + rest}
    ratio = round(W / H, 4)
    queries, rules = [], []
    for k, s in enumerate(STAGE_STEPS):
        pct = int(round(s * 100))
        up = round(s + 0.05, 2)
        queries.append({"id": f"stage-q-h{pct}", "className": "StyleQuery", "name": f"StageH{pct}", "conditions": {
            "MaxSize": {"$type": "Vector2", "value": [100000, int(H * up)]},
            "AspectRatioRange": {"$type": "NumberRange", "value": [ratio, 100]}}})
        queries.append({"id": f"stage-q-w{pct}", "className": "StyleQuery", "name": f"StageW{pct}", "conditions": {
            "MaxSize": {"$type": "Vector2", "value": [int(W * up), 100000]},
            "AspectRatioRange": {"$type": "NumberRange", "value": [0, ratio]}}})
        for q in ("H", "W"):
            rules.append({"id": f"stage-r-{q.lower()}{pct}", "selector": f"@Stage{q}{pct} >> #StageScale",
                          "priority": k + 1, "properties": {"Scale": s}})
    root = dict(root, children=bg + queries + [stage], styleLink="ref-stage")
    return root, [{"id": "ref-stage", "name": "RefStage", "role": "design", "rules": rules}]


def _lum(h, L):
    """Helligkeit einer Farbe verschieben (Fit-Parameter L: -1..1, 0 = gemessen)."""
    if not L:
        return h
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v * (1 + L) if L < 0 else v + (1 - v) * L for v in c]
    return "#" + "".join(f"{int(round(max(0, min(1, v)) * 255)):02X}" for v in c)


def _inst_name(nid):
    return "".join(part.capitalize() for part in nid.split("-"))


def _order(doc):
    """LayoutOrder/ZIndex nicht nötig (absolute Positionen); Reihenfolge der Kinder = Zeichenreihenfolge.
    Jede Instanz bekommt einen Namen (Modifikatoren heissen wie ihre Klasse, ohne "UI")."""
    doc = copy.deepcopy(doc)

    def walk(n):
        if "name" not in n:
            n["name"] = n["className"][2:] if n["className"].startswith("UI") else n["className"]
        for c in n.get("children", []):
            walk(c)
    walk(doc["root"])
    return doc
