#!/usr/bin/env python3
"""Befehlszeile fuer SwissUI-Studio, fuer KIs ohne MCP (und fuer Menschen).

Gleiche Funktionen wie der MCP-Server. Ausgabe als JSON (ausser guide).

  python ai/rui.py guide                                   Arbeitsablauf und Designregeln
  python ai/rui.py docs                                    Dokumente und Vorlagen
  python ai/rui.py new <Name> [--template blank|shop|hud|daily-reward|settings|<pfad>] [--style <stil>]   neues Dokument in documents/
  python ai/rui.py styles                                  Stilrichtungen (ai/styles/) fuer --style
  python ai/rui.py benchmark tasks | score <ordner> [--compare <ordner>]   Vergleichssatz: 20 feste Aufgaben, Tabelle
  python ai/rui.py validate <dok.json> [--policy [--into <Spielprojekt>]]                     pruefen (Exit-Code 1 bei Fehlern)
  python ai/rui.py patch <dok.json> '<ops-json>'           gezielte Aenderungen (siehe guide)
  python ai/rui.py render <dok.json> [--devices desktop,phone] [--theme theme-light] [--play] [--zones] [--press id] [--pseudo] [--text-scale 1.3] [--vision deuteranopia]
  python ai/rui.py assets status <dok.json> [--into <Spielprojekt>]       Bilder: Datei, Hash, Upload, Pruefstatus
  python ai/rui.py assets generate <dok.json> [--yes] [--only a,b] [--backend openai|local|manual] [--max-usd 2]
  python ai/rui.py assets upload <dok.json> --into <Spielprojekt>         Open Cloud, Sperrdatei rui.assets.lock.json
  python ai/rui.py assets moderation --into <Spielprojekt>                Pruefstatus bei Roblox aktualisieren
  python ai/rui.py assets slice <bild.png>                                9-Slice-Vorschlag (sliceCenter)
  python ai/rui.py design show <dok.json|spiel.design.json>                Tokens, Themes, StyleSheets der Design-Datei
  python ai/rui.py design gallery <dok.json|spiel.design.json>             jede Komponente x Variante x Theme als Bild
  python ai/rui.py flow check|export|map <Spielprojekt>                     Bildschirm-Fluss (ui.flow.json), Navigator erzeugen
  python ai/rui.py design extract <dok.json> [--design <pfad.design.json>] [--into <Spielprojekt>] [--out <neu.json>]
  python ai/rui.py critique <dok.json>     berechnete Design-Hinweise (Schriftgroessen, Farben, Raster, Kanten, Dichte) + Pruefliste
  python ai/rui.py matrix <dok.json> [--devices desktop,tablet,phone] [--themes a,b] [--locales normal,pseudo] [--scenarios leer,normal,extrem]
  python ai/rui.py diff <alt.json> [<neu.json>] [--devices desktop,phone] [--theme id]   ohne <neu>: Vergleich mit Git-Stand HEAD
  python ai/rui.py lookup <Klasse|Enum> [--filter Text]    Roblox API Registry
  python ai/rui.py export <dok.json> --format react-luau|luau|instances|rbxm|rbxmx [--out <ordner>]
  python ai/rui.py export <dok.json> --into <Spielprojekt> [--packages <Luau>] [--asset-map <json>] [--debug-ids] [--fail-on-contract-change] [--runtime embedded|package]
  python ai/rui.py project add <Spielprojekt> [--export-dir src/client/UI]   Spielprojekt einmal freigeben (legt rui.project.json an)
  python ai/rui.py project list | project remove <Spielprojekt>
  python ai/rui.py watch <Spielprojekt>                    Dokumente aus rui.project.json bei jeder Aenderung pruefen und exportieren
  python ai/rui.py binding <dok.json> --into <Spielprojekt>  Geruest fuer die Anbindung (Variablen, Signale), einmalig
  python ai/rui.py remove <Name> --into <Spielprojekt>     Export entfernen (erst Dateien, dann leerer Ordner)
  python ai/rui.py live <dok.json> --thread "<KI und Aufgabe>" [--focus id] [--note "..."]
  python ai/rui.py live --thread "<...>" --done
  python ai/rui.py studio status|import|push|measure|select|remove [<dok.json>] [--target id]   Roblox Studio ueber das Plugin
  python ai/rui.py refs status|fetch [--with thumbnails,logos] [--latest]   Referenz-Bibliothek roblox-ai (lokal, gitignored)
  python ai/rui.py refs search <Suchwoerter> [--collection ui-styles] [--kind image|game|post] [--limit 10]
  python ai/rui.py refs view <pfad> [<pfad> ...] | refs palette <pfad>    Stil-Vorbild ansehen (nur Referenz, nichts kopieren)
  python ai/rui.py refs bench [--only id,id] [--limit N] [--rounds N] [--api] | refs bench-list   ref2ui an echten Spiel-UIs messen
  python ai/rui.py sammlung einlesen [--quelle URL --urheber NAME --lizenz TEXT]   Downloads aus refs/sammlung/eingang/ einsortieren
  python ai/rui.py sammlung add <datei> --kategorie K [--quelle URL] [--urheber NAME] [--lizenz TEXT] [--tags a,b] [--titel T] [--nutzung referenz|frei]
  python ai/rui.py sammlung setze <id> [--quelle ...] [--urheber ...] [--lizenz ...] [--tags ...] [--nutzung ...]
  python ai/rui.py sammlung list [--kategorie K] [--tag T] [--suche S] [--offen]
  python ai/rui.py sammlung credits [--out <pfad.md>]     Urheber-Liste aus dem Manifest
  python ai/rui.py sammlung testbild <id>                 Pfad + ref2ui-Befehl
  python ai/rui.py sammlung pruefen                       nichts aus der Sammlung im Repo/Export?
  python ai/rui.py icons fetch|list|search <wort>|png <set>/<stil>/<name> [--size 256 --color #FFFFFF]   offene Icon-Sets (ISC/MIT/Apache)
  python ai/rui.py prompt                                  Komplett-Prompt zum Einfuegen in Chat-KIs ohne Dateizugriff
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rui_core as core  # noqa: E402
import rui_sammlung as sammlung  # noqa: E402

FLAGS = {"api", "debug-ids", "done", "fail-on-contract-change", "latest", "offen", "play", "policy", "pseudo", "yes", "zones"}


def parse(argv):
    pos, opt = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            k = a[2:]
            if k in FLAGS:
                opt[k] = True
            else:
                i += 1
                opt[k] = argv[i] if i < len(argv) else ""
        else:
            pos.append(a)
        i += 1
    return pos, opt


def prompt_pack():
    """Alles, was eine Chat-KI ohne Tools braucht, um ein gueltiges Dokument zu schreiben."""
    g = core.guide()["guide"]
    with open(os.path.join(core.TEMPLATES_DIR, "blank.json"), encoding="utf-8") as f:
        example = f.read()
    return "\n".join([
        "Du baust eine Roblox-UI fuer SwissUI-Studio. Antworte NUR mit einem einzigen JSON-Codeblock:",
        "einem vollstaendigen Roblox UI Document (schemaVersion 2). Keine Erklaerung ausserhalb des Blocks.",
        "Die Person speichert ihn als documents/<name>.json; die Web-App zeigt ihn sofort an, und",
        "`python ai/rui.py validate` meldet Fehler, die sie dir zurueckgibt. Dann korrigierst du das ganze Dokument.",
        "",
        g,
        "",
        "## Vollstaendiges, gueltiges Beispiel (als Ausgangspunkt nehmen)",
        "```json",
        example.strip(),
        "```",
    ])


def sammlung_cmd(pos, opt):
    sub = pos[0] if pos else "list"
    tags = opt["tags"].split(",") if opt.get("tags") else None
    if sub == "einlesen":
        return sammlung.einlesen(quelle=opt.get("quelle"), urheber=opt.get("urheber"), lizenz=opt.get("lizenz"))
    if sub == "add":
        return sammlung.add(pos[1], opt.get("kategorie"), quelle=opt.get("quelle"), urheber=opt.get("urheber"),
                            lizenz=opt.get("lizenz"), tags=tags, titel=opt.get("titel"),
                            nutzung=opt.get("nutzung", "referenz"))
    if sub == "setze":
        return sammlung.setze(pos[1], quelle=opt.get("quelle"), urheber=opt.get("urheber"), lizenz=opt.get("lizenz"),
                              tags=tags, titel=opt.get("titel"), nutzung=opt.get("nutzung"),
                              kategorie=None)
    if sub == "list":
        return sammlung.liste(kategorie=opt.get("kategorie"), tag=opt.get("tag"), suche=opt.get("suche"),
                              nur_offen=bool(opt.get("offen")))
    if sub == "credits":
        return sammlung.credits(out=opt.get("out"))
    if sub == "testbild":
        return sammlung.testbild(pos[1])
    if sub == "pruefen":
        return sammlung.pruefen()
    raise sammlung.SammlungError("sammlung einlesen|add|setze|list|credits|testbild|pruefen")


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, (pos, opt) = argv[0], parse(argv[1:])
    try:
        if cmd == "guide":
            print(core.guide()["guide"])
            return 0
        if cmd == "prompt":
            print(prompt_pack())
            return 0
        if cmd == "docs":
            r = core.documents()
        elif cmd == "read":
            r = core.read(pos[0])
        elif cmd == "new":
            r = core.new(pos[0], opt.get("template", "blank"), opt.get("path"), opt.get("style"))
        elif cmd == "styles":
            r = {"styles": core.styles()}
        elif cmd == "benchmark":
            import rui_benchmark
            sub = pos[0] if pos else "tasks"
            if sub == "tasks":
                r = rui_benchmark.tasks()
            elif sub == "score":
                r = rui_benchmark.score(pos[1], opt.get("compare"))
            else:
                print("benchmark: tasks, score <ordner> [--compare <ordner>]", file=sys.stderr)
                return 2
        elif cmd == "write":
            src = pos[1] if len(pos) > 1 else "-"
            text = sys.stdin.read() if src == "-" else open(src, encoding="utf-8").read()
            r = core.write(pos[0], text)
        elif cmd == "validate":
            r = core.validate(pos[0], bool(opt.get("policy")), opt.get("into"))
        elif cmd == "patch":
            r = core.patch(pos[0], json.loads(pos[1] if len(pos) > 1 else sys.stdin.read()))
        elif cmd == "render":
            r = core.render(pos[0], opt.get("devices"), opt.get("theme"), opt.get("play", False),
                            opt.get("zones", False), opt.get("press"), None, opt.get("pseudo", False),
                            opt.get("text-scale"), opt.get("vision"))
        elif cmd == "assets":
            import rui_assets
            sub = pos[0] if pos else "status"
            only = opt.get("only").split(",") if opt.get("only") else None
            if sub == "status":
                r = rui_assets.status(pos[1], opt.get("into"))
            elif sub == "generate":
                r = rui_assets.generate(pos[1], bool(opt.get("yes")), only, opt.get("backend"), opt.get("max-usd"))
            elif sub == "upload":
                if not opt.get("into"):
                    print("--into <Spielprojekt> fehlt (die Sperrdatei liegt im Spielprojekt)", file=sys.stderr)
                    return 2
                r = rui_assets.upload(pos[1], opt["into"])
            elif sub == "moderation":
                r = rui_assets.refresh_moderation(opt.get("into") or pos[1])
            elif sub == "slice":
                r = {"sliceCenter": rui_assets.suggest_slice(core.resolve(pos[1]))}
            else:
                print(f"assets status|generate|upload|moderation|slice\n{__doc__}", file=sys.stderr)
                return 2
        elif cmd == "critique":
            import rui_critique
            r = rui_critique.critique(pos[0])
        elif cmd == "resolved":
            # Dokument mit eingebundener Design-Datei und eingesetzten Komponenten (fuer Web-App und Werkzeuge)
            p = os.path.realpath(pos[0])
            doc, errs = core._design().resolve(core._load_json(p), p)
            r = {"ok": not errs, "errors": errs, "document": doc}
        elif cmd == "design":
            import rui_design
            sub = pos[0] if pos else ""
            if sub == "show" and len(pos) > 1:
                r = rui_design.show(pos[1])
            elif sub == "gallery" and len(pos) > 1:
                r = rui_design.gallery(pos[1])
            elif sub == "extract" and len(pos) > 1:
                r = rui_design.extract(pos[1], opt.get("design"), opt.get("into"), opt.get("out"), opt.get("name"))
            else:
                print(f"design show|gallery|extract <dok.json>\n{__doc__}", file=sys.stderr)
                return 2
        elif cmd == "flow":
            import rui_flow
            sub = pos[0] if pos else ""
            if sub in ("check", "export", "map") and len(pos) > 1:
                r = {"check": rui_flow.check, "export": rui_flow.export, "map": rui_flow.flow_map}[sub](pos[1])
            else:
                print(f"flow check|export|map <Spielprojekt>\n{__doc__}", file=sys.stderr)
                return 2
        elif cmd == "matrix":
            import rui_visual
            r = rui_visual.matrix(pos[0], opt.get("devices"), opt.get("themes"), opt.get("locales"), opt.get("scenarios"))
        elif cmd == "diff":
            import rui_visual
            r = rui_visual.diff(pos[0], pos[1] if len(pos) > 1 else None, opt.get("devices"), opt.get("theme"))
        elif cmd == "lookup":
            r = core.lookup(pos[0], opt.get("filter"))
        elif cmd == "export":
            r = core.export(pos[0], opt.get("format"), opt.get("out"), into=opt.get("into"),
                            packages=opt.get("packages"), asset_map=opt.get("asset-map"),
                            debug_ids=True if opt.get("debug-ids") else None,
                            fail_on_contract_change=bool(opt.get("fail-on-contract-change")),
                            runtime=opt.get("runtime"))
        elif cmd == "studio":
            r = core.studio(pos[0], pos[1] if len(pos) > 1 else None, opt.get("target"))
        elif cmd == "project":
            sub = pos[0] if pos else "list"
            if sub == "add":
                r = core.project_add(pos[1], opt.get("export-dir"))
            elif sub == "remove":
                r = core.project_remove(pos[1])
            elif sub == "list":
                r = core.project_list()
            else:
                print(f"project add|list|remove\n{__doc__}", file=sys.stderr)
                return 2
        elif cmd == "watch":
            core.watch(pos[0], float(opt.get("interval", 1.0)))
            return 0
        elif cmd == "binding":
            if not opt.get("into"):
                print("--into <Spielprojekt> fehlt", file=sys.stderr)
                return 2
            r = core.binding(pos[0], opt["into"])
        elif cmd == "remove":
            if not opt.get("into"):
                print("--into <Spielprojekt> fehlt", file=sys.stderr)
                return 2
            r = core.remove(pos[0], opt["into"])
        elif cmd == "refs":
            import rui_refs
            sub = pos[0] if pos else "status"
            try:
                if sub == "status":
                    r = rui_refs.status()
                elif sub == "fetch":
                    r = rui_refs.fetch([c for c in (opt.get("with") or "").split(",") if c], opt.get("latest", False))
                elif sub == "search":
                    r = rui_refs.search(" ".join(pos[1:]), opt.get("collection"), opt.get("kind"),
                                        int(opt.get("limit", 10)), int(opt.get("offset", 0)))
                elif sub == "view":
                    r = rui_refs.view(pos[1:])
                elif sub == "palette":
                    r = rui_refs.palette(pos[1])
                elif sub == "bench-list":
                    r = rui_refs.bench_list()
                elif sub == "bench":
                    r = rui_refs.bench([i for i in (opt.get("only") or "").split(",") if i] or None, opt.get("limit"),
                                       opt.get("rounds"), opt.get("api", False))
                    print(open(os.path.join(core.ROOT, r["summary"]), encoding="utf-8").read())
                    return 0
                else:
                    print("refs: status, fetch, search, view, palette, bench, bench-list", file=sys.stderr)
                    return 2
            except rui_refs.RefsError as e:
                raise core.RuiError(str(e))
        elif cmd == "icons":
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "tools"))
            import open_icons
            return open_icons.main(argv[1:])
        elif cmd == "sammlung":
            r = sammlung_cmd(pos, opt)
        elif cmd == "live":
            r = core.live(opt.get("thread"), pos[0] if pos else None, opt.get("focus"), opt.get("note"), opt.get("done", False))
        else:
            print(f"Unbekannter Befehl '{cmd}'.\n{__doc__}", file=sys.stderr)
            return 2
    except (core.RuiError, sammlung.SammlungError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False, indent=1))
        return 1
    except IndexError:
        print(f"Argument fehlt.\n{__doc__}", file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 1 if isinstance(r, dict) and r.get("ok") is False else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
