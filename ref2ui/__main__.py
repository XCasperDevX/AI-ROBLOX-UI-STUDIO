"""CLI: python -m ref2ui <befehl>

  run <bild> [--out DIR] [--vision SZENE.json] [--own-assets] [--refresh-vision] [--rounds N]
      Der ganze feste Ablauf. Exit-Code 0 = Gate bestanden, 2 = Gate nicht bestanden.
  prompt <bild>
      Gibt die drei Vision-Prompts samt Schema aus (für Claude-Instanzen ohne API-Zugang).
  lines <bild> [--out DIR]
      Linien-Analyse vor dem Schreiben der Szene: Raster-Overlays (overview.png, Kacheln) und lines.json.
  components <bild> --vision SZENE.json --own-assets [--out DIR]
      Nur die Komponenten-Stufe (schnell): eigene Grafik in wiederverwendbare Komponenten und Texturen zerlegen,
      wieder zusammensetzen und messen. Ergebnis: components.json, components.png, assembled.png.
  component-sheets <lauf> [--icons]
      Bildauftrag: Komponenten-Texturen als Referenz-Blätter (1536x1024, Magenta) mit Prompt für eine Bild-KI.
  analyze <lauf> --scene S        Analyse als Bauanleitung: spec.json, SPEC.md, Annotationsbögen
  contact <lauf> [--out ORDNER]   Kontaktbögen mit allen Zwischenbildern (Übersicht, Bausteine, Masken)
  component-place <lauf> <bild.png> [--sheet N] [--accept 0.85]
      Geliefertes Blatt zerschneiden, einpassen, neu zusammensetzen und jede Textur gegen ihr Original messen.
  validate <szene.json>
      Prüft eine Szene gegen das Schema.
"""
import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m ref2ui")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("image")
    r.add_argument("--out")
    r.add_argument("--vision")
    r.add_argument("--own-assets", action="store_true", help="Grafik gehört der Person: Bild-Slots 1:1 ausschneiden")
    r.add_argument("--refresh-vision", action="store_true")
    r.add_argument("--rounds", type=int)
    r.add_argument("--thread", help="Name für den Live-Heartbeat der Web-App (Standard: RUI_THREAD bzw. Bildname)")
    p = sub.add_parser("prompt")
    p.add_argument("image")
    li = sub.add_parser("lines")
    li.add_argument("image")
    li.add_argument("--out")
    rf = sub.add_parser("refine", help="Mehrrunden-Korrektur der Szene auf einem fertigen Lauf")
    rf.add_argument("image")
    rf.add_argument("out")
    rf.add_argument("--rounds", type=int, default=3)
    rf.add_argument("--prompt", action="store_true", help="nur den Auftrag der nächsten Runde ausgeben (ohne API)")
    ins = sub.add_parser("inspect", help="Visueller Mess-Test für Elemente eines fertigen Laufs")
    ins.add_argument("run")
    ins.add_argument("--node", action="append", default=[])
    ins.add_argument("--box", action="append", default=[], help="x,y,w,h in Pixeln des normalisierten Bildes")
    ins.add_argument("--out")
    pr_ = sub.add_parser("prompts", help="Spritesheet-Referenz und Prompt aus den Messprofilen")
    pr_.add_argument("run")
    pr_.add_argument("--out")
    pr_.add_argument("--only", help="Komma-Liste von Slot-ids")
    pl = sub.add_parser("place", help="Geliefertes Spritesheet zerschneiden und exakt in die Slots einpassen")
    pl.add_argument("run")
    pl.add_argument("sheet")
    pl.add_argument("--layout")
    co = sub.add_parser("components", help="Eigene Grafik in Komponenten und Texturen zerlegen und messen")
    co.add_argument("image")
    co.add_argument("--vision", required=True)
    co.add_argument("--out")
    co.add_argument("--own-assets", action="store_true", help="Pflicht: die Grafik gehört der Person")
    cs = sub.add_parser("component-sheets", help="Bildauftrag aus den Komponenten-Texturen")
    cs.add_argument("run")
    cs.add_argument("--out")
    cs.add_argument("--icons", action="store_true", help="auch Icons auf eigene Blätter")
    cp = sub.add_parser("component-place", help="Geliefertes Komponenten-Blatt einbauen und messen")
    cp.add_argument("run")
    cp.add_argument("sheet_png")
    cp.add_argument("--sheet", type=int, default=1)
    cp.add_argument("--layout")
    cp.add_argument("--accept", type=float, default=None, help="Schwelle für die Übernahme (Standard 0.85)")
    an = sub.add_parser("analyze", help="Analyse als Bauanleitung: spec.json, SPEC.md, Annotationsbögen (keine Pixel der Vorlage)")
    an.add_argument("run")
    an.add_argument("--scene", required=True)
    an.add_argument("--out", default=None)
    sb = sub.add_parser("spec-build", help="Nachbau allein aus spec.json: UI-Dokument, Texturen per Code, Messung gegen die Vorlage")
    sb.add_argument("spec")
    sb.add_argument("--out", required=True)
    sb.add_argument("--name", default="SpecUI")
    sb.add_argument("--reference", default=None, help="Vorlage, nur zum Messen des fertigen Renderings")
    sb.add_argument("--no-render", action="store_true")
    sb.add_argument("--flat", action="store_true", help="nur die Balken als Komponenten, alles andere gewöhnliche Knoten")
    ct = sub.add_parser("contact", help="Kontaktbögen: alle Zwischenbilder eines Laufs beschriftet")
    ct.add_argument("run")
    ct.add_argument("--out")
    ct.add_argument("--prefix")
    v = sub.add_parser("validate")
    v.add_argument("scene")
    a = ap.parse_args(argv)
    if a.cmd == "analyze":
        from . import analyze
        res = analyze.analyze(a.run, a.scene, a.out)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if a.cmd == "spec-build":
        from . import spec_build
        res = spec_build.build(a.spec, a.out, a.name, render=not a.no_render, reference=a.reference, components=not a.flat)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if a.cmd == "contact":
        from . import contact
        print(json.dumps([str(p) for p in contact.run_sheets(a.run, a.out, a.prefix)], ensure_ascii=False))
        return 0
    if a.cmd == "component-sheets":
        from . import component_sheets
        print(json.dumps(component_sheets.sheets(a.run, a.out, ("panels", "icons") if a.icons else ("panels",)), ensure_ascii=False))
        return 0
    if a.cmd == "component-place":
        from . import component_sheets
        res = component_sheets.place(a.run, a.sheet_png, a.sheet, a.layout, a.accept or component_sheets.ACCEPT)
        print(json.dumps({k: res[k] for k in ("sheet", "accepted", "before", "after")}, ensure_ascii=False))
        return 0
    if a.cmd == "components":
        from . import components
        out = a.out or str(Path("ref2ui-out") / Path(a.image).stem)
        res = components.run_file(a.image, a.vision, out, a.own_assets)
        print(json.dumps({k: res.get(k) for k in ("active", "reason", "total", "rendered", "exact", "layers", "textures", "shared")}, ensure_ascii=False))
        return 0 if res.get("active") else 2
    if a.cmd == "run":
        from . import pipeline
        out = a.out or str(Path("ref2ui-out") / Path(a.image).stem)
        res = pipeline.run(a.image, out, a.vision, a.own_assets, a.refresh_vision, a.rounds, thread=a.thread)
        print(json.dumps({"out": res["out"], "gate": res["gate"], "ui_fidelity": res["stages"]["score"]["ui"]["fidelity"]}, ensure_ascii=False))
        return 0 if res["gate"]["passed"] else 2
    if a.cmd == "prompt":
        from PIL import Image
        from . import vision, config
        im = Image.open(a.image)
        w, h = im.size
        W = config.TARGET_WIDTH
        print(vision.prompt_bundle(W, int(round(h * W / w))))
        return 0
    if a.cmd == "lines":
        from PIL import Image
        from . import pipeline, lines
        from .imageops import to_float
        out = Path(a.out or str(Path("ref2ui-out") / Path(a.image).stem / "lines"))
        out.mkdir(parents=True, exist_ok=True)
        im, _ = pipeline.normalize(Path(a.image), out)
        found, data = lines.analyze(to_float(im), out)
        print(json.dumps({"out": str(out.resolve()), "overview": "overview.png", "tiles": [t["file"] for t in data["tiles"]],
                          "dark": sum(l["kind"] == "dark" for l in found), "light": sum(l["kind"] == "light" for l in found)},
                         ensure_ascii=False))
        return 0
    if a.cmd == "refine":
        from . import refine
        if a.prompt:
            text, imgs = refine.round_prompt(Path(a.out), 1)
            print("Bilder: " + ", ".join(str(p) for p in imgs) + "\n\n" + text)
            return 0
        res = refine.refine(a.image, a.out, a.rounds)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if a.cmd == "inspect":
        from . import inspect as insp
        print(insp.render(a.run, a.node, [b.split(",") for b in a.box], a.out))
        return 0
    if a.cmd == "prompts":
        from . import prompts
        print(json.dumps(prompts.write(a.run, a.out, a.only.split(",") if a.only else None), ensure_ascii=False))
        return 0
    if a.cmd == "place":
        from . import prompts
        print(json.dumps({"placed": prompts.place(a.run, a.sheet, a.layout)}, ensure_ascii=False))
        return 0
    if a.cmd == "validate":
        from . import vision
        vision.validate(json.loads(Path(a.scene).read_text(encoding="utf8")))
        print("ok")
        return 0


if __name__ == "__main__":
    sys.exit(main())
