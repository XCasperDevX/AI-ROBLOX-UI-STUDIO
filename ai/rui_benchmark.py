"""Vergleichssatz (Ausbaustufe 13, Punkt 6): misst, ob eine Aenderung an Tool oder Anleitung die Ergebnisse verbessert.

  tasks()                 die 20 festen Aufgaben (ai/benchmark/tasks.json)
  score(ordner, gegen)    misst die Dokumente <ordner>/<aufgabe>.json und schreibt <ordner>/report.md

Gemessen pro Aufgabe: Dokument vorhanden, gueltig (0 Fehler), Zahl der Warnungen, Kurzbrief vorhanden, erwartete Signale
deklariert, Werte aus rui_critique (Schriftgroessen, Farben, Hinweise) und die Bewertung eines Menschen
(<ordner>/scores.json: {"<aufgabe>": 1..5}). Ohne Bewertung misst der Satz nur Regeltreue, keine Schoenheit.
"""
import json
import os

import rui_core as core

TASKS = os.path.join(core.HERE, "benchmark", "tasks.json")


def tasks():
    return core._load_json(TASKS)


def _measure(path, task):
    row = {"id": task["id"], "exists": os.path.exists(path)}
    if not row["exists"]:
        return row
    v = core.validate(path)
    row.update(valid=bool(v["ok"]), errors=len(v["errors"]), warnings=len(v["warnings"]))
    doc = core._load_json(path)
    row["brief"] = "brief" in doc
    declared = set(doc.get("signals") or {})
    row["signals"] = all(s in declared for s in task.get("expectSignals", []))
    if v["ok"]:
        try:
            import rui_critique
            c = rui_critique.critique(path)
            n = lambda v: len(v) if isinstance(v, (list, dict)) else v  # noqa: E731
            row.update(fontSizes=n(c["fontSizes"]), colors=n(c["colors"]), findings=n(c["findings"]))
        except Exception as e:  # Critique braucht den Renderer; ohne Browser nur Regeltreue
            row["critique"] = str(e)[:80]
    return row


def _summary(rows, human):
    n = len(rows)
    built = [r for r in rows if r["exists"]]
    valid = [r for r in built if r.get("valid")]

    def avg(key, src):
        vals = [r[key] for r in src if isinstance(r.get(key), (int, float))]
        return round(sum(vals) / len(vals), 2) if vals else None
    return {"tasks": n, "built": len(built), "validRatio": round(len(valid) / n, 3) if n else 0,
            "avgWarnings": avg("warnings", built), "avgFontSizes": avg("fontSizes", valid), "avgColors": avg("colors", valid),
            "avgFindings": avg("findings", valid), "briefRatio": round(sum(1 for r in built if r.get("brief")) / n, 3) if n else 0,
            "signalsRatio": round(sum(1 for r in built if r.get("signals")) / n, 3) if n else 0,
            "avgHuman": round(sum(human.values()) / len(human), 2) if human else None, "humanRated": len(human)}


def _table(rows, human):
    head = "| Aufgabe | gebaut | gueltig | Warnungen | Brief | Signale | Schriftgr. | Farben | Hinweise | Mensch |\n|---|---|---|---|---|---|---|---|---|---|"
    lines = [head]
    for r in rows:
        yn = lambda k: ("ja" if r.get(k) else "nein") if r["exists"] else "–"  # noqa: E731
        lines.append(f"| {r['id']} | {'ja' if r['exists'] else 'nein'} | {yn('valid')} | {r.get('warnings', '–')} | {yn('brief')} | "
                     f"{yn('signals')} | {r.get('fontSizes', '–')} | {r.get('colors', '–')} | {r.get('findings', '–')} | {human.get(r['id'], '–')} |")
    return "\n".join(lines)


def score(folder, compare=None):
    base = core.resolve(folder)
    t = tasks()["tasks"]
    sp = os.path.join(base, "scores.json")
    human = {k: v for k, v in (core._load_json(sp) if os.path.exists(sp) else {}).items() if isinstance(v, (int, float))}
    rows = [_measure(os.path.join(base, f"{task['id']}.json"), task) for task in t]
    summary = _summary(rows, human)
    md = [f"# Vergleichssatz: {core.rel(base)}", "", _table(rows, human), "", "## Zusammenfassung", ""]
    md += [f"- {k}: {v}" for k, v in summary.items()]
    result = {"folder": core.rel(base), "summary": summary, "rows": rows}
    if compare:
        other = score(compare)["summary"]
        diff = {k: (round(summary[k] - other[k], 3) if isinstance(summary.get(k), (int, float)) and isinstance(other.get(k), (int, float)) else None)
                for k in summary}
        result["compare"] = {"folder": compare, "summary": other, "diff": diff}
        md += ["", f"## Vergleich mit {compare}", "", "| Wert | dieser | anderer | Differenz |", "|---|---|---|---|"]
        md += [f"| {k} | {summary[k]} | {other.get(k)} | {diff[k]} |" for k in summary]
    report = os.path.join(base, "report.md")
    core._write_atomic(report, "\n".join(md) + "\n")
    result["report"] = core.rel(report)
    return result
