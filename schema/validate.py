"""Roblox UI Document v2: Schema-Pruefung + semantische Regeln.

Aufruf:
    python3 -I validate.py <dokument.json> [--schema PFAD] [--registry PFAD]

Ohne --registry wird ../api-registry/ui-registry.json neben diesem Skript gesucht.
Ohne Registry entfallen V2, V3 und die Klassenpruefung in V4.

Regeln
  V1  IDs eindeutig
  V2  Klasse existiert/erstellbar, Property existiert, ist schreibbar, Werttyp passt (Registry)
  V3  Enum und Enum-Wert existieren (Registry)
  V4  Selector-Syntax, gueltige GuiStates, bekannte Klassen
  V4b Jeder @Name verweist auf einen StyleQuery-Knoten mit diesem Namen
  V5  Nicht-Release-Features (Registry) sind in features[] deklariert
  V6  Verweise loesbar (Sheets, Assets, Actions, Animationen, State, Themes)
  V7  Keypoints 0..1 aufsteigend
  V8  Kein Konflikt zwischen direkt gesetzten Werten / Tweens und StyleRules
  V9  Tokens in jedem Theme aufloesbar, alle Themes mit gleichem Token-Satz
  W1  Regel matcht kein Element (Warnung)
  W2  Groessen-StyleQuery misst ein Element, dessen Groesse eine andere @Query-Regel aendert (Kopplung)
  W3  Textkontrast im Basiszustand pro Theme unter WCAG (4.5:1, grosse Schrift 3.0:1); Text mit Kontur wird gegen die Konturfarbe gemessen
  W4  UIScale skaliert nicht um die Mitte (AnchorPoint) oder Element haengt direkt in einem Layout
  W5  StyleSheet mit Regeln ist weder per styleLink noch per Derive erreichbar (Regeln wirken nie)
  W6  Geschwister unter einem Layout (SortOrder LayoutOrder) mit gleicher LayoutOrder: Reihenfolge in Roblox nicht festgelegt
"""
import json
import os
import re
import sys

import jsonschema

GUI_STATES = {"Idle", "Hover", "Press", "NonInteractable"}
HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- Hilfen
def walk(node, parent=None):
    yield node, parent
    for c in node.get("children", []):
        yield from walk(c, node)


def walk_rules(rules, parent_rule=None):
    for r in rules:
        yield r, parent_rule
        yield from walk_rules(r.get("rules", []), r)


def find(obj, key):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from find(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from find(v, key)


# ---------------------------------------------------------------- Selektoren
COMPOUND_RE = re.compile(
    r"(?P<cls>[A-Za-z_][A-Za-z0-9_]*)?"
    r"(?P<mods>(?:\.[A-Za-z_][A-Za-z0-9_-]*|#[A-Za-z_][A-Za-z0-9_]*|:(?!:)[A-Za-z]+|@[A-Za-z_][A-Za-z0-9_]*)*)"
    r"(?:::(?P<pseudo>[A-Za-z_][A-Za-z0-9_]*))?"
)
MOD_RE = re.compile(r"([.#@]|:)([A-Za-z_][A-Za-z0-9_-]*)")


class SelectorError(Exception):
    pass


def parse_compound(text, pos):
    m = COMPOUND_RE.match(text, pos)
    if not m or m.end() == pos:
        raise SelectorError(f"unerwartetes Zeichen bei Position {pos}: '{text[pos:pos + 10]}'")
    c = {"cls": m.group("cls"), "tags": [], "names": [], "states": [], "queries": [], "pseudo": m.group("pseudo")}
    for kind, name in MOD_RE.findall(m.group("mods") or ""):
        {".": c["tags"], "#": c["names"], ":": c["states"], "@": c["queries"]}[kind].append(name)
    return c, m.end()


def parse_complex(text):
    """'.A > Frame >> X::UICorner' -> [(None, cA), ('>', cFrame), ('>>', cX)]"""
    parts, pos, comb = [], 0, None
    text = text.strip()
    if not text:
        raise SelectorError("leerer Selector")
    if text.startswith(">>"):
        comb, pos = ">>", 2
    elif text.startswith(">"):
        comb, pos = ">", 1
    while pos < len(text):
        while pos < len(text) and text[pos] == " ":
            pos += 1
        if parts and parts[-1][1]["pseudo"]:
            raise SelectorError("::Pseudo darf nur im letzten Teil stehen")
        c, pos = parse_compound(text, pos)
        parts.append((comb, c))
        j = pos
        while j < len(text) and text[j] == " ":
            j += 1
        if j >= len(text):
            break
        if text.startswith(">>", j):
            comb, pos = ">>", j + 2
        elif text[j] == ">":
            comb, pos = ">", j + 1
        else:
            raise SelectorError(f"Leerzeichen ohne Kombinator vor '{text[j:j + 12]}' (nutze '>>' fuer Nachfahren)")
    return parts


def parse_selector(text):
    return [parse_complex(t) for t in text.split(",")]


def nest(parent_complexes, child_text):
    """Verschachtelte Regel relativ zur Eltern-Regel aufloesen."""
    out = []
    for child in parse_selector(child_text):
        for par in parent_complexes:
            first_comb, first = child[0]
            if first_comb is None and first["cls"] is None and not first["tags"] and not first["names"]:
                # :State, ::Pseudo oder @Query verfeinern das Eltern-Element
                base = {k: (list(v) if isinstance(v, list) else v) for k, v in par[-1][1].items()}
                for k in ("states", "queries"):
                    base[k] += first[k]
                if first["pseudo"]:
                    base["pseudo"] = first["pseudo"]
                out.append(par[:-1] + [(par[-1][0], base)] + child[1:])
            else:
                # Annahme: fehlender Kombinator am Anfang = Nachfahre (>>)
                out.append(par + [(first_comb or ">>", first)] + child[1:])
    return out


# ---------------------------------------------------------------- Kontext
class Ctx:
    def __init__(self, doc, registry):
        self.doc = doc
        self.reg = registry
        self.errors, self.warnings = [], []
        self.nodes, self.parent = {}, {}
        for n, p in walk(doc["root"]):
            self.nodes[n["id"]] = n
            self.parent[n["id"]] = p
        self.sheets = {s["id"]: s for s in doc.get("stylesheets", [])}
        self.repeat_of = {}  # Name der repeat-Variable -> Liste der Mock-Eintraege
        variables = doc.get("state", {}).get("variables", {})
        for n in self.nodes.values():
            r = n.get("repeat")
            if r:
                v = variables.get(r["$state"].split(".")[0], {})
                self.repeat_of[r["as"]] = v.get("mock", v.get("default")) or []

    def tags_of(self, node):
        """Feste Tags plus alle Werte, die eine Tag-Bindung laut Mock-Daten annehmen kann."""
        out = set()
        for t in node.get("tags", []):
            if isinstance(t, str):
                out.add(t)
                continue
            head, *rest = t["$state"].split(".")
            items = self.repeat_of.get(head)
            if items is None:
                v = self.doc.get("state", {}).get("variables", {}).get(head, {})
                items = [v.get("mock", v.get("default"))]
            for it in items:
                for k in rest:
                    it = it.get(k) if isinstance(it, dict) else None
                for x in it if isinstance(it, list) else [it]:
                    if isinstance(x, str) and x:
                        out.add(x)
        return out

    def err(self, rule, msg):
        self.errors.append(f"{rule} {msg}")

    def warn(self, rule, msg):
        self.warnings.append(f"{rule} {msg}")

    def cls(self, name):
        return (self.reg or {}).get("classes", {}).get(name)

    def is_a(self, class_name, base):
        if class_name == base:
            return True
        c = self.cls(class_name)
        return bool(c and base in c.get("inherits", []))

    def prop(self, class_name, prop):
        c = self.cls(class_name)
        if not c:
            return None
        for cn in [class_name] + c.get("inherits", []):
            for p in (self.cls(cn) or {}).get("properties", []):
                if p["name"] == prop:
                    return p
        return None


def check_value_type(ctx, where, pinfo, value):
    """Grobe Typpruefung Registry-Typ vs. Dokumentwert. State-Bindings werden ausgelassen."""
    if pinfo is None or value is None:
        return
    if isinstance(value, dict) and ("$token" in value or "$state" in value):
        return
    t, cat = pinfo["type"], pinfo.get("typeCategory")
    if cat == "Enum":
        if not (isinstance(value, dict) and value.get("$type") == "Enum"):
            ctx.err("V2", f"{where}: erwartet Enum.{t}")
        elif value["enum"] != t:
            ctx.err("V2", f"{where}: erwartet Enum.{t}, nicht Enum.{value['enum']}")
        return
    if cat == "Class":
        if not (isinstance(value, dict) and value.get("$type") == "Ref"):
            ctx.err("V2", f"{where}: erwartet Ref auf Instance")
        return
    prim = {"bool": bool, "string": str, "float": (int, float), "double": (int, float), "int": int, "int64": int}
    if t in prim:
        if isinstance(value, dict) and value.get("$type") == "LocalizedString" and t == "string":
            return
        if not isinstance(value, prim[t]) or (t != "bool" and isinstance(value, bool)):
            ctx.err("V2", f"{where}: erwartet {t}, gefunden {type(value).__name__}")
        return
    expected = {"ContentId": "Content"}.get(t, t)
    if isinstance(value, dict) and "$type" in value and value["$type"] != expected:
        ctx.err("V2", f"{where}: erwartet {expected}, gefunden {value['$type']}")


def check_enums(ctx, obj, where):
    if not ctx.reg:
        return
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if o.get("$type") == "Enum":
                items = ctx.reg.get("enums", {}).get(o["enum"])
                if items is None:
                    ctx.err("V3", f"{where}: Enum.{o['enum']} unbekannt")
                elif o["value"] not in {i["name"] for i in items}:
                    ctx.err("V3", f"{where}: Enum.{o['enum']}.{o['value']} unbekannt")
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)


def compound_matches(ctx, c, node):
    if c["cls"] and not ctx.is_a(node["className"], c["cls"]):
        return False
    tags = ctx.tags_of(node)
    if any(t not in tags for t in c["tags"]):
        return False
    if any(n != node["name"] for n in c["names"]):
        return False
    for q in c["queries"]:
        if not any(ch["className"] == "StyleQuery" and ch["name"] == q for ch in node.get("children", [])):
            return False
    return True  # :State gilt als "kann zutreffen"


def complex_matches(ctx, parts, node):
    comb, c = parts[-1]
    if not compound_matches(ctx, c, node):
        return False
    if len(parts) == 1:
        return True
    rest = parts[:-1]
    p = ctx.parent.get(node["id"])
    if comb == ">":
        return p is not None and complex_matches(ctx, rest, p)
    while p is not None:
        if complex_matches(ctx, rest, p):
            return True
        p = ctx.parent.get(p["id"])
    return False


def linked_sheets(ctx):
    """Sheets, deren Regeln auf den Baum wirken (StyleLink + Derive-Kette, alle Themes)."""
    seen = set()
    themes = (ctx.doc.get("themes") or {}).get("available", [])

    def visit(sid):
        if sid in seen or sid not in ctx.sheets:
            return
        seen.add(sid)
        for d in ctx.sheets[sid].get("derives", []):
            for t in ([d["stylesheet"]] if "stylesheet" in d else themes):
                visit(t)

    for n in ctx.nodes.values():
        if "styleLink" in n:
            visit(n["styleLink"])
    return seen


def token_scope(ctx, sid, theme, seen=None):
    seen = seen if seen is not None else set()
    if sid in seen or sid not in ctx.sheets:
        return {}
    seen.add(sid)
    scope = {}
    for d in ctx.sheets[sid].get("derives", []):
        target = d.get("stylesheet") or (theme if d.get("activeTheme") else None)
        if target:
            scope.update(token_scope(ctx, target, theme, seen))
    scope.update(ctx.sheets[sid].get("tokens", {}))
    return scope


def resolve_token(scope, name, depth=0):
    v = scope.get(name)
    if isinstance(v, dict) and "$token" in v and depth < 16:
        return resolve_token(scope, v["$token"], depth + 1)
    return v


# ---------------------------------------------------------------- Regeln
def semantic(ctx):
    doc = ctx.doc
    ids = {}

    def reg(i, where):
        if i in ids:
            ctx.err("V1", f"doppelte id '{i}' ({where} und {ids[i]})")
        ids[i] = where

    for n, _ in walk(ctx.doc["root"]):  # nicht ctx.nodes: das Dict verschluckt doppelte IDs
        reg(n["id"], "node")
    all_rules = []
    for s in ctx.sheets.values():
        reg(s["id"], "stylesheet")
        for r, par in walk_rules(s.get("rules", [])):
            reg(r["id"], "rule")
            all_rules.append((s, r, par))
    assets = {a["id"] for a in doc.get("assets", [])}
    actions = {a["id"] for a in doc.get("actions", [])}
    anims = {a["id"] for a in doc.get("animations", [])}
    for group, where in ((assets, "asset"), (actions, "action"), (anims, "animation")):
        for i in group:
            reg(i, where)

    # V2, V3, V5 auf Knoten
    features_by_class = {}
    for fid, f in ((ctx.reg or {}).get("features") or {}).items():
        for c in f.get("classes", []):
            features_by_class[c] = (fid, f.get("status"))
    declared = {f["id"] for f in doc.get("features", [])}
    for n in ctx.nodes.values():
        where = f"{n['id']} ({n['className']})"
        if ctx.reg:
            c = ctx.cls(n["className"])
            if not c:
                ctx.err("V2", f"{where}: Klasse nicht in der Registry")
            elif not c.get("creatable", True):
                ctx.err("V2", f"{where}: Klasse nicht erstellbar")
            for k, v in n.get("properties", {}).items():
                p = ctx.prop(n["className"], k)
                if c and p is None:
                    ctx.err("V2", f"{where}.{k}: Property existiert nicht")
                elif p and p.get("readOnly"):
                    ctx.err("V2", f"{where}.{k}: Property ist schreibgeschuetzt")
                else:
                    check_value_type(ctx, f"{where}.{k}", p, v)
        check_enums(ctx, n.get("properties", {}), where)
        check_enums(ctx, n.get("conditions", {}), where)
        fs = features_by_class.get(n["className"])
        if fs and fs[1] not in ("release", None) and fs[0] not in declared:
            ctx.err("V5", f"{where}: Feature '{fs[0]}' ({fs[1]}) fehlt in features[]")

    # V6 Verweise
    for n in ctx.nodes.values():
        if "styleLink" in n and n["styleLink"] not in ctx.sheets:
            ctx.err("V6", f"styleLink '{n['styleLink']}' unbekannt")
        for ev, lst in n.get("events", {}).items():
            for a in lst:
                if a not in actions:
                    ctx.err("V6", f"{n['id']}.{ev}: Action '{a}' unbekannt")
    for s in ctx.sheets.values():
        for d in s.get("derives", []):
            if "stylesheet" in d and d["stylesheet"] not in ctx.sheets:
                ctx.err("V6", f"derive '{d['stylesheet']}' unbekannt")
    for v in find(doc, "asset"):
        if isinstance(v, str) and v not in assets:
            ctx.err("V6", f"Asset '{v}' unbekannt")
    for a in doc.get("animations", []):
        if a["target"] not in ctx.nodes:
            ctx.err("V6", f"Animation-Ziel '{a['target']}' unbekannt")
        if a.get("then") and a["then"] not in anims:
            ctx.err("V6", f"Animation '{a['then']}' unbekannt")
    th = doc.get("themes")
    for a in doc.get("actions", []):
        if a.get("kind") == "playAnimation" and a["animation"] not in anims:
            ctx.err("V6", f"Animation '{a['animation']}' unbekannt")
        if a.get("kind") == "setTheme" and a["theme"] not in (th or {}).get("available", []):
            ctx.err("V6", f"Theme '{a['theme']}' nicht in themes.available")
    if th:
        for t in [th["default"], *th["available"]]:
            if ctx.sheets.get(t, {}).get("role") != "theme":
                ctx.err("V6", f"Theme '{t}' ist kein StyleSheet mit role=theme")
        if th["default"] not in th["available"]:
            ctx.err("V6", "themes.default fehlt in themes.available")
    variables = set(doc.get("state", {}).get("variables", {}))
    repeat_names = {n["repeat"]["as"] for n in ctx.nodes.values() if "repeat" in n}
    for path in find(doc, "$state"):
        if path.split(".")[0] not in variables | repeat_names:
            ctx.err("V6", f"State '{path}' unbekannt")

    # V7
    for kp in find(doc, "keypoints"):
        times = [k["time"] for k in kp]
        if times != sorted(times) or times[0] != 0 or times[-1] != 1:
            ctx.err("V7", f"Keypoints nicht 0..1 aufsteigend: {times}")

    # V9 Themes und Tokens
    themes = (th or {}).get("available") or [None]
    if th:
        sets = {t: set(ctx.sheets.get(t, {}).get("tokens", {})) for t in th["available"]}
        union = set().union(*sets.values())
        for t, keys in sets.items():
            if keys != union:
                ctx.err("V9", f"Theme '{t}' fehlen Tokens: {sorted(union - keys)}")
    for s in ctx.sheets.values():
        for theme in themes:
            scope = token_scope(ctx, s["id"], theme)
            refs = list(find(s.get("tokens", {}), "$token")) + list(find(s.get("rules", []), "$token"))
            for t in sorted(set(refs)):
                if resolve_token(scope, t) is None:
                    ctx.err("V9", f"Sheet '{s['id']}': Token '{t}' nicht aufloesbar" + (f" mit Theme '{theme}'" if theme else ""))

    # V4, V8, W1 Regeln
    query_names = {n["name"] for n in ctx.nodes.values() if n["className"] == "StyleQuery"}
    active = linked_sheets(ctx)
    rule_complex = {}
    targets = {}
    for s, r, par in all_rules:
        try:
            cx = nest(rule_complex.get(par["id"], []), r["selector"]) if par else parse_selector(r["selector"])
        except SelectorError as e:
            ctx.err("V4", f"Regel {r['id']} '{r['selector']}': {e}")
            rule_complex[r["id"]] = []
            continue
        rule_complex[r["id"]] = cx
        for parts in cx:
            for _, c in parts:
                for st in c["states"]:
                    if st not in GUI_STATES:
                        ctx.err("V4", f"Regel {r['id']}: ':{st}' ist kein GuiState ({', '.join(sorted(GUI_STATES))})")
                for q in c["queries"]:
                    if q not in query_names:
                        ctx.err("V4b", f"Regel {r['id']}: '@{q}' hat keinen StyleQuery-Knoten namens '{q}' (eingebaute Queries in v2 nicht erlaubt)")
                for cl in (c["cls"], c["pseudo"]):
                    if cl and ctx.reg and not ctx.cls(cl):
                        ctx.err("V4", f"Regel {r['id']}: Klasse '{cl}' unbekannt")
        check_enums(ctx, r.get("properties", {}), f"Regel {r['id']}")
        if s["id"] not in active or not r.get("properties"):
            continue
        hits = [(n, parts) for n in ctx.nodes.values() for parts in cx if complex_matches(ctx, parts, n)]
        if not hits:
            ctx.warn("W1", f"Regel {r['id']} '{r['selector']}' matcht kein Element")
        for n, parts in hits:
            pseudo = parts[-1][1]["pseudo"]
            target_cls = pseudo or n["className"]
            for k, v in r["properties"].items():
                p = ctx.prop(target_cls, k) if ctx.reg else None
                if ctx.reg and ctx.cls(target_cls) and p is None:
                    ctx.err("V2", f"Regel {r['id']}: {target_cls}.{k} existiert nicht")
                for theme in themes:
                    vv = resolve_token(token_scope(ctx, s["id"], theme), v["$token"]) if isinstance(v, dict) and "$token" in v else v
                    check_value_type(ctx, f"Regel {r['id']} -> {target_cls}.{k}", p, vv)
                if not pseudo:
                    targets.setdefault((n["id"], k), set()).add(r["id"])
                    if k in n.get("properties", {}):
                        ctx.err("V8", f"{n['id']}.{k} ist direkt gesetzt und blockiert Regel {r['id']} ('{r['selector']}'). Wert in eine Regel verschieben.")
    for a in doc.get("animations", []):
        for k in {**a.get("from", {}), **a["to"]}:
            rs = targets.get((a["target"], k))
            if rs:
                ctx.err("V8", f"Animation {a['id']} tweent {a['target']}.{k}, das Regel(n) {sorted(rs)} steuern. Der Tween setzt den Wert direkt und schaltet die Regel ab; besser UIScale oder CanvasGroup animieren.")
    for n in ctx.nodes.values():
        lay = [c for c in n.get("children", []) if c["className"] in ("UIListLayout", "UIGridLayout")]
        if not lay:
            continue
        so = lay[0].get("properties", {}).get("SortOrder", {})
        default = "LayoutOrder" if lay[0]["className"] == "UIGridLayout" else "Name"
        if (so.get("value") if isinstance(so, dict) else default) != "LayoutOrder":
            continue
        orders = {}
        for c in n.get("children", []):
            if c["className"] in LAYOUTS or c["className"] in ("UIPadding", "UIStroke", "UIGradient", "UICorner", "UIScale", "UISizeConstraint", "StyleQuery", "UIShadow", "UIAspectRatioConstraint"):
                continue
            if "repeat" in c and "LayoutOrder" not in c.get("properties", {}):
                continue  # Export setzt LayoutOrder = Index
            lo = c.get("properties", {}).get("LayoutOrder", 0)
            orders.setdefault(lo if isinstance(lo, (int, float)) else str(lo), []).append(c["id"])
        for lo, ids in orders.items():
            if len(ids) > 1:
                ctx.warn("W6", f"{n['id']}: {', '.join(ids)} haben dieselbe LayoutOrder {lo}; Reihenfolge in Roblox nicht festgelegt")
    for s in ctx.sheets.values():
        if s.get("rules") and s["id"] not in active:
            ctx.warn("W5", f"StyleSheet '{s['id']}' hat Regeln, ist aber nicht verlinkt (styleLink fehlt?): keine Regel wirkt")
    rule_list = [(s, r, rule_complex.get(r["id"], [])) for s, r, _ in all_rules if s["id"] in active]
    design_checks(ctx, rule_list, themes)
    # doppelte Meldungen entfernen, Reihenfolge behalten
    ctx.errors = list(dict.fromkeys(ctx.errors))
    ctx.warnings = list(dict.fromkeys(ctx.warnings))


# ---------------------------------------------------------------- Design-Warnungen (W2-W4)
SIZE_PROPS = {"Size", "AutomaticSize"}
TEXT_CLASSES = {"TextLabel", "TextButton", "TextBox"}
BOLD = {"SemiBold", "Bold", "ExtraBold", "Heavy"}
LAYOUTS = {"UIListLayout", "UIGridLayout", "UITableLayout", "UIPageLayout"}


def styled(ctx, node, rule_list, theme):
    """Basiszustand: Regeln ohne :State und ohne @Query, nach priority, dann Reihenfolge; direkte Werte gewinnen."""
    hits = []
    for order, (s, r, cx) in enumerate(rule_list):
        for parts in cx:
            if parts[-1][1]["pseudo"] or any(c["states"] or c["queries"] for _, c in parts):
                continue
            if complex_matches(ctx, parts, node):
                hits.append((r.get("priority", 0), order, s, r))
                break
    out = {}
    for _, _, s, r in sorted(hits, key=lambda h: (h[0], h[1])):
        scope = token_scope(ctx, s["id"], theme)
        for k, v in r.get("properties", {}).items():
            out[k] = resolve_token(scope, v["$token"]) if isinstance(v, dict) and "$token" in v else v
    out.update(node.get("properties", {}))
    return out


def luminance(hexcol):
    ch = [int(hexcol[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    ch = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def color_of(v):
    return v["value"] if isinstance(v, dict) and v.get("$type") == "Color3" else None


def design_checks(ctx, rule_list, themes):
    # W2: Groessen-Query misst ein Element, dessen Groesse selbst von einer @Query-Regel abhaengt
    for q in ctx.nodes.values():
        if q["className"] != "StyleQuery" or not set(q.get("conditions", {})) & {"MinSize", "MaxSize", "AspectRatioRange"}:
            continue
        measured = []
        p = ctx.parent.get(q["id"])
        while p is not None:
            measured.append(p)
            p = ctx.parent.get(p["id"])
        for s, r, cx in rule_list:
            if not SIZE_PROPS & set(r.get("properties", {})):
                continue
            for parts in cx:
                qs = [qq for _, c in parts for qq in c["queries"]]
                if qs and not parts[-1][1]["pseudo"] and any(complex_matches(ctx, parts, m) for m in measured):
                    ctx.warn("W2", f"StyleQuery '{q['name']}' misst {measured[0]['id']}, dessen Groesse (oder die eines Vorfahren) Regel {r['id']} per @{', @'.join(qs)} aendert. Die Queries sind gekoppelt; Query hoeher im Baum (z. B. an der ScreenGui) ansetzen.")

    # W3: Textkontrast im Basiszustand, pro Theme (WCAG: 4.5, grosse Schrift 3.0)
    for n in ctx.nodes.values():
        if n["className"] not in TEXT_CLASSES:
            continue
        for theme in themes:
            st = styled(ctx, n, rule_list, theme)
            fg = color_of(st.get("TextColor3"))
            if not fg:
                continue
            bg, cur, cst = None, n, st
            # Kontur (UIStroke Contextual, >= 2 px, deckend) liegt direkt um die Glyphen: dann zaehlt sie als Hintergrund
            for ch in n.get("children", []):
                if ch["className"] != "UIStroke":
                    continue
                sst = styled(ctx, ch, rule_list, theme)
                mode = sst.get("ApplyStrokeMode", {})
                if (mode.get("value") if isinstance(mode, dict) else mode) == "Border":
                    continue
                th, tr = sst.get("Thickness", 1), sst.get("Transparency", 0)
                if isinstance(th, (int, float)) and th >= 2 and isinstance(tr, (int, float)) and tr <= 0.5 and color_of(sst.get("Color")):
                    bg, cur = color_of(sst["Color"]), None
            while cur is not None:
                if cst.get("BackgroundTransparency", 0) < 1 and color_of(cst.get("BackgroundColor3")):
                    bg = color_of(cst["BackgroundColor3"])
                    break
                cur = ctx.parent.get(cur["id"])
                cst = styled(ctx, cur, rule_list, theme) if cur is not None else {}
            if not bg:
                continue
            size = st.get("TextSize") if isinstance(st.get("TextSize"), (int, float)) else 14
            font = st.get("FontFace") if isinstance(st.get("FontFace"), dict) else {}
            large = size >= 24 or (size >= 18.66 and font.get("weight") in BOLD)
            need = 3.0 if large else 4.5
            ratio = contrast(fg, bg)
            if ratio < need:
                ctx.warn("W3", f"{n['id']}: Kontrast {ratio:.2f}:1 ({fg} auf {bg}) unter {need}:1" + (f" im Theme '{theme}'" if theme else ""))

    # W4: UIScale skaliert um den AnchorPoint seines Elements
    scaled = []
    for s, r, cx in rule_list:
        for parts in cx:
            if parts[-1][1]["pseudo"] == "UIScale":
                scaled += [(n, f"Regel {r['id']}") for n in ctx.nodes.values() if complex_matches(ctx, parts, n)]
    for a in ctx.doc.get("animations", []):
        t = ctx.nodes.get(a["target"])
        if t and t["className"] == "UIScale" and ctx.parent.get(t["id"]) is not None:
            scaled.append((ctx.parent[t["id"]], f"Animation {a['id']}"))
    for n, why in scaled:
        st = styled(ctx, n, rule_list, themes[0])
        ap = st["AnchorPoint"].get("value", [0, 0]) if isinstance(st.get("AnchorPoint"), dict) else [0, 0]
        if ap != [0.5, 0.5]:
            ctx.warn("W4", f"{why}: UIScale auf {n['id']} skaliert um AnchorPoint {ap}, nicht um die Mitte. AnchorPoint 0.5, 0.5 setzen.")
        par = ctx.parent.get(n["id"])
        if par is not None and any(c["className"] in LAYOUTS for c in par.get("children", [])):
            ctx.warn("W4", f"{why}: {n['id']} wird von einem Layout positioniert; Element in einen Wrapper-Frame legen, damit es um die Mitte skaliert.")


def default_registry():
    p = os.path.join(HERE, "..", "api-registry", "ui-registry.json")
    return p if os.path.exists(p) else None


def main(argv):
    args = {"schema": os.path.join(HERE, "roblox-ui-document.schema.json"), "registry": default_registry()}
    pos = []
    it = iter(argv)
    for a in it:
        if a in ("--schema", "--registry"):
            args[a[2:]] = next(it)
        else:
            pos.append(a)
    doc = json.load(open(pos[0], encoding="utf-8"))
    schema = json.load(open(args["schema"], encoding="utf-8"))
    registry = json.load(open(args["registry"], encoding="utf-8")) if args["registry"] else None
    errs = [f"SCHEMA {list(e.absolute_path)}: {e.message[:200]}" for e in jsonschema.Draft202012Validator(schema).iter_errors(doc)]
    warns = []
    if not errs:
        ctx = Ctx(doc, registry)
        semantic(ctx)
        errs, warns = ctx.errors, ctx.warnings
        if not registry:
            warns.append("INFO ohne API Registry: V2, V3 und Klassenpruefung in V4 uebersprungen")
    for e in errs:
        print("FEHLER ", e)
    for w in warns:
        print("WARNUNG", w)
    print("OK" if not errs else f"{len(errs)} Fehler", f"({len(warns)} Warnungen)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
