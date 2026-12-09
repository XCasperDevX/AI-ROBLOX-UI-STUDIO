"""Feste Stufen, Schwellen und Seeds der Referenz-Pipeline.

Alles, was das Ergebnis beeinflusst, steht hier im Code und nicht in einem Prompt.
Gleiche Eingabe (Bild + Szene) ergibt so immer dasselbe Dokument.
"""

VERSION = "0.6.0"

# Normalisierung: das Referenzbild wird auf diese Breite skaliert (Seitenverhältnis bleibt).
# 1920 ist die Design-Auflösung der bestehenden Beispiele und der Studio-Messungen.
TARGET_WIDTH = 1920

# Feste Stufen in dieser Reihenfolge. Die CLI und das MCP-Tool kennen keine andere.
STAGES = ("normalize", "vision", "lines", "measure", "build", "fit", "effects", "slots", "hybrid", "score", "critic", "report")

# Diff-Schleife
FIT_MAX_ROUNDS = 8           # Runden über alle Parameter
FIT_MIN_GAIN = 0.0005        # Abbruch, wenn eine Runde den Gesamtfehler um weniger verbessert
FIT_SEED = 7                 # Reihenfolge der Parameter (deterministisch gemischt)

# Fehlerfunktion: Farbabstand in CIE-Lab (Delta E 76), auf 0..1 normiert mit DE_CAP
DE_CAP = 40.0
DE_OK = 8.0                  # Pixel mit dE < 8 gelten als "gleich" (Video-Kompression im Referenzbild)

# Qualitäts-Gate: unter diesen Werten gibt das Tool das Ergebnis nur als "nicht bestanden" aus
GATE = {
    "ui_fidelity": 0.90,     # Anteil gleicher Pixel in den nativ gebauten UI-Bereichen
    "geometry_px": 2.0,      # mittlere Kantenabweichung der Boxen in px
}

# Hybrid (nur eigene Grafik): Bausteine unter dieser Treue im Export werden zum Bild-Stück
HYBRID_MIN = 0.90

# Glow/Unschärfe: ab diesem Radius wird ein gebackenes Sprite statt UIShadow benutzt,
# weil UIShadow-Unschärfe im Browser noch nicht gegen Studio kalibriert ist.
BAKE_GLOW_MIN_RADIUS = 6

# Bild-Slots
SLOT_KINDS = ("background", "figure", "portrait", "icon", "effect", "decor")

# Schriften: alle Familien, die Roblox ohne eigenen Upload darstellt (roblox_fonts.json, erzeugt von
# tools/build_roblox_fonts.py): eingebaute Familien mit jedem Schnitt und die Creator-Store-Familien (Font.fromId).
# Roblox-Enum FontWeight: 900 heisst "Heavy", nicht "Black".
WEIGHT_NAMES = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold",
                700: "Bold", 800: "ExtraBold", 900: "Heavy"}
WEIGHT_VALUES = {v: k for k, v in WEIGHT_NAMES.items()}
# Rollen (Szenen-Feld font_role): jede Rolle bekommt ihre eigene Schrift aus dem Font-Matching.
# Texte ohne Rolle teilen sich die Rolle "default".
FONT_ROLE_DEFAULT = "default"
# Frühere Namen aus Szenen (font_family, font_hints), die es als Familie nicht mehr gibt
FONT_ALIASES = {"GothamSSm": "Montserrat", "Gotham": "Montserrat", "SourceSans": "SourceSansPro", "Cartoon": "ComicNeueAngular",
                "Arial": "Arimo", "LegacyArial": "Arimo", "Fredoka": "FredokaOne", "Garamond": "Guru", "Bodoni": "AccanthisADFStd",
                "Antique": "RomanAntique", "Fantasy": "Balthazar", "SciFi": "Zekton", "Arcade": "PressStart2P",
                "Highway": "HighwayGothic", "Code": "Inconsolata"}
_TABLE = None


def font_table():
    """Familie (Schlüssel wie "Montserrat", "Poppins") -> {name, family (URI), css, faces [[gewicht, stil], ...]}."""
    global _TABLE
    if _TABLE is None:
        import json
        from pathlib import Path
        d = json.loads((Path(__file__).resolve().parent / "roblox_fonts.json").read_text(encoding="utf8"))
        _TABLE = {**{k: dict(v, source="builtin") for k, v in d["builtin"].items()},
                  **{k: dict(v, source="market") for k, v in d["market"].items()}}
    return _TABLE


def font_key(name):
    """Schlüssel der Tabelle zu einem Namen aus der Szene ("Luckiest Guy", "GothamSSm", "poppins") oder None."""
    t = font_table()
    if not name:
        return None
    n = FONT_ALIASES.get(name, name)
    if n in t:
        return n
    flat = "".join(ch for ch in n.lower() if ch.isalnum())
    return next((k for k in t if k.lower() == flat), None)


def local_font_dir():
    """Ordner mit Roblox-Schriften (families/*.json): ROBLOX_FONTS_DIR oder die Studio-Installation."""
    import os
    from pathlib import Path
    dirs = [os.environ["ROBLOX_FONTS_DIR"]] if os.environ.get("ROBLOX_FONTS_DIR") else []
    vers = Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "Versions"
    if os.environ.get("LOCALAPPDATA") and vers.exists():
        dirs += [str(v / "content" / "fonts") for v in sorted(vers.iterdir())]
    return next((d for d in dirs if (Path(d) / "families").exists()), None)


def font_candidates():
    """Familien, die sich hier darstellen lassen: mit Web-Quelle oder mit lokaler Roblox-Schriftdatei."""
    from pathlib import Path
    have = local_font_dir()
    out = []
    for k, v in font_table().items():
        if v.get("css") or (have and Path(have, "families", k + ".json").exists()):
            out.append(k)
    return out


def font_variants(fam):
    """Alle Schnitte einer Familie als {"family", "weight"[, "style": "Italic"]}."""
    out = []
    faces = font_table().get(fam, {}).get("faces", [[400, "normal"]])
    for w, st in sorted(faces, key=lambda f: (f[1] == "italic", f[0])):
        f = {"family": fam, "weight": WEIGHT_NAMES.get(int(w), "Regular")}
        if st == "italic":
            f["style"] = "Italic"
        out.append(f)
    return out


def font_label(f):
    return f"{f['family']} {f['weight']}" + (" Italic" if f.get("style") == "Italic" else "")
