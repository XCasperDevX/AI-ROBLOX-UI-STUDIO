#!/usr/bin/env python3
"""Roblox UI Document -> reines Luau (Ausbaustufe 7): ein ModuleScript-Baum ohne Pakete.

Gleiche Schnittstelle wie der React-Luau-Export (mount, update, patch, setTheme, unmount, Contract),
gleiche Styles.luau, Contract.luau, Assets.luau, Mock.luau und Runtime.luau. Statt der React-Komponente
beschreibt App.luau den Baum als Daten mit kleinen Funktionen fuer gebundene Werte und Events;
Mount.luau baut die Instanzen mit Instance.new und setzt bei einer Aenderung nur die Properties,
die von den geaenderten Werten abhaengen.

Aufruf: python export/luau/export_luau.py <dokument.json> [--out <ordner>] [--debug-ids]
"""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MOUNT_FILE = os.path.join(HERE, "Mount.luau")
LUAU_EXPORTER_VERSION = "0.1.0"


def _base():
    # dasselbe Modulobjekt wie rui_core (rui_export_react_luau), damit ExportError dieselbe Klasse ist
    for known in ("rui_export_react_luau", "export_react_luau"):
        if known in sys.modules:
            return sys.modules[known]
    name = "export_react_luau"
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "export", "react-luau", "export_react_luau.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


x = _base()
Code, lstr, lkey, IDENT, ExportError = x.Code, x.lstr, x.lkey, x.IDENT, x.ExportError


def _field(name):
    return f".{name}" if IDENT.match(name) else f"[{lstr(name)}]"


class LuauExporter(x.Exporter):
    def __init__(self, doc, registry, **opts):
        super().__init__(doc, registry, **opts)
        # Zustand liegt in der Tabelle S, Listeneintraege in der Tabelle I (mit Kette zu aeusseren Eintraegen)
        self.var_of = {}
        for name in self.vars:
            self.var_local[name] = "S" + _field(name)
            self.var_of[self.var_local[name]] = name
            if name in self.var_setter:
                self.var_setter[name] = "ctx.set" + _field(name)
        # Ausbaustufe 11: hochzaehlende Zahlen = abgeleitete Eintraege in S, Mount laesst sie nachlaufen
        self.count_names = {}
        for i, (key, _) in enumerate(sorted(self.count_up.items(), key=lambda kv: kv[1])):
            name = f"{key[0]}__shown{i + 1}"
            self.count_names[key] = name
            self.count_up[key] = "S" + _field(name)
            self.var_of[self.count_up[key]] = name
        if self.virtual:
            self.warn("repeat.virtual: der Luau-Export baut alle Eintraege (virtuelle Listen nur im React-Export)")
            self.virtual = {}
            self.virtual_scroller = {}

    def header(self, file, purpose):
        meta = self.doc["meta"]
        return "\n".join([
            f"-- {self.module}/{file}: {purpose}",
            f"-- Erzeugt von swissui-studio Luau-Export {LUAU_EXPORTER_VERSION} (ohne Pakete).",
            f"-- Quelle: Roblox UI Document {lstr(meta['name'])}, Roblox API {meta.get('apiVersion', 'unbekannt')}. Hash des Dokuments: Manifest.luau.",
            "-- Nicht von Hand aendern: das Dokument bearbeiten und neu exportieren.",
        ]) + "\n"

    # ---------------------------------------------------------- App.luau als Daten
    def input_expr(self):
        return "S.__input"

    def deps_of(self, v):
        out = {self.var_of[n] for n in self.state_deps(v, set())}
        self._count_deps(v, out)
        if "$keyHint" in json.dumps(v):
            out.add("__input")
        return sorted(out)

    def _count_deps(self, v, out):
        if isinstance(v, dict):
            if "$state" in v and "countUp" in v:
                key = (v["$state"], float(v["countUp"]))
                if key in self.count_names:
                    out.add(self.count_names[key])
            for x in v.values():
                self._count_deps(x, out)
        elif isinstance(v, list):
            for x in v:
                self._count_deps(x, out)

    def gen_app(self):
        c = Code()
        c.line("local Runtime = require(script.Parent.Runtime)")
        c.line("local Assets = require(script.Parent.Assets)")
        c.line("local Styles = require(script.Parent.Styles)")
        c.line()
        self.gen_types(c)
        self.gen_static_tables(c)
        c.line("local App = {}")
        c.line()
        c.line("-- Variablen: external = vom Spiel (props), sonst lokaler Zustand der UI")
        c.line("App.vars = {")
        c.indent()
        for n in sorted(self.vars):
            ext = self.vars[n].get("source", "local") == "external"
            c.line(f"{{ name = {lstr(n)}, external = {str(ext).lower()}, default = function(): any return {self.var_default(n)} end }},")
        c.dedent()
        c.line("}")
        c.line(f"App.usesInput = {str(self.uses_input).lower()} -- Tasten-Hinweise: S.__input = zuletzt benutztes Eingabegeraet")
        c.line("-- Hochzaehlende Zahlen: name folgt from in duration Sekunden")
        c.line("App.countUps = {")
        c.indent()
        for (var, dur), name in sorted(self.count_names.items(), key=lambda kv: kv[1]):
            c.line(f"{{ from = {lstr(var)}, name = {lstr(name)}, duration = {self.plain(dur)} }},")
        c.dedent()
        c.line("}")
        anims = self.doc.get("animations", [])
        c.line(f"App.animations = {'ANIMATIONS' if anims else '{}'}")
        for trig in ("mount", "unmount"):
            ids = sorted(a["id"] for a in anims if a.get("trigger", "manual") == trig)
            c.line(f"App.{trig}Animations = {{ {', '.join(lstr(i) for i in ids)} }}")
        c.line()
        c.line("-- Dienst-Properties, die dem Zustand folgen (beim Aushaengen zurueckgesetzt)")
        c.line("App.services = {")
        c.indent()
        for svc in sorted(self.doc.get("services", {})):
            for prop in sorted(self.doc["services"][svc]):
                v = self.doc["services"][svc][prop]
                p = self.settable(svc, prop, f"services.{svc}.{prop}")
                deps = self.deps_of(v)
                c.line(f"{{ service = {lstr(svc)}, property = {lstr(prop)}, deps = {{ {', '.join(lstr(d) for d in deps)} }},")
                c.line(f"\tget = function(S: any, I: any): any return {self.node_value(v, p, {}, f'services.{svc}.{prop}')} end }},")
        c.dedent()
        c.line("}")
        c.line()
        c.line("-- Instance Tree: props = feste Werte, bind = Werte aus dem Zustand (deps = Variablen), events = Actions")
        c.line("App.screens = {")
        c.indent()
        for s in self.screens:
            self.gen_spec(c, s, {})
        c.dedent()
        c.line("}")
        c.line()
        c.line("return App")
        return self.header("App.luau", "Instance Tree als Daten fuer Mount.luau (reines Luau, ohne React).") + "\n" + c.text()

    def gen_spec(self, c, node, scope):
        if "component" in node:
            raise ExportError(f"{node['id']}: Komponenten muessen vor dem Luau-Export eingesetzt sein")
        cls = node["className"]
        where = node["id"]
        if self.reg and not self.cls(cls):
            raise ExportError(f"{where}: Klasse {cls} fehlt in der API Registry")
        if self.reg and not self.cls(cls).get("creatable", True):
            raise ExportError(f"{where}: Klasse {cls} ist nicht erstellbar")
        inner = scope
        r = node.get("repeat")
        if r:
            if r["$state"].split(".")[0] not in self.vars and r["$state"].split(".")[0] not in scope:
                raise ExportError(f"{where}: repeat auf unbekannte Variable {r['$state']}")
            inner = dict(scope)
            shape = self.vars[r["$state"]].get("itemShape") if r["$state"] in self.vars else None
            inner[r["as"]] = ("I" + _field(r["as"]), shape)
            keyexpr = ("I" + _field(r["as"]) + _field(r["key"])) if r.get("key") else "I.__i"
            part = f'"[" .. tostring({keyexpr}) .. "]"'
            inner["$suffix"] = f"{scope['$suffix']} .. {part}" if "$suffix" in scope else part
        c.line("{")
        c.indent()
        c.line(f"class = {lstr(cls)}, name = {lstr(node['name'])}, id = {lstr(node['id'])},")
        if r:
            lst = self.state_path(r["$state"], scope, where)
            deps = self.deps_of({"$state": r["$state"]})
            c.line(f"rep = {{ as = {lstr(r['as'])}, key = {lstr(r['key']) if r.get('key') else 'nil'}, deps = {{ {', '.join(lstr(d) for d in deps)} }},")
            c.line(f"\tlist = function(S: any, I: any): any return {lst} end }},")
            direct = node.get("properties") or {}
            if "LayoutOrder" not in direct and self.prop(cls, "LayoutOrder"):
                c.line("order = true,")
        static, bound, refs = [], [], []
        direct = node.get("properties") or {}
        for k in sorted(direct):
            v = direct[k]
            if isinstance(v, dict) and v.get("$type") == "Ref":
                self.settable(cls, k, f"{where}.{k}")
                refs.append((k, v["node"]))
                continue
            p = self.settable(cls, k, f"{where}.{k}")
            if self.deps_of(v) or ("$state" in json.dumps(v)):
                bound.append((k, self.node_value(v, p, inner, f"{where}.{k}"), self.deps_of(v)))
            else:
                static.append((k, self.node_value(v, p, inner, f"{where}.{k}")))
        if static:
            c.line("props = {")
            c.indent()
            for k, v in static:
                c.line(f"{lkey(k)} = {v},")
            c.dedent()
            c.line("},")
        tags = node.get("tags") or []
        if tags and all(isinstance(t, str) for t in tags):
            c.line(f"tags = {lstr(' '.join(tags))},")
        elif tags:
            parts = [lstr(t) if isinstance(t, str) else self.node_value(t, None, inner, f"{where}.tags") for t in tags]
            bound.append(("__tags", "Runtime.tags({ " + ", ".join(parts) + " })", self.deps_of(tags)))
        if bound:
            c.line("bind = {")
            c.indent()
            for k, expr, deps in bound:
                c.line(f"{lkey(k)} = {{ deps = {{ {', '.join(lstr(d) for d in deps)} }}, get = function(S: any, I: any): any return {expr} end }},")
            c.dedent()
            c.line("},")
        if refs:
            c.line("refs = { " + ", ".join(f"{lkey(k)} = {lstr(t)}" for k, t in refs) + " },")
        if (node["id"] in self.screen_ids and self.uses_localization and "RootLocalizationTable" not in direct
                and self.prop(cls, "RootLocalizationTable")):
            c.line("localize = true,")
        if node.get("styleLink"):
            c.line(f"link = {lstr(node['styleLink'])},")
        init_body = self.init_fn(node, inner.get("$suffix"))
        if init_body:
            c.line("init = function(instance: any, I: any)")
            c.indent()
            for ln in init_body:
                c.line(ln)
            c.dedent()
            c.line("end,")
        events = {}
        for ev, ids in (node.get("events") or {}).items():
            events[ev] = ([i for i in ids if isinstance(i, str)], [])
        for ev, anim_ids in self.event_anims.get(node["id"], {}).items():
            events.setdefault(ev, ([], []))[1].extend(anim_ids)
        if events:
            c.line("events = {")
            c.indent()
            for ev in sorted(events):
                if self.reg and not self.has_event(cls, ev):
                    raise ExportError(f"{where}: Event {cls}.{ev} existiert nicht (API Registry)")
                ids, anim_ids = events[ev]
                c.line(f"{ev} = function(ctx: any, I: any)")
                c.indent()
                c.line("local S, props, playAnimation = ctx.state, ctx.props, ctx.playAnimation")
                spawn = bool(ids) and self.needs_spawn(ids)
                if spawn:
                    c.line("task.spawn(function()")
                    c.indent()
                self.actions_code(c, ids, inner, f"{where}.events.{ev}")
                for aid in anim_ids:
                    c.line(f"playAnimation({lstr(aid)})")
                if spawn:
                    c.dedent()
                    c.line("end)")
                c.dedent()
                c.line("end,")
            c.dedent()
            c.line("},")
        children = node.get("children", [])
        if children:
            c.line("children = {")
            c.indent()
            for ch in children:
                self.gen_spec(c, ch, inner)
            c.dedent()
            c.line("},")
        c.dedent()
        c.line("},")

    # ---------------------------------------------------------- init.luau ohne React
    def gen_init(self, has_loc):
        text = super().gen_init(has_loc)
        pk = f"local Packages = {self.packages}\nlocal React = require(Packages.React)\nlocal ReactRoblox = require(Packages.ReactRoblox)\n"
        reps = [
            (pk, "local Mount = require(script.Mount)\n"),
            ("\tlocal root = ReactRoblox.createRoot(Instance.new(\"Folder\"))\n",
             "\tlocal root = Mount.mount(App, target, styles, localization)\n"),
            ("\t\tlocal appProps = table.clone(current)\n\t\tappProps.styles = styles\n\t\tappProps.localization = localization\n"
             "\t\troot:render(ReactRoblox.createPortal(React.createElement(App, appProps), target))\n",
             "\t\troot.set(current)\n"),
            ("\t\troot:unmount()\n", "\t\troot.unmount()\n"),
        ]
        for old, new in reps:
            if old not in text:
                raise ExportError(f"init.luau: Vorlage des React-Exports hat sich geaendert ({old.strip()[:40]})")
            text = text.replace(old, new, 1)
        return text

    def gen_mount(self):
        with open(MOUNT_FILE, encoding="utf-8") as f:
            return f.read().replace("\r\n", "\n")

    def export(self):
        files = super().export()
        files["Mount.luau"] = self.gen_mount()
        files["Manifest.luau"] = self.gen_manifest(sorted(files))
        return dict(sorted(files.items()))


def export_document(doc, registry=None, schema=None, **opts):
    """Wie export_react_luau.export_document, aber Ziel reines Luau. Komponenten werden eingesetzt und
    die StyleSheets der Design-Datei landen in Styles.luau (kein gemeinsames _Design-Modul noetig)."""
    doc_path = opts.get("doc_path")
    # Pruefung (Schema, Validator) wie beim React-Export
    x.export_document(doc, registry, schema, **{**opts, "runtime": opts.get("runtime", "embedded")})
    opts.pop("doc_path", None)
    unexpanded, _ = x.resolve_design(doc, doc_path, expand=False)
    resolved, _ = x.resolve_design(doc, doc_path, expand=True)
    resolved = json.loads(json.dumps(resolved))
    (resolved.get("extensions") or {}).pop("rui.design", None)
    ex = LuauExporter(resolved, registry, **opts)
    files = ex.export()
    # gleicher Vertrag wie der React-Export: Hash ueber dasselbe Dokument
    want = x.canonical_hash(unexpanded)
    if ex.doc_hash != want:
        ex.doc_hash = want
        files["Contract.luau"] = ex.gen_contract()
        files["Manifest.luau"] = ex.gen_manifest(sorted(files))
    return ex.module, dict(sorted(files.items())), ex.warnings


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("document")
    ap.add_argument("--out", default=None)
    ap.add_argument("--debug-ids", action="store_true")
    a = ap.parse_args(argv)
    doc = json.load(open(a.document, encoding="utf-8"))
    reg_path = os.path.join(ROOT, "api-registry", "ui-registry.json")
    registry = json.load(open(reg_path, encoding="utf-8")) if os.path.exists(reg_path) else None
    schema = json.load(open(os.path.join(ROOT, "schema", "roblox-ui-document.schema.json"), encoding="utf-8"))
    try:
        module, files, warns = export_document(doc, registry, schema, doc_path=a.document, debug_ids=a.debug_ids)
    except ExportError as e:
        print("FEHLER " + str(e))
        return 1
    out = os.path.join(a.out or os.path.join(ROOT, "out", "export-luau"), module)
    res = x.write_export(out, files)
    for w in warns:
        print("WARNUNG " + w)
    print(f"OK {out} ({len(files)} Dateien)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
