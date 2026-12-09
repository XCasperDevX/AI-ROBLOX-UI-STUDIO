"""rui_critique (Ausbaustufe 13, Punkt 4): rechnet nach, was sich an einem Entwurf berechnen laesst.

  - verschiedene Schriftgroessen und Farben (sichtbare Elemente, Tokens aufgeloest)
  - Abweichungen vom Abstandsraster (Offsets von Position, Size, Padding nicht durch das Raster teilbar)
  - fast-aber-nicht-ganz buendige Kanten (Geschwister, deren Kanten 1 bis 3 px auseinanderliegen)
  - Dichte pro Geraet (Anteil bedeckter Flaeche, Elemente pro Megapixel)
  - Groesse der wichtigsten Aktion im Verhaeltnis zu den anderen Knoepfen

Was nur am Bild zu beurteilen ist, steht als feste Pruefliste in CHECKLIST (Punkt 5).
"""
import os
import statistics

import rui_core as core

GRID = 4
MAX_FONT_SIZES = 4
MAX_COLORS = 8
NEAR = (1, 3)
CHECKLIST = [
    "Hierarchie: Erkennt man in einer Sekunde, was die wichtigste Aktion ist?",
    "Lesbarkeit: Sind alle Texte auf dem Telefon ohne Zoomen lesbar?",
    "Gruppierung: Gehoert zusammen, was nahe beieinander liegt, und ist Fremdes getrennt?",
    "Stimmung: Passen Farben, Formen und Schrift zum Genre des Spiels?",
    "Ruhe: Gibt es Dekor, das nichts beitraegt und weg kann?",
    "Zustand: Sind leere, volle und extreme Daten sauber dargestellt (rui_matrix)?",
]
CHECKLIST_NOTE = ("Jeden Punkt am Bild pruefen und in einem Satz begruenden. Hoechstens drei Verbesserungsrunden, "
                  "danach mit offenen Punkten fertig melden.")
DEVICES = {"desktop": ([1920, 1080], "KeyboardAndMouse"), "phone": ([844, 390], "Touch")}
TEXT_CLASSES = ("TextLabel", "TextButton", "TextBox")
BUTTONS = ("TextButton", "ImageButton")


def _offsets(v):
    if isinstance(v, dict) and v.get("$type") in ("UDim2", "UDim"):
        val = v["value"]
        return [val[1], val[3]] if v["$type"] == "UDim2" else [val[1]]
    return []


def _visible(n, st):
    return st.get("Visible", True) is not False


def critique(path, grid=GRID):
    p = core.resolve(path)
    doc, errs = core.load_resolved(path)
    if errs:
        raise core.RuiError("Dokument laesst sich nicht aufloesen:\n  " + "\n  ".join(errs))
    v = core._validator()
    prof = v.default_profile()
    ctx = v.Ctx(doc, core._registry(), core._load_json(prof) if prof else None)
    v.semantic(ctx)
    if ctx.errors:
        raise core.RuiError("Erst die Fehler beheben (rui validate):\n  " + "\n  ".join(ctx.errors[:10]))
    rules, theme = ctx.rule_list, ctx.theme0
    findings = []

    def add(kind, msg, element=None):
        findings.append({"kind": kind, "element": element, "message": msg})

    # Schriftgroessen und Farben (Basiszustand, Standard-Theme)
    sizes, colors = {}, {}
    for n in ctx.nodes.values():
        st = v.styled(ctx, n, rules, theme)
        if not _visible(n, st):
            continue
        if n["className"] in TEXT_CLASSES:
            ts = st.get("TextSize", 14)
            if isinstance(ts, (int, float)) and not st.get("TextScaled"):
                sizes.setdefault(ts, []).append(n["id"])
            c = st.get("TextColor3")
            if isinstance(c, dict) and c.get("$type") == "Color3":
                colors.setdefault(c["value"].upper(), []).append(n["id"])
        for k in ("BackgroundColor3", "ImageColor3"):
            c = st.get(k)
            if k == "BackgroundColor3" and st.get("BackgroundTransparency", 0) == 1:
                continue
            if isinstance(c, dict) and c.get("$type") == "Color3":
                colors.setdefault(c["value"].upper(), []).append(n["id"])
    if len(sizes) > MAX_FONT_SIZES:
        add("fontSizes", f"{len(sizes)} verschiedene Schriftgroessen ({', '.join(str(s) for s in sorted(sizes))}); "
                         f"hoechstens {MAX_FONT_SIZES} wirken ruhig. Selten benutzte angleichen: "
                         + ", ".join(f"{s} px ({sizes[s][0]})" for s in sorted(sizes, key=lambda s: len(sizes[s]))[:3]))
    if len(colors) > MAX_COLORS:
        add("colors", f"{len(colors)} verschiedene Farben; hoechstens {MAX_COLORS} (ueber Tokens) wirken einheitlich")

    # Abstandsraster (die ersten 8 einzeln, Rest zusammengefasst)
    grid_hits = []
    for n in ctx.nodes.values():
        props = n.get("properties", {})
        for k in ("Position", "Size", "PaddingTop", "PaddingBottom", "PaddingLeft", "PaddingRight", "Padding", "CellPadding", "CellSize"):
            off = [o for o in _offsets(props.get(k)) if o and o % grid]
            if off:
                grid_hits.append((n["id"], f"{n['id']}.{k} mit {', '.join(str(o) for o in off)} px liegt nicht im {grid}-px-Raster"))
    for nid, msg in grid_hits[:8]:
        add("grid", msg, nid)
    if len(grid_hits) > 8:
        add("grid", f"... und {len(grid_hits) - 8} weitere Werte ausserhalb des {grid}-px-Rasters")

    # Kanten, Dichte, wichtigste Aktion pro Geraet
    devices = {}
    for dev, (size, inp) in DEVICES.items():
        vp = {"id": dev, "size": size, "input": inp, "topInset": 58}
        ctx.active_queries = set()
        lay = v.Layout(ctx, rules, theme, vp)
        for sg in ctx.screens:
            lay.screen(sg)
        ctx.active_queries = None
        rects = {n["id"]: (n, r) for n, r, _ in lay.rects}
        # fast buendig: Geschwister mit 1-3 px Abstand an derselben Kante
        reported = set()
        for pid in {ctx.parent.get(i, {}).get("id") if ctx.parent.get(i) else None for i in rects}:
            sib = [(n, r) for n, r in rects.values() if (ctx.parent.get(n["id"]) or {}).get("id") == pid
                   and n["className"] not in ("UIListLayout", "UIGridLayout", "UIPadding", "UICorner", "UIStroke")]
            if any(ch["className"] in ("UIListLayout", "UIGridLayout") for ch in (ctx.nodes.get(pid) or {}).get("children", [])):
                continue  # Layout richtet selbst aus
            for i in range(len(sib)):
                for j in range(i + 1, len(sib)):
                    (a, ra), (b, rb) = sib[i], sib[j]
                    for name, ea, eb in (("links", ra[0], rb[0]), ("oben", ra[1], rb[1]),
                                         ("rechts", ra[0] + ra[2], rb[0] + rb[2]), ("unten", ra[1] + ra[3], rb[1] + rb[3])):
                        d = abs(ea - eb)
                        key = tuple(sorted((a["id"], b["id"]))) + (name,)
                        if NEAR[0] <= d <= NEAR[1] and key not in reported:
                            reported.add(key)
                            add("nearAligned", f"{a['id']} und {b['id']}: Kante {name} um {d:.0f} px versetzt ({dev}); buendig setzen oder klar absetzen",
                                a["id"])
        W, H = size
        cell = 8
        covered = set()
        for n, r in rects.values():
            if n["className"] in ("Frame", "TextLabel", "TextButton", "ImageLabel", "ImageButton", "TextBox", "ScrollingFrame"):
                x0, y0 = max(0, int(r[0] // cell)), max(0, int(r[1] // cell))
                x1, y1 = min(W // cell, int((r[0] + r[2]) // cell)), min(H // cell, int((r[1] + r[3]) // cell))
                covered.update((x, y) for x in range(x0, x1) for y in range(y0, y1))
        area = len(covered) * cell * cell
        count = sum(1 for n, _ in rects.values() if n["className"] not in ("ScreenGui",))
        buttons = [(n, r[2] * r[3]) for n, r in rects.values() if n["className"] in BUTTONS and r[2] * r[3] > 0]
        primary = _primary(doc, ctx, [b for b, _ in buttons])
        ratio = None
        if primary and len(buttons) > 1:
            pa = next(a for b, a in buttons if b["id"] == primary)
            others = [a for b, a in buttons if b["id"] != primary]
            ratio = round(pa / statistics.median(others), 2)
            if ratio < 1.5:
                add("primaryAction", f"wichtigste Aktion {primary} ist auf {dev} nur {ratio}x so gross wie die anderen Knoepfe (Median); "
                                     "deutlich groesser oder auffaelliger machen", primary)
        devices[dev] = {"elements": count, "elementsPerMegapixel": round(count / (W * H / 1e6), 1),
                        "coverage": round(area / (W * H), 2), "primaryAction": primary, "primaryRatio": ratio}
    return {"path": core.rel(p), "fontSizes": sorted(sizes), "colors": sorted(colors), "devices": devices,
            "findings": findings, "checklist": CHECKLIST, "checklistNote": CHECKLIST_NOTE,
            "summary": f"{len(findings)} berechnete Hinweise; danach die Pruefliste am Bild durchgehen"}


def _primary(doc, ctx, buttons):
    """Wichtigste Aktion: brief.primaryAction, sonst role purchase, sonst Tag ButtonPrimary."""
    ids = {b["id"] for b in buttons}
    brief = doc.get("brief") or {}
    if brief.get("primaryAction") in ids:
        return brief["primaryAction"]
    for b in buttons:
        if b.get("role") in ("purchase", "randomPurchase"):
            return b["id"]
    for b in buttons:
        if any(isinstance(t, str) and "Primary" in t for t in b.get("tags", [])):
            return b["id"]
    return None
