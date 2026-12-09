"""Ausbaustufe 11: Juice-Effekte -> gewoehnliche animations (plus Hilfsknoten).

    expand(doc, sounds=None) -> (neues Dokument, Fehlerliste mit V16)

Renderer und Exporter brauchen keine neue Logik: ein Effekt wird zu Animationen mit Ausloeser, Verkettung
(then) und reducedMotion. Wo ein Effekt eine Property braucht, die das Element nicht hat, kommt ein
Hilfsknoten dazu (UIScale fuer press/pop/pulse, ein Glanz-Streifen fuer shine).

Dazu der Ton-Satz der Design-Datei (sounds): Knopf-Komponenten bekommen den Klick-Ton (siehe design.py),
playSound mit einem Namen aus dem Ton-Satz wird hier auf die Asset-URI aufgeloest.
"""
import copy

BUTTONS = {"TextButton", "ImageButton"}
TEXT = {"TextLabel", "TextButton", "TextBox"}
IMAGE = {"ImageLabel", "ImageButton"}
SOUND_NAMES = ("click", "open", "close", "success", "error", "purchase")


def _tween(time, style="Quad", direction="Out", **extra):
    t = {"$type": "TweenInfo", "time": round(time, 3), "easingStyle": style, "easingDirection": direction}
    t.update(extra)
    return t


def _walk(node, parent=None):
    yield node, parent
    for c in node.get("children", []):
        yield from _walk(c, node)


def _nodes(doc):
    out = {}
    for s in doc.get("screens") or ([doc["root"]] if doc.get("root") else []):
        for n, p in _walk(s):
            out[n["id"]] = (n, p)
    return out


def _ensure_scale(node, made):
    for c in node.get("children", []):
        if c["className"] == "UIScale":
            return c["id"]
    sid = f"{node['id']}-fx-scale"
    if sid not in made:
        node.setdefault("children", []).append({"id": sid, "className": "UIScale", "name": "FxScale"})
        made.add(sid)
    return sid


def _static_number(node, prop, default):
    v = (node.get("properties") or {}).get(prop, default)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def expand(doc, sounds=None):
    """Gibt (doc, errors) zurueck. Ohne effects und ohne Ton-Namen bleibt doc dasselbe Objekt."""
    effects = doc.get("effects") or []
    uses_sound_names = any(a.get("kind") == "playSound" and a.get("sound") in (sounds or {})
                           and a["sound"] not in {x["id"] for x in doc.get("assets", [])}
                           for a in doc.get("actions", []))
    if not effects and not uses_sound_names:
        return doc, []
    doc = copy.deepcopy(doc)
    errs = []
    nodes = _nodes(doc)
    anims = doc.setdefault("animations", [])
    taken = {a["id"] for a in anims}
    made = set()

    def add(anim):
        if anim["id"] in taken:
            errs.append(f"V16 effects: Animation-id {anim['id']} gibt es schon")
            return
        taken.add(anim["id"])
        anims.append(anim)

    for i, fx in enumerate(effects):
        kind, tid = fx["effect"], fx["target"]
        where = f"effects[{i}] ({kind} auf {tid})"
        if tid not in nodes:
            errs.append(f"V16 {where}: Ziel {tid} gibt es nicht")
            continue
        node, _ = nodes[tid]
        cls = node["className"]
        anc, inside = tid, False
        while anc in nodes:
            n, par = nodes[anc]
            if "repeat" in n:
                inside = True
                break
            anc = par["id"] if par else None
        if inside:
            errs.append(f"V16 {where}: Effekte auf Elementen in Listen (repeat) werden nicht unterstuetzt")
            continue
        base = fx.get("id") or f"fx-{kind}-{tid}"
        dur = fx.get("duration")
        trig = fx.get("trigger")
        rm = fx.get("reducedMotion")
        if kind == "press":
            if cls not in BUTTONS:
                errs.append(f"V16 {where}: press braucht einen TextButton oder ImageButton")
                continue
            sid = _ensure_scale(node, made)
            d = dur or 0.08
            down = fx.get("scale", 0.94)
            add({"id": base, "target": sid, "tween": _tween(d), "to": {"Scale": down},
                 "trigger": trig or {"event": "MouseButton1Down", "node": tid}, "reducedMotion": rm or "skip"})
            for ev in ("MouseButton1Up", "MouseLeave"):
                add({"id": f"{base}-{ev[5:].lower() if ev.startswith('Mouse') else ev}", "target": sid,
                     "tween": _tween(d * 1.8, "Back"), "to": {"Scale": 1},
                     "trigger": {"event": ev, "node": tid}, "reducedMotion": rm or "skip"})
        elif kind == "pop":
            sid = _ensure_scale(node, made)
            add({"id": base, "target": sid, "tween": _tween(dur or 0.25, "Back"),
                 "from": {"Scale": fx.get("scale", 0.6)}, "to": {"Scale": 1},
                 "trigger": trig or "mount", "reducedMotion": rm or "instant"})
        elif kind == "pulse":
            sid = _ensure_scale(node, made)
            count = fx.get("count", 1)
            add({"id": base, "target": sid,
                 "tween": _tween((dur or 0.36) / 2, "Sine", "InOut", reverses=True, repeatCount=count - 1),
                 "to": {"Scale": fx.get("scale", 1.06)}, "trigger": trig or "manual", "reducedMotion": rm or "skip"})
        elif kind == "shake":
            rot = _static_number(node, "Rotation", 0)
            if rot is None:
                errs.append(f"V16 {where}: shake braucht eine feste Rotation (oder keine)")
                continue
            d = (dur or 0.3) / 4
            add({"id": base, "target": tid, "tween": _tween(d), "to": {"Rotation": rot + 6},
                 "trigger": trig or "manual", "reducedMotion": rm or "skip", "then": f"{base}-2"})
            add({"id": f"{base}-2", "target": tid, "tween": _tween(d * 2, "Sine", "InOut"), "to": {"Rotation": rot - 6},
                 "reducedMotion": rm or "skip", "then": f"{base}-3"})
            add({"id": f"{base}-3", "target": tid, "tween": _tween(d), "to": {"Rotation": rot},
                 "reducedMotion": rm or "skip"})
        elif kind == "slideIn":
            pos = (node.get("properties") or {}).get("Position")
            if not (isinstance(pos, dict) and pos.get("$type") == "UDim2"):
                errs.append(f"V16 {where}: slideIn braucht eine feste Position (UDim2) am Element")
                continue
            dist = fx.get("distance", 40)
            sx, ox, sy, oy = pos["value"]
            dx, dy = {"top": (0, -dist), "bottom": (0, dist), "left": (-dist, 0), "right": (dist, 0)}[fx.get("from", "bottom")]
            add({"id": base, "target": tid, "tween": _tween(dur or 0.3, "Quint"),
                 "from": {"Position": {"$type": "UDim2", "value": [sx, ox + dx, sy, oy + dy]}},
                 "to": {"Position": copy.deepcopy(pos)}, "trigger": trig or "mount", "reducedMotion": rm or "instant"})
        elif kind == "fadeIn":
            props = {}
            if cls == "CanvasGroup":
                props["GroupTransparency"] = _static_number(node, "GroupTransparency", 0)
            else:
                if cls in TEXT:
                    props["TextTransparency"] = _static_number(node, "TextTransparency", 0)
                if cls in IMAGE:
                    props["ImageTransparency"] = _static_number(node, "ImageTransparency", 0)
                props["BackgroundTransparency"] = _static_number(node, "BackgroundTransparency", 0)
            if any(v is None for v in props.values()):
                errs.append(f"V16 {where}: fadeIn braucht feste Transparenz-Werte am Element (nicht aus dem State)")
                continue
            add({"id": base, "target": tid, "tween": _tween(dur or 0.25), "from": {k: 1 for k in props},
                 "to": props, "trigger": trig or "mount", "reducedMotion": rm or "instant"})
        elif kind == "shine":
            node.setdefault("properties", {}).setdefault("ClipsDescendants", True)
            sid = f"{tid}-fx-shine"
            if sid not in made:
                made.add(sid)
                node.setdefault("children", []).append({
                    "id": sid, "className": "Frame", "name": "FxShine",
                    "properties": {
                        "BackgroundColor3": {"$type": "Color3", "value": "#FFFFFF"},
                        "BorderSizePixel": 0, "Rotation": 20, "ZIndex": 50,
                        "Size": {"$type": "UDim2", "value": [0.25, 0, 2, 0]},
                        "Position": {"$type": "UDim2", "value": [-0.6, 0, -0.5, 0]},
                    },
                    "children": [{"id": f"{sid}-gradient", "className": "UIGradient", "name": "Fade",
                                  "properties": {"Transparency": {"$type": "NumberSequence", "keypoints": [
                                      {"time": 0, "value": 1}, {"time": 0.5, "value": 0.55}, {"time": 1, "value": 1}]}}}],
                })
            add({"id": base, "target": sid, "tween": _tween(dur or 0.6, "Sine", "InOut"),
                 "from": {"Position": {"$type": "UDim2", "value": [-0.6, 0, -0.5, 0]}},
                 "to": {"Position": {"$type": "UDim2", "value": [1.3, 0, -0.5, 0]}},
                 "trigger": trig or "manual", "reducedMotion": rm or "skip"})
    doc.pop("effects", None)
    if not anims:
        doc.pop("animations", None)
    # Ton-Namen aus der Design-Datei als Assets einsetzen
    if sounds:
        assets = doc.setdefault("assets", [])
        have = {a["id"] for a in assets}
        for a in doc.get("actions", []):
            name = a.get("sound")
            if a.get("kind") == "playSound" and name not in have and name in sounds:
                aid = f"sound-{name}"
                if aid not in have:
                    assets.append({"id": aid, "kind": "sound", "source": {"uri": sounds[name]}})
                    have.add(aid)
                a["sound"] = aid
        if not assets:
            doc.pop("assets", None)
    return doc, errs


def click_sound(merged, components_expanded_ids, sounds):
    """Knoten aus Knopf-Komponenten (Wurzel TextButton/ImageButton) bekommen den Klick-Ton des Ton-Satzes:
    eine Action playSound vorn in Activated. Nur wenn der Ton-Satz click hat."""
    if not sounds or "click" not in sounds or not components_expanded_ids:
        return
    nodes = _nodes(merged)
    actions = merged.setdefault("actions", [])
    if not any(a["id"] == "sfx-click" for a in actions):
        actions.append({"id": "sfx-click", "kind": "playSound", "sound": "click"})
    for nid in sorted(components_expanded_ids):
        if nid not in nodes:
            continue
        node, _ = nodes[nid]
        if node["className"] not in BUTTONS:
            continue
        ev = node.setdefault("events", {}).setdefault("Activated", [])
        if "sfx-click" not in ev:
            ev.insert(0, "sfx-click")
