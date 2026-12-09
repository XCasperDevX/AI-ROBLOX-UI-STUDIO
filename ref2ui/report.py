"""Bericht als Markdown (deutsch), aus report.json."""
from __future__ import annotations

from . import config


def pct(v):
    return f"{v * 100:.1f} %" if v is not None else "–"


def write_markdown(r, path):
    st = r["stages"]
    sc = st["score"]
    L = []
    L.append(f"# Referenz-Nachbau: {r['image']}")
    L.append("")
    L.append(f"Gate: **{'bestanden' if r['gate']['passed'] else 'nicht bestanden'}** "
             f"(UI-Treue ≥ {pct(r['gate']['thresholds']['ui_fidelity'])}, Geometrie ≤ {r['gate']['thresholds']['geometry_px']} px). "
             f"Dauer {r['seconds']} s, {r['renders']} Renderings, ref2ui {r['version']}.")
    L.append("")
    L.append("## Treue je Bereich")
    L.append("Gleiche Pixel = Farbabstand dE < 8 (Lab). Messmodus: UI über Messhintergrund, Bild-Slots aus der Referenz.")
    L.append("")
    if sc.get("blur"):
        sh = sc.get("sharpness") or {}
        L.append(f"Die Vorlage ist unscharf (Kanten-Sigma {sh.get('ref')} px, gemessen an {sh.get('edges')} Flächen-Kanten). Gewertet wird das "
                 f"um {sc['blur']} px weichgezeichnete Rendering; die Zeile \"roh\" zeigt den Wert ohne diesen Angleich.")
        L.append("")
    L.append("| Bereich | gleiche Pixel | mittleres dE |")
    L.append("|---|---|---|")
    L.append(f"| **UI gewertet ({sc.get('ui_source', 'native (fit)')})** | {pct(sc['ui']['fidelity'])} | {sc['ui']['mean_de']} |")
    if sc.get("blur"):
        L.append(f"| UI roh (scharfes Rendering, ohne Schärfe-Angleich) | {pct(sc['ui_raw']['fidelity'])} | {sc['ui_raw']['mean_de']} |")
    if sc.get("ui_native") and sc.get("ui_source", "").startswith("export"):
        L.append(f"| UI rein nativ (ohne Bild-Stücke) | {pct(sc['ui_native']['fidelity'])} | {sc['ui_native']['mean_de']} |")
    for k, v in sorted(sc["areas"].items(), key=lambda kv: -kv[1]["pixels"]):
        L.append(f"| {k} | {pct(v['fidelity'])} | {v['mean_de']} |")
    L.append(f"| Bild-Slots (Export mit Ersatzbildern) | {pct((sc.get('slots_export') or {}).get('fidelity'))} | {(sc.get('slots_export') or {}).get('mean_de')} |")
    L.append(f"| Hintergrund (Export, Ersatzbild) | {pct((sc.get('background_export') or {}).get('fidelity'))} | {(sc.get('background_export') or {}).get('mean_de')} |")
    L.append(f"| Gesamtbild (Export) | {pct(sc['export_full']['fidelity'])} | {sc['export_full']['mean_de']} |")
    for k, name in (("text", "davon Texte"), ("fill", "davon Flächen ohne Text")):
        if sc.get(k):
            L.append(f"| {name} | {pct(sc[k]['fidelity'])} | {sc[k]['mean_de']} |")
    per = sc.get("perceptual") or {}
    if per.get("summary"):
        L.append("")
        L.append("## Was das Auge sieht (je Element-Art)")
        L.append("SSIM 1 = gleiche Struktur, dE = Farbabstand, Kanten = F1 der Kanten, Korn = Feinstruktur Nachbau/Original (1 = gleich).")
        L.append("")
        L.append("| Art | Anzahl | SSIM | dE | Kanten | Korn | Wert |")
        L.append("|---|---|---|---|---|---|---|")
        for k, v in per["summary"].items():
            L.append(f"| {k} | {v['count']} | {v['ssim']:.2f} | {v['de']:.1f} | {v['edge_f1']:.2f} | {v['grain']:.2f} | {v['score']:.2f} |")
        worst = sorted(per["nodes"].items(), key=lambda kv: kv[1]["score"])[:10]
        L.append("")
        L.append("Schwächste Elemente: " + ", ".join(f"{k} ({v['score']:.2f}{', zu glatt' if v['grain'] < 0.5 and v['grain_img'] < v['grain_ref'] else ''})" for k, v in worst))
    L.append("")
    L.append(f"Geometrie: Median {sc['geometry_px']} px, Mittel {sc['geometry_px_mean']} px (Tintenbox der Texte, Kanten der Flächen).")
    L.append("")
    fit = st["fit"]
    L.append("## Ablauf")
    L.append(f"- Vision: {st['vision']['nodes']} Bausteine, Quelle {st['vision']['source']}")
    if fit["font"].get("roles"):
        L.append("- Schrift (Font-Matching je Rolle): " + ", ".join(
            f"{r}: {config.font_label(f)}" for r, f in fit["font"]["roles"].items()))
    else:
        L.append(f"- Schrift (Font-Matching): {config.font_label(fit['font'])}; Kandidaten: " +
                 ", ".join(f"{config.font_label(c)} ({c['mean_de']})" for c in fit["font_candidates"][:5] if not c.get("role")))
    fmi = fit.get("font_match")
    if fmi:
        L.append(f"- Geprüfte Schriften: {fmi['faces']} Schnitte in {fmi['families']} Roblox-Familien (eingebaut und Creator Store), "
                 f"{fmi['renders']} Raster-Renderings. Mass: Formabstand der Glyphen, 0 = deckungsgleich.")
    li = st.get("lines")
    if li:
        L.append(f"- Linien-Analyse: {li['dark']} dunkle, {li['light']} helle Linien, {li['tiles']} Kacheln in {li['dir']}; "
                 f"in der Szene verwendet: {', '.join(li['used']) or 'keine'}")
    L.append(f"- Diff-Schleife: Fehler {fit['start']} → {fit['end']} in {len(fit['history'])} Runden")
    L.append(f"- Effekte: {st['effects']['count']} (gebackene Glows/Schatten)")
    hy = st.get("hybrid") or {}
    if hy.get("active"):
        L.append(f"- Hybrid: {len(hy['rasterized'])} von {hy['total']} Bausteinen als Bild-Stück (Schwelle {pct(hy['threshold'])}): " +
                 ", ".join(f"{i['id']} ({pct(i['native_fidelity'])})" for i in hy["rasterized"][:20]))
    else:
        L.append(f"- Hybrid: aus ({hy.get('reason', '–')})")
    L.append(f"- Bild-Slots: {st['slots']['count']}, Methoden {', '.join(st['slots']['methods'])}, eigene Grafik: {st['slots']['own_assets']}")
    L.append("")
    L.append("## Befunde (Prüfliste)")
    for c in st["critic"]:
        L.append(f"- [{c['severity']}/{c.get('category', 'component')}] {c['node'] or '–'}: {c['message']}")
    L.append("")
    L.append("![Vergleich: Referenz | Export / Messmodus | Heatmap](compare.png)")
    open(path, "w", encoding="utf8").write("\n".join(L) + "\n")
