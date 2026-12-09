"""Mehrrunden-Korrektur der Szene (nach UI2Code^N, arxiv 2511.08195: Ziel, aktueller Stand und Rendering
zurück ans Modell; der Gewinn flacht nach etwa 3 Runden ab).

Je Runde sieht das Modell: Referenz, compare.png (Referenz/Export/Fit/Heatmap), die Szene und die
Befunde aus report.json. Es darf nur die Szene ändern (Boxen, Bausteine, Texte, Rollen, Hinweise),
nie Messwerte. Danach läuft die ganze Pipeline neu; eine Runde zählt nur, wenn die UI-Treue steigt
und das Gate hält. Sonst bleibt die bisher beste Szene.

Ohne API-Zugang: `python -m ref2ui refine <ausgabe> --prompt` gibt den Auftrag samt Bildpfaden aus;
eine Claude-Instanz schreibt die Szene und übergibt sie mit `run <bild> --vision <szene>`.
"""
from __future__ import annotations

import json
from pathlib import Path

MIN_GAIN = 0.001  # kleinerer Gewinn gilt als Plateau

PROMPT = (
    "Runde {r} der Szenen-Korrektur. Bild 1 ist die Referenz. Bild 2 zeigt oben links die Referenz, oben rechts"
    " den Export, unten links den Nachbau im Messmodus, unten rechts die Fehler-Heatmap (rot = stark abweichend)."
    " Aktuelle UI-Treue {fid:.2%}. Befunde (Kategorie in Klammern):\n{findings}\n\nKorrigiere NUR die Szene:"
    " fehlende oder überzählige Bausteine, Boxen, die die Heatmap als verschoben zeigt, falsche Texte, Schriftrollen,"
    " Linien-Kennungen. Keine Farben, Radien oder Grössen erfinden: die misst das Werkzeug. Gib die vollständige"
    " korrigierte Szene nach dem Schema aus.\n\nAktuelle Szene:\n{scene}"
)


def _quality(rep):
    """Gütemass der Schleife: UI-Treue (gleiche Pixel) plus halb so stark der Wahrnehmungs-Wert aller Elemente
    (SSIM, Farbe, Kanten, Korn). So zählt auch, was das Auge sieht, nicht nur exakte Pixel."""
    sc = rep["stages"]["score"]
    per = ((sc.get("perceptual") or {}).get("summary") or {}).get("alle", {}).get("score")
    return round(sc["ui"]["fidelity"] + (0.5 * per if per is not None else 0.0), 4)


def round_prompt(out: Path, r: int) -> tuple[str, list[Path]]:
    rep = json.loads((out / "report.json").read_text(encoding="utf8"))
    scene = json.loads((out / "work" / "scene.json").read_text(encoding="utf8"))
    crit = rep["stages"].get("critic") or []
    crit = crit if isinstance(crit, list) else crit.get("findings", [])
    lines = [f"- ({c.get('category', 'component')}) {c.get('node') or '–'}: {c['message']}" for c in crit[:40]]
    fid = rep["stages"]["score"]["ui"]["fidelity"]
    text = PROMPT.format(r=r, fid=fid, findings="\n".join(lines) or "- keine", scene=json.dumps(scene, ensure_ascii=False))
    return text, [out / "reference.png", out / "compare.png"]


def refine(image: str, out: str, rounds: int = 3, client=None, run=None, log=print) -> dict:
    """Führt bis zu `rounds` Korrektur-Runden aus. out muss einen fertigen Lauf enthalten.
    run(image, out_dir, scene_file) -> report-dict (Standard: pipeline.run)."""
    from . import vision
    if run is None:
        from . import pipeline
        run = lambda img, o, sf: pipeline.run(img, o, sf, log=log)  # noqa: E731
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    best_dir = Path(out)
    best = _quality(json.loads((best_dir / "report.json").read_text(encoding="utf8")))
    history = [{"round": 0, "dir": str(best_dir), "ui_fidelity": best}]
    for r in range(1, rounds + 1):
        text, imgs = round_prompt(best_dir, r)
        content = [vision._img_block(p.read_bytes()) for p in imgs] + [{"type": "text", "text": text}]
        from PIL import Image
        with Image.open(imgs[0]) as im:
            scene = vision._ask(client, [{"role": "user", "content": content}], im.convert("RGB"))
        scene = vision.validate(scene)
        nd = Path(f"{out}-r{r}")
        nd.mkdir(parents=True, exist_ok=True)
        sf = nd / "scene-in.json"
        sf.write_text(json.dumps(scene, indent=1, ensure_ascii=False), encoding="utf8")
        res = run(image, str(nd), str(sf))
        fid = _quality(res)
        ok = res["gate"]["passed"]
        history.append({"round": r, "dir": str(nd), "ui_fidelity": fid, "gate": ok})
        log(f"[refine] Runde {r}: UI-Treue {fid:.2%} (bisher bestes {best:.2%}){'' if ok else ', Gate nicht bestanden'}")
        if ok and fid > best:
            gain, best, best_dir = fid - best, fid, nd
            if gain < MIN_GAIN:
                log("[refine] Plateau erreicht")
                break
        else:
            break
    return {"best": str(best_dir), "ui_fidelity": best, "history": history}
