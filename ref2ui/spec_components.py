"""Komponenten aus der Spez ableiten: gleiche Bausteine werden eine Definition (Design-Datei), ihre Instanzen Aufrufe.

Eine Komponente entsteht aus allen Instanzen eines Bausteins (Feld component der Spez), wenn sie gleich gross sind und
ihre Kinder sich über Rollen zuordnen lassen (Kind-id = "<id des Elters>-<rolle>"). Was sich je Instanz unterscheidet,
wird eine Eingabe:

  texture                 Textur des Bausteins (aus der Spez gezeichnet), je Variante eine andere
  <rolle>Text             Wortlaut eines Textes
  <rolle>Color            Farbe eines Textes, wenn sie je Instanz anders ist (Verlauf: ...ColorTop / ...ColorBottom)
  <rolle>Texture          Textur eines eingebetteten Bausteins
  <rolle>Value/Track/...  Eingaben einer Komponente in der Komponente (Balken, Abzeichen), nach oben gereicht
  show<Rolle>             false, wenn ein Kind in dieser Instanz fehlt
  <rolle>Image            Bild eines Bild-Slots (Platzhalter, bis ein eigenes Bild da ist)

Lage und Schriftgrad der Kinder sind der Median über die Instanzen. Behälter mit vielen oder uneinheitlichen Kindern
(Fenster, Detail-Tafel) und Bausteine in verschiedenen Grössen bleiben gewöhnliche Knoten.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np

from . import build as B
from . import spec as S
from . import spec_build as SB

MAX_NODES = 16                               # mehr Nachfahren: Behälter, keine Komponente
MAX_SHIFT = 12.0                             # so weit darf die Lage eines Kindes zwischen Instanzen streuen (px)
COLOR_SAME = 28.0                            # Farben gelten als gleich, wenn kein Kanal weiter streut
RESERVED = {"name", "variant", "tags", "rootProps", "key", "children"}


class Unfit(Exception):
    """Dieser Baustein eignet sich nicht als Komponente (bleibt ein gewöhnlicher Knoten)."""


def role_of(parent_id, nid):
    return nid[len(parent_id) + 1:] if nid.startswith(parent_id + "-") else nid


def _words(parts):
    return [w for p in parts for w in re.split(r"[^A-Za-z0-9]+", p) if w]


def _camel(parts):
    w = _words(parts)
    return w[0][0].lower() + w[0][1:] + "".join(x[0].upper() + x[1:] for x in w[1:])


def _cap(s):
    return s[0].upper() + s[1:]


def _med(vals):
    return float(np.median(vals))


def _hex_med(cols):
    return S._hex(np.median(np.array([S._rgb(c) for c in cols], float), 0))


def _spread(cols):
    a = np.array([S._rgb(c) for c in cols], float)
    return float((a.max(0) - a.min(0)).max())


def _common(vals):
    return Counter(vals).most_common(1)[0][0]


class Planner:
    def __init__(self, spec, kids, bar_use, tex, design, icon_use=None):
        """kids: Elter-id -> [(art, eintrag)] in Zeichenreihenfolge. bar_use(eintrag) -> (Komponente, Eingaben, dy),
        legt die Definition des Balkens in design an. tex(name der Spez-Textur) -> Content-Wert.
        icon_use(bild-eintrag) -> Content-Wert des per Code gezeichneten Icons oder None."""
        self.spec, self.kids, self.bar_use, self.tex, self.design = spec, kids, bar_use, tex, design
        self.icon_use = icon_use or (lambda it: None)
        self.comps = spec["components"]
        self.defs, self.binds, self.member, self.skipped = {}, {}, {}, {}
        self.parent = {it["id"]: it.get("parent") for lst in kids.values() for _, it in lst}

    # ------------------------------------------------------------ Auswahl
    def _depth(self, nid):
        d = 0
        while self.parent.get(nid) is not None and d < 50:
            nid, d = self.parent[nid], d + 1
        return d

    def _desc(self, nid):
        for kind, it in self.kids.get(nid, []):
            yield kind, it
            yield from self._desc(it["id"])

    def _is_bar(self, it):
        sp = (self.comps.get(it.get("spec") or "") or {}).get("spec")
        return bool(sp) and sp["kind"] == "bar"

    def plan(self):
        groups = {}
        for lst in self.kids.values():
            for kind, it in lst:
                sp = (self.comps.get(it.get("spec") or "") or {}).get("spec") if kind == "inst" else None
                if sp and sp["kind"] != "bar" and re.fullmatch(r"[A-Z][A-Za-z0-9]*", it.get("component") or ""):
                    groups.setdefault(it["component"], []).append(it)
        for name in sorted(groups, key=lambda g: (-max(self._depth(r["id"]) for r in groups[g]), g)):
            roots = sorted(groups[name], key=lambda r: r.get("order") or 0)
            try:
                d, binds = self._define(name, roots)
            except Unfit as e:
                self.skipped[name] = str(e)
                continue
            self.defs[name], self.binds[name] = d, binds
            for r in roots:
                self.member[r["id"]] = name
        return self

    def props(self, name, item):
        """Eingaben einer Instanz: alles, was an ihr gemessen ist (auch wenn es dem Standard der Definition gleicht)."""
        out = {}
        for key, fn in self.binds[name]:
            v = fn(item)
            if v is not None:
                out[key] = v
        return out

    def _find(self, item, path):
        cur = item
        for r in path:
            cur = next((it for _, it in self.kids.get(cur["id"], []) if role_of(cur["id"], it["id"]) == r), None)
            if cur is None:
                return None
        return cur

    # ------------------------------------------------------------ Definition
    def _define(self, name, roots):
        if name.startswith("ProgressBar") or name in ("Runtime", "Manifest", "Components"):
            raise Unfit("Name vergeben")
        sizes = {(int(r["box"][2]), int(r["box"][3])) for r in roots}
        if len(sizes) != 1:
            raise Unfit(f"verschiedene Grössen {sorted(sizes)} (bräuchte 9-Slice)")
        for r in roots:
            desc = list(self._desc(r["id"]))
            if len(desc) > MAX_NODES:
                raise Unfit(f"{len(desc)} Nachfahren: Behälter")
            if any(it.get("veil") or it.get("clip") or it.get("component") == "group" for _, it in desc):
                raise Unfit("enthält Gruppe, Scroll-Bereich oder Schleier")
        w, h = sizes.pop()
        ctx = {"inputs": {"texture": {"type": "Content", "required": True, "description": "Textur des Bausteins (aus der Spez gezeichnet)"}},
               "binds": [("texture", lambda it: self.tex(it["spec"]))], "ids": {"root"}}
        children = self._children(roots, [], ctx)
        root = {"id": "root", "name": name, "className": "ImageLabel", "properties": {
            "Size": B.U2(w, h), "BackgroundTransparency": 1, "BorderSizePixel": 0, "Image": {"$input": "texture"}},
            "attributes": {"RuiComponent": name}}
        if children:
            root["children"] = children
        variants = sorted({r.get("variant") for r in roots if r.get("variant")})
        d = {"description": f"Allein aus der Spez gebaut, {len(roots)} Instanz(en)"
                            + (f", Varianten über die Eingaben: {', '.join(variants)}" if variants else "") + ".",
             "inputs": ctx["inputs"], "root": root}
        return d, ctx["binds"]

    def _input(self, ctx, key, spec, fn):
        if key in RESERVED or key in ctx["inputs"]:
            raise Unfit(f"Eingabe {key} doppelt oder reserviert")
        ctx["inputs"][key] = spec
        ctx["binds"].append((key, fn))

    def _children(self, parents, path, ctx):
        n = len(parents)
        roles, rank = {}, {}
        for i, p in enumerate(parents):
            if p is None:
                continue
            for j, (kind, it) in enumerate(self.kids.get(p["id"], [])):
                r = role_of(p["id"], it["id"])
                if roles.setdefault(r, [None] * n)[i] is not None:
                    raise Unfit(f"Rolle {r} doppelt")
                roles[r][i] = (kind, it)
                rank.setdefault(r, []).append(j)
        out = []
        for zi, r in enumerate(sorted(roles, key=lambda r: (_med(rank[r]), r)), start=1):
            out += self._role_nodes(roles[r], parents, path + [r], ctx, zi)
        return out

    def _role_nodes(self, members, parents, path, ctx, zi):
        present = [(i, m[1]) for i, m in enumerate(members) if m]
        kinds = {m[0] for m in members if m}
        if len(kinds) != 1:
            raise Unfit(f"{'-'.join(path)}: verschiedene Arten")
        kind = kinds.pop()
        lid = "-".join(_words(path)).lower()
        key = _camel(path)
        if lid in ctx["ids"]:
            raise Unfit(f"id {lid} doppelt")
        ctx["ids"].add(lid)
        name = B._inst_name(lid)
        rel = [(it["box"][0] - parents[i]["box"][0], it["box"][1] - parents[i]["box"][1]) for i, it in present]
        if max(np.ptp([r[0] for r in rel]), np.ptp([r[1] for r in rel])) > MAX_SHIFT and kind != "text":
            raise Unfit(f"{'-'.join(path)}: Lage streut zu stark")
        x, y = _med([r[0] for r in rel]), _med([r[1] for r in rel])
        find = lambda it, path=tuple(path): self._find(it, path)
        show = None
        if len(present) < len(members):
            show = "show" + _cap(key)
            self._input(ctx, show, {"type": "boolean", "default": True, "description": f"{'-'.join(path)} zeigen"},
                        lambda it: None if find(it) else False)

        def finish(nodes):
            for nd in nodes:
                nd["properties"]["ZIndex"] = zi
                if show:
                    nd["properties"]["Visible"] = {"$input": show}
            return nodes

        if kind == "text":
            return finish(self._text(present, parents, lid, name, key, ctx, find))
        if kind == "image":
            w, h = _med([it["box"][2] for _, it in present]), _med([it["box"][3] for _, it in present])
            first = present[0][1]
            drawn = all(it.get("icon") for _, it in present)     # Icons aus der Spez: je Instanz als Eingabe, kein Platzhalter
            self._input(ctx, key + "Image", {"type": "Content", "description": f"Icon für {'-'.join(path)} (aus der Spez gezeichnet oder eigenes Bild)"
                                             if drawn else f"Bild für {'-'.join(path)} (eigenes Bild; ohne: Platzhalter)"},
                        (lambda it: self.icon_use(find(it)) if find(it) else None) if drawn else (lambda it: None))
            look = {"BackgroundTransparency": 1} if drawn else {"BackgroundTransparency": 0.86, "BackgroundColor3": B.C3(SB.SLOT_COLOR)}
            return finish([{"id": lid, "name": name, "className": "ImageLabel", "properties": {
                "Position": B.U2(x, y), "Size": B.U2(w, h), "BorderSizePixel": 0, **look, "Image": {"$input": key + "Image"}},
                "attributes": {"RuiSlot": first.get("slot") or "image", "RuiDescription": first.get("description") or ""}}])
        items = [it for _, it in present]
        if all(self._is_bar(it) for it in items):
            uses = [self.bar_use(it) for it in items]
            if len({u[0] for u in uses}) != 1:
                raise Unfit(f"{'-'.join(path)}: verschiedene Balken")
            return finish([self._nested(uses[0][0], self.design[uses[0][0]], lid, name, key, ctx, bool(show),
                                        (x, _med([r[1] + u[2] for r, u in zip(rel, uses)])),
                                        lambda it, k: (self.bar_use(find(it))[1].get(k) if find(it) else None),
                                        {"RuiComponent": "ProgressBar"})])
        groups = {self.member.get(it["id"]) for it in items}
        if len(groups) == 1 and None not in groups:
            g = groups.pop()
            return finish([self._nested(g, self.defs[g], lid, name, key, ctx, bool(show), (x, y),
                                        lambda it, k: (self.props(g, find(it)).get(k) if find(it) else None),
                                        {"RuiComponent": g})])
        # eingebetteter Baustein ohne eigene Komponente: Textur als Eingabe, Kinder darunter
        if any(not (self.comps.get(it.get("spec") or "") or {}).get("spec") or self._is_bar(it) for it in items):
            raise Unfit(f"{'-'.join(path)}: Kind ohne Textur")
        sizes = {(int(it["box"][2]), int(it["box"][3])) for it in items}
        if len(sizes) != 1:
            raise Unfit(f"{'-'.join(path)}: verschiedene Grössen")
        w, h = sizes.pop()
        self._input(ctx, key + "Texture", {"type": "Content", "description": f"Textur von {'-'.join(path)} (aus der Spez gezeichnet)",
                                           **({} if show else {"required": True})},
                    lambda it: self.tex(find(it)["spec"]) if find(it) else None)
        node = {"id": lid, "name": name, "className": "ImageLabel", "properties": {
            "Position": B.U2(x, y), "Size": B.U2(w, h), "BackgroundTransparency": 1, "BorderSizePixel": 0,
            "Image": {"$input": key + "Texture"}}}
        sub = self._children([m[1] if m else None for m in members], path, ctx)
        if sub:
            node["children"] = sub
        return finish([node])

    def _nested(self, cname, cdef, lid, name, key, ctx, optional, pos, value_of, attributes):
        """Komponente in der Komponente: ihre Eingaben werden mit Vorsatz zu Eingaben der äusseren."""
        props = {}
        for k in sorted(cdef.get("inputs", {})):
            spec = {a: b for a, b in cdef["inputs"][k].items() if a != "required" or not optional}
            self._input(ctx, key + _cap(k), spec, lambda it, k=k: value_of(it, k))
            props[k] = {"$input": key + _cap(k)}
        return {"id": lid, "name": name, "className": cdef["root"]["className"], "component": {"name": cname, "props": props},
                "properties": {"Position": B.U2(pos[0], pos[1])}, "attributes": attributes}

    def _text(self, present, parents, lid, name, key, ctx, find):
        styles = []
        for i, it in present:
            st = SB.text_style(it)
            ox, oy = parents[i]["box"][0], parents[i]["box"][1]
            styles.append(dict(st, base=st["base"] - oy, anchor=st["anchor"] - ox))
        if max(np.ptp([s["anchor"] for s in styles]), np.ptp([s["base"] for s in styles])) > MAX_SHIFT:
            raise Unfit(f"{lid}: Lage des Textes streut zu stark")
        med = lambda k: _med([s[k] for s in styles])
        st = {"em": med("em"), "base": med("base"), "anchor": med("anchor"), "top": med("top"), "deep": med("deep"),
              "ink_w": max(s["ink_w"] for s in styles), **{k: _common([s[k] for s in styles]) for k in ("align", "family", "role", "weight", "style")}}
        outs = [s["outline"] for s in styles if s.get("outline")]
        st["outline"] = ({"color": _hex_med([o["color"] for o in outs]), "thickness": int(round(_med([o["thickness"] for o in outs])))}
                         if 2 * len(outs) > len(styles) else None)
        shs = [s["shadow"] for s in styles if s.get("shadow")]
        st["shadow"] = ({"dy": int(round(_med([o["dy"] for o in shs]))), "color": _hex_med([o["color"] for o in shs])}
                        if st["outline"] and 2 * len(shs) > len(styles) else None)
        text_of = lambda it: (find(it) or {}).get("text")
        self._input(ctx, key + "Text", {"type": "string", "default": _common([it.get("text") or "" for _, it in present]),
                                        "description": f"Wortlaut von {lid}"}, text_of)
        c3 = lambda h: {"$type": "Color3", "value": h}
        grads = [s for s in styles if s.get("gradient")]
        color = top = bottom = None
        if 2 * len(grads) > len(styles):
            tops = [(s["gradient"] or {}).get("top", s["color"]) for s in styles]
            bots = [(s["gradient"] or {}).get("bottom", s["color"]) for s in styles]
            st["gradient"] = {"top": _hex_med(tops), "bottom": _hex_med(bots)}
            st["color"] = _hex_med([s["color"] for s in styles])
            if max(_spread(tops), _spread(bots)) > COLOR_SAME:
                def edge(it, which):
                    t = find(it)
                    return c3((t.get("gradient") or {}).get(which, t.get("color") or "#FFFFFF")) if t else None
                self._input(ctx, key + "ColorTop", {"type": "Color3", "default": c3(st["gradient"]["top"]), "description": f"Farbe von {lid} oben"},
                            lambda it: edge(it, "top"))
                self._input(ctx, key + "ColorBottom", {"type": "Color3", "default": c3(st["gradient"]["bottom"]), "description": f"Farbe von {lid} unten"},
                            lambda it: edge(it, "bottom"))
                top, bottom = {"$input": key + "ColorTop"}, {"$input": key + "ColorBottom"}
        else:
            cols = [s["color"] for s in styles]
            st["gradient"], st["color"] = None, _hex_med(cols)
            if _spread(cols) > COLOR_SAME:
                self._input(ctx, key + "Color", {"type": "Color3", "default": c3(st["color"]), "description": f"Farbe von {lid}"},
                            lambda it: c3(find(it).get("color") or "#FFFFFF") if find(it) else None)
                color = {"$input": key + "Color"}
        return SB.text_label(st, lid, name, (0, 0), {"$input": key + "Text"}, color=color, top=top, bottom=bottom)
