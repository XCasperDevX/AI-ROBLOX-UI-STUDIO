"""Stufe "vision": Szene aus dem Referenzbild in drei festen Durchgängen.

1. Grob-Layout: Störflächen (fremde Overlays), Gruppen, Hintergrund
2. Komponenten: jede Gruppe in Bausteine der Bibliothek zerlegen (panel, text, bar, divider, slot)
3. Details: exakte Texte, Ausrichtung, Stil-Hinweise, Bild-Slots mit Art und Schutzstatus

Die Ausgabe ist nur eine grobe Szene (Boxen auf ±10 px). Alle Zahlen, die das Aussehen bestimmen
(Kanten, Farben, Verläufe, Radien, Konturen, Schriftgrösse), misst danach measure.py im Bild.

Determinismus: Das Ergebnis wird unter dem SHA-256 des normalisierten Bildes gecacht
(ref2ui/cache/<hash>.scene.json). Ein zweiter Lauf mit demselben Bild liest den Cache und ruft
kein Modell auf. Temperatur lässt sich bei den aktuellen Modellen nicht mehr setzen; der Cache
ersetzt sie. Neu erzeugen nur mit --refresh-vision.

Modell-Aufruf: Claude-API (Python-SDK `anthropic`, Modell claude-opus-5-5, strukturierte Ausgabe).
Ohne API-Zugang gibt `python -m ref2ui prompt <bild>` die drei Prompts samt Schema aus; eine
Claude-Instanz (z. B. Claude Code mit dem Skill image-to-roblox-ui) füllt sie aus und legt das
Ergebnis mit `--vision <datei>` ein. Das Schema wird in beiden Fällen gleich geprüft.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path

from . import config

CACHE_DIR = Path(os.environ.get("REF2UI_CACHE_DIR") or Path(__file__).resolve().parent / "cache")
MODEL = "claude-opus-5-5"

NODE_KINDS = ["group", "panel", "text", "bar", "divider", "slot"]

BOX = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4,
       "description": "[x, y, w, h] in Pixeln des normalisierten Bildes"}

SCENE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["version", "image", "font_family", "ignore", "background", "nodes"],
    "properties": {
        "version": {"type": "integer", "const": 1},
        "image": {"type": "object", "additionalProperties": False, "required": ["width", "height"],
                  "properties": {"width": {"type": "integer"}, "height": {"type": "integer"}}},
        "font_family": {"type": "string", "description": "Vermutete Roblox-Schrift, z. B. FredokaOne"},
        "font_hints": {"type": "object", "additionalProperties": {"oneOf": [{"type": "string"}, {"type": "array", "minItems": 1, "items": {"type": "string"}}]},
                       "description": "Schriftfamilie je font_role, wenn eindeutig erkennbar (z. B. Serifen -> Merriweather). "
                                      "Das Font-Matching wählt dann nur noch Gewicht und Kursiv dieser Familie."},
        "ignore": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["box", "reason"],
            "properties": {"box": BOX, "reason": {"type": "string"}}}},
        "background": {"type": "object", "additionalProperties": False, "required": ["description", "protected"],
                       "properties": {"description": {"type": "string"}, "protected": {"type": "boolean"}}},
        "nodes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "kind", "box", "parent", "z"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-z][a-z0-9]*(-[a-z0-9]+)*$"},
                "kind": {"enum": NODE_KINDS},
                "box": BOX,
                "parent": {"type": ["string", "null"]},
                "z": {"type": "integer"},
                "text": {"type": "string"},
                "align": {"enum": ["left", "center", "right"]},
                "layout": {"enum": ["grid", "list-vertical", "list-horizontal", "free"]},
                "scale": {"type": "number", "description": "Element ist vergrössert dargestellt (Hover), Faktor"},
                "fade": {"enum": ["none", "right", "left", "down", "up"],
                         "description": "Fläche läuft in diese Richtung transparent aus"},
                "slot_kind": {"enum": list(config.SLOT_KINDS)},
                "protected": {"type": "boolean", "description": "Fremde Figur, Logo oder Marke: nie kopieren"},
                "description": {"type": "string"},
                "line": {"oneOf": [{"type": "string", "pattern": "^[dl][0-9]+$"},
                                   {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": "^[dl][0-9]+$"}}],
                         "description": "Kennung(en) aus der Linien-Analyse (d = dunkel, l = hell). Lage und Strichbreite"
                                        " kommen dann aus der Messung; die Box gibt nur die sichtbare Länge vor."},
                "bake_font": {"type": "string", "description": "Text als Bild backen (Schrift fehlt in Roblox): auto oder"
                                                              " Familie aus ref2ui/fonts, nur für Überschriften"},
                "component": {"type": "string", "pattern": "^[A-Z][A-Za-z0-9]*$",
                              "description": "Wiederverwendbare Komponente: Container, die mehrfach oder als eigener Baustein"
                                             " vorkommen (Karte, Knopf, Stat-Zeile, Pille). Gleiche Komponente = gleicher Name."},
                "variant": {"type": "string", "pattern": "^[a-z][a-z0-9-]*$",
                            "description": "Variante der Komponente (z. B. mythic, legendary, danger): gleiche Form, andere Farbe/Textur"},
                "clip": {"type": "boolean", "description": "Kinder werden an der Box abgeschnitten (Scroll-Bereich,"
                                                           " in Roblox ClipsDescendants): angeschnittene Karten voll angeben"},
                "veil": {"enum": ["down", "up"],
                         "description": "Nur slot_kind effect: halbdurchsichtiger Schleier über den Bausteinen darunter,"
                                        " dessen Deckung in diese Richtung zunimmt (Ausblendung am Rand einer Liste)"},
                "font_role": {"type": "string", "pattern": "^[a-z][a-z0-9-]*$",
                              "description": "Texte mit gleicher Schriftart teilen eine Rolle (z. B. title, label, tab)"},
            },
        }},
    },
}

PROMPTS = {
    "layout": (
        "Du analysierst den Screenshot einer Roblox-Game-UI ({w}x{h} px). Durchgang 1 von 3: Grob-Layout.\n"
        "- Markiere alles, was NICHT zur Spiel-UI gehört, als ignore (Browser-/Video-Overlays, Roblox-Topbar, Mauszeiger,"
        " Untertitel, Wasserzeichen).\n"
        "- Teile die Spiel-UI in Gruppen (kind=group): zusammengehörige Bereiche wie Detailspalte, Kopfzeile, Raster,"
        " Tooltip, Fusszeile. layout=grid/list-vertical/list-horizontal, wenn Kinder regelmässig angeordnet sind.\n"
        "- Beschreibe den Hintergrund in einem Satz; protected=true, wenn er urheberrechtlich geschützte Motive zeigt.\n"
        "- Boxen sind [x,y,w,h] in Pixeln dieses Bildes, auf etwa 10 px genau."
    ),
    "components": (
        "Durchgang 2 von 3: Komponenten. Zerlege jede Gruppe in Bausteine: panel (Fläche, Karte, Knopf-Hintergrund,"
        " Pille), text (eine Textzeile, gleiche Farbe/Schrift; verschiedenfarbige Teile = getrennte Texte), bar"
        " (Fortschrittsbalken: Box = Spur), divider (Linie), slot (gemaltes Bild: Figur, Porträt, Icon, Effekt). Ein Panel"
        " ist parent seiner Inhalte. Vergrösserte (Hover-)Elemente: box wie sichtbar, scale = Faktor. Panels, die in"
        " eine Richtung transparent auslaufen: fade. Liegt eine Linien-Analyse vor (python -m ref2ui lines <bild>:"
        " overview.png und Kacheln mit Raster, dunkle Linien rot d0…, helle blau l0…), lies die Kacheln und setze bei"
        " Linien, Trennstrichen, Rahmen- und Zierlinien line = Kennung(en) statt geschätzter Lage."
    ),
    "details": (
        "Durchgang 3 von 3: Details. Übernimm jeden Text exakt (Gross/Klein, Satzzeichen), setze align. Für jeden slot:"
        " slot_kind (background, figure, portrait, icon, effect, decor), description (Pose, Bildausschnitt, Farben, Stil)"
        " und protected=true für bekannte fremde Figuren, Logos und Marken. Gib die vermutete Roblox-Schrift in"
        " font_family an. Nutzt die UI mehrere Schriftarten (z. B. Serifen-Titel, kursive Reiter, schmale Zahlen), gib"
        " jedem Text eine font_role; Texte mit gleicher Schriftart teilen dieselbe Rolle. Ist die Familie einer"
        " Rolle eindeutig (z. B. Serifenschrift -> Merriweather, schmale Kursive -> RobotoCondensed), trage sie in"
        " font_hints ein. Gib die vollständige Szene nach dem Schema aus."
    ),
}


def image_hash(png_bytes: bytes) -> str:
    return hashlib.sha256(png_bytes).hexdigest()


def cache_path(h: str) -> Path:
    return CACHE_DIR / f"{h}.scene.json"


def validate(scene: dict) -> dict:
    import jsonschema
    jsonschema.validate(scene, SCENE_SCHEMA)
    ids = [n["id"] for n in scene["nodes"]]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise ValueError(f"Doppelte ids in der Szene: {sorted(dup)}")
    known = set(ids)
    for n in scene["nodes"]:
        if n["parent"] is not None and n["parent"] not in known:
            raise ValueError(f"{n['id']}: parent {n['parent']} fehlt")
        if n["kind"] == "slot" and "slot_kind" not in n:
            raise ValueError(f"{n['id']}: slot ohne slot_kind")
    return scene


def prompt_bundle(w: int, h: int) -> str:
    parts = [PROMPTS[k].format(w=w, h=h) for k in ("layout", "components", "details")]
    return "\n\n".join(parts) + "\n\nSchema:\n" + json.dumps(SCENE_SCHEMA, indent=1, ensure_ascii=False)


ZOOM_TOOL = {
    "name": "zoom",
    "description": ("Zeigt einen Ausschnitt des Referenzbildes vergrössert, mit Raster und Achsen in Original-Pixeln."
                    " Nutze es für Kanten, kleine Texte, Linien und Abstände, bevor du eine Box festlegst."),
    "strict": True,
    "input_schema": {"type": "object", "additionalProperties": False, "required": ["x", "y", "w", "h"],
                     "properties": {k: {"type": "integer", "description": d} for k, d in
                                    (("x", "links, Original-Pixel"), ("y", "oben, Original-Pixel"),
                                     ("w", "Breite in Pixeln"), ("h", "Höhe in Pixeln"))}},
}
MAX_ZOOMS = 12  # Zoom-Aufrufe je Durchgang

GRID_NOTE = ("Bild 1 ist die Referenz, Bild 2 dieselbe Referenz mit Raster (Mark-Grid): Achsen in Pixeln dieses Bildes,"
             " Zellen benannt Zeile+Spalte (z. B. B7 = y 100..200, x 700..800). Lies Koordinaten am Raster ab."
             " Mit dem Werkzeug zoom siehst du Ausschnitte vergrössert.")


def _img_block(png_bytes: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.standard_b64encode(png_bytes).decode()}}


def _ask(client, messages, im, max_zooms=MAX_ZOOMS) -> dict:
    """Ein Durchgang mit Zoom-Werkzeug: Schleife bis zur Endantwort, die nach SCENE_SCHEMA geprüft wird.
    tool_choice bleibt "auto" (erzwungene Werkzeugwahl ist mit adaptivem Denken nicht erlaubt)."""
    from . import vision_aids as va
    zooms = 0
    while True:
        resp = client.messages.create(
            model=MODEL, max_tokens=16000, tools=[ZOOM_TOOL],
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCENE_SCHEMA}},
            messages=messages)
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"Vision-Durchgang abgelehnt: {getattr(resp, 'stop_details', None)}")
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            text = next(b.text for b in resp.content if b.type == "text")
            return json.loads(text)
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            zooms += 1
            if b.name != "zoom" or zooms > max_zooms:
                results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                                "content": "Zoom-Limit erreicht: bitte jetzt die Szene ausgeben."})
                continue
            crop = va.zoom_crop(im, [b.input["x"], b.input["y"], b.input["w"], b.input["h"]])
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": [_img_block(va.png(crop)), {"type": "text", "text": f"Ausschnitt {b.input}"}]})
        messages.append({"role": "user", "content": results})


def run_api(png_bytes: bytes, w: int, h: int, regions: bool = True, client=None) -> dict:
    """Drei Durchgänge über die Claude-API (Layout, Komponenten, Details), jeder sieht das Bild und das Ergebnis
    des vorigen. Hilfen (vision_aids): Bild in der Grösse, die das Modell ohne Verkleinern sieht, Mark-Grid,
    Zoom-Werkzeug; mit regions=True werden Komponenten und Details je oberster Gruppe einzeln erfragt (DCGen)
    und mit Versatz zusammengeführt. Boxen werden am Ende auf Original-Pixel zurückgerechnet."""
    from PIL import Image
    from . import vision_aids as va
    if client is None:
        import anthropic  # pip install anthropic; Anmeldung: `ant auth login` oder ANTHROPIC_API_KEY
        client = anthropic.Anthropic()
    orig = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    im, f = va.fit_for_model(orig, MODEL)
    sw, sh = im.size
    base = [_img_block(va.png(im)), _img_block(va.png(va.mark_grid(im))), {"type": "text", "text": GRID_NOTE}]
    messages: list = [{"role": "user", "content": base + [{"type": "text", "text": PROMPTS["layout"].format(w=sw, h=sh)}]}]
    scene = _ask(client, messages, im)
    regs = va.regions(scene, sw, sh) if regions else []
    if len(regs) >= 2:
        for reg in regs:
            x, y, rw, rh = reg["box"]
            crop = im.crop((x, y, x + rw, y + rh))
            note = (f"Teilbereich '{reg['id']}' ({rw}x{rh} px, Versatz x={x}, y={y} im Gesamtbild). Gib die Szene NUR für"
                    f" diesen Ausschnitt aus, Boxen relativ zum Ausschnitt; die Gruppe '{reg['id']}' ist der Wurzelknoten.")
            msgs = [{"role": "user", "content": [_img_block(va.png(crop)), _img_block(va.png(va.mark_grid(crop, step=50))),
                                                 {"type": "text", "text": note + "\n\n" + PROMPTS["components"]}]}]
            part = _ask(client, msgs, crop)
            msgs.append({"role": "user", "content": [{"type": "text", "text": PROMPTS["details"]}]})
            part = _ask(client, msgs, crop)
            scene = va.merge_region(scene, part, reg)
        # Abschluss: Gesamtsicht prüft Lücken zwischen den Bereichen und Schriftrollen
        messages.append({"role": "user", "content": [{"type": "text", "text": (
            "Die Teilbereiche wurden einzeln zerlegt; hier die zusammengeführte Szene. Ergänze, was zwischen den"
            " Bereichen fehlt, vereinheitliche font_role und font_hints und gib die vollständige Szene aus.\n"
            + json.dumps(scene, ensure_ascii=False))}]})
        scene = _ask(client, messages, im)
    else:
        for key in ("components", "details"):
            messages.append({"role": "user", "content": [{"type": "text", "text": PROMPTS[key].format(w=sw, h=sh)}]})
            scene = _ask(client, messages, im)
    if f != 1.0:
        scene = va.scale_scene(scene, f, w, h)
    return validate(scene)


def load_scene(png_bytes: bytes, w: int, h: int, vision_file: str | None = None, refresh: bool = False) -> tuple[dict, str]:
    """Liefert (szene, quelle). Reihenfolge: --vision-Datei > Cache > API."""
    h_ = image_hash(png_bytes)
    cp = cache_path(h_)
    if vision_file:
        scene = validate(json.loads(Path(vision_file).read_text(encoding="utf8")))
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(scene, indent=1, ensure_ascii=False), encoding="utf8")
        return scene, f"Datei {vision_file} (in den Cache übernommen)"
    if cp.exists() and not refresh:
        return validate(json.loads(cp.read_text(encoding="utf8"))), f"Cache {cp.name}"
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or _has_ant_profile()):
        raise SystemExit(
            "Keine Szene im Cache und kein Claude-API-Zugang.\n"
            "Entweder `ant auth login` (oder ANTHROPIC_API_KEY setzen) und erneut starten,\n"
            "oder `python -m ref2ui prompt <bild>` ausfüllen lassen und mit --vision <datei> übergeben.")
    scene = run_api(png_bytes, w, h)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(scene, indent=1, ensure_ascii=False), encoding="utf8")
    return scene, f"Claude-API ({MODEL}), gecacht als {cp.name}"


def _has_ant_profile() -> bool:
    return (Path.home() / ".config" / "anthropic").exists()


def png_bytes_of(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=False)
    return buf.getvalue()
