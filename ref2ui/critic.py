"""Stufe "critic": feste Prüfliste auf Messwerten und Score (kein freies Urteil, deterministisch).

Ein frei formulierender Visual-Critic (Modell) ist optional und ändert nichts am Dokument; er kann
nur Befunde ergänzen. Die Prüfliste hier entscheidet, was als Problem gilt.
"""
from __future__ import annotations

import re

from . import config

_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def review(scene, meas, params, score, effects, manifest, lines=None):
    f = []

    def add(sev, node, msg, cat=None):
        # Fehlerart nach der VisRefiner-Einteilung: color, layout, alignment, component, image, text
        f.append({"severity": sev, "node": node, "message": msg, "category": cat or "component"})


    for k, v in (score.get("areas") or {}).items():
        if v["fidelity"] < config.GATE["ui_fidelity"]:
            add("warn", k, f"Bereich {k}: nur {v['fidelity']:.0%} gleiche Pixel (mittleres dE {v['mean_de']})", "color")
    for k in ("text", "fill"):
        v = score.get(k)
        if v and v["fidelity"] < config.GATE["ui_fidelity"]:
            add("info", None, f"{'Texte' if k == 'text' else 'Flächen'} gesamt: {v['fidelity']:.0%} gleiche Pixel"
                              + (" (Kantenglättung und fremde Schrift begrenzen Texte)" if k == "text" else ""),
                "text" if k == "text" else "color")
    for n in scene["nodes"]:
        m = meas.get(n["id"], {})
        if n["kind"] == "text" and not m.get("ink"):
            add("error", n["id"], "Text im Bild nicht gefunden (Box der Szene falsch?)", "layout")
        if n["kind"] == "panel" and params[n["id"]].get("T", 0) >= 0.95:
            add("info", n["id"], "Fläche fast unsichtbar (Transparenz >= 0.95), evtl. überflüssig")
        if n["kind"] == "slot" and n.get("protected"):
            add("info", n["id"], "Geschützte Figur/Marke: Ersatzbild, nie Ausschnitt; eigenes Motiv nötig", "image")
        if n["kind"] == "text" and _EMOJI.search(n.get("text") or ""):
            add("warn", n["id"], "Emoji im Text: wirkt KI-typisch; im Original ein Icon? Dann als slot icon beschreiben", "image")
    font = (score.get("font") or {})
    if score["geometry_px"] > config.GATE["geometry_px"]:
        add("warn", None, cat="alignment", msg=f"Geometrie im Median {score['geometry_px']} px daneben (Gate {config.GATE['geometry_px']} px)")
    for e in effects:
        s = e["summary"]
        add("info", s["node"], f"{s['kind']} gebacken (Sigma {s['sigma']} px, Alpha {s['alpha']})")
    gen = [m for m in manifest if m["method"].startswith("placeholder")]
    if gen:
        add("todo", None, f"{len(gen)} Bild-Slots mit Platzhalter: mit eigenem Bild oder Generator füllen (assets/slots.json)."
                          " Platzhalter-Grafik ist das deutlichste Zeichen einer KI-UI", "image")
    if lines:
        for r in lines.get("missing") or []:
            add("error", None, cat="layout", msg=f"Linie {r} gibt es in der Linien-Analyse nicht (Kennung in der Szene prüfen)")
        for u in (lines.get("uncovered") or [])[:12]:
            add("info", u["id"], f"Gerade {'dunkle' if u['kind'] == 'dark' else 'helle'} Linie ohne Baustein, "
                                 f"Box {u['box']}, {u['length']:.0f} px, Farbe {u['color']}: fehlt ein divider (line: \"{u['id']}\")?", "component")
    return f
