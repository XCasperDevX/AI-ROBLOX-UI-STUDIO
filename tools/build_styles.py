"""Erzeugt die Stilrichtungen (Ausbaustufe 13, Punkt 1) als Design-Dateien: ai/styles/<stil>.design.json.

Alle Stile haben dieselben Token-Namen und dieselbe Bibliothek von Klassen (.Panel, .Card, .ButtonPrimary, ...).
Nur die Werte unterscheiden sich. Darum passt jede Genre-Vorlage (ai/templates/) zu jedem Stil.

    python tools/build_styles.py          schreibt alle Dateien neu
    python tools/build_styles.py --check  prueft nur, ob die Dateien aktuell sind (CI)
    python tools/build_styles.py --previews  Beispielbild je Stil (Shop-Vorlage) nach docs/images/styles/
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ai", "styles")
FAM = "rbxasset://fonts/families/{}.json"

# Farben: Rolle -> Hex. Formen: Radien, Konturen, Schriften. Alles eigene Werte, keine Vorlage eines Spiels.
STYLES = {
    "cartoon-simulator": {
        "description": "Bunt, rund, dicke dunkle Konturen. Fuer Simulatoren, Tycoons, Obby-Shops.",
        "imageStyle": "bright cartoon game icon, thick dark outline, soft shading, saturated colors, transparent background",
        "colors": {"Background": "#1E3A8A", "Surface": "#2B59C3", "SurfaceRaised": "#1D4ED8", "Primary": "#15803D",
                   "PrimaryHover": "#16A34A", "OnPrimary": "#FFFFFF", "Secondary": "#FACC15", "OnSecondary": "#1F2937",
                   "Accent": "#FDE047", "OnAccent": "#1F2937", "TextPrimary": "#FFFFFF", "TextMuted": "#DBEAFE",
                   "Outline": "#0F172A", "Success": "#22C55E", "Danger": "#EF4444", "Currency": "#FDE047", "Scrim": "#0B1020"},
        "fonts": {"FontDisplay": ("FredokaOne", "Regular"), "FontBody": ("Nunito", "Bold"), "FontNumber": ("LuckiestGuy", "Regular")},
        "radius": (12, 18, 26), "stroke": {"StrokePanel": 4, "StrokeCard": 3, "StrokeButton": 3, "TextOutline": 2.5},
    },
    "anime-rpg": {
        "description": "Elegant, violett und gold, feine Linien. Fuer Rollenspiele und Sammelspiele.",
        "imageStyle": "anime style game icon, cel shading, clean lineart, violet and gold palette, transparent background",
        "colors": {"Background": "#1A1033", "Surface": "#2A1B4D", "SurfaceRaised": "#3B2A66", "Primary": "#D4A537",
                   "PrimaryHover": "#E8C25A", "OnPrimary": "#1A1033", "Secondary": "#7C3AED", "OnSecondary": "#FFFFFF",
                   "Accent": "#F0ABFC", "OnAccent": "#1A1033", "TextPrimary": "#F5F3FF", "TextMuted": "#C4B5FD",
                   "Outline": "#D4A537", "Success": "#34D399", "Danger": "#F43F5E", "Currency": "#FCD34D", "Scrim": "#0A0614"},
        "fonts": {"FontDisplay": ("Montserrat", "ExtraBold"), "FontBody": ("Nunito", "SemiBold"), "FontNumber": ("Montserrat", "Bold")},
        "radius": (6, 10, 14), "stroke": {"StrokePanel": 2, "StrokeCard": 1.5, "StrokeButton": 0, "TextOutline": 0},
    },
    "scifi-clean": {
        "description": "Nuechtern, dunkel, cyanfarbene Akzente, kleine Radien. Fuer Science-Fiction und Weltraum.",
        "imageStyle": "clean sci-fi interface icon, flat vector, thin glowing cyan lines, dark background removed, transparent background",
        "colors": {"Background": "#05080D", "Surface": "#0D1520", "SurfaceRaised": "#15212F", "Primary": "#22D3EE",
                   "PrimaryHover": "#67E8F9", "OnPrimary": "#05080D", "Secondary": "#1E293B", "OnSecondary": "#E2E8F0",
                   "Accent": "#38BDF8", "OnAccent": "#05080D", "TextPrimary": "#E2E8F0", "TextMuted": "#94A3B8",
                   "Outline": "#1F3A4D", "Success": "#2DD4BF", "Danger": "#F87171", "Currency": "#67E8F9", "Scrim": "#000000"},
        "fonts": {"FontDisplay": ("TitilliumWeb", "Bold"), "FontBody": ("TitilliumWeb", "Regular"), "FontNumber": ("TitilliumWeb", "SemiBold")},
        "radius": (2, 4, 6), "stroke": {"StrokePanel": 1, "StrokeCard": 1, "StrokeButton": 0, "TextOutline": 0},
    },
    "horror": {
        "description": "Dunkel, rostrot, schmale Schrift, kaum Rundungen. Fuer Horror und Survival.",
        "imageStyle": "dark horror game icon, gritty texture, desaturated, rusty red highlights, transparent background",
        "colors": {"Background": "#0A0A0A", "Surface": "#161414", "SurfaceRaised": "#221D1C", "Primary": "#9F1D1D",
                   "PrimaryHover": "#B91C1C", "OnPrimary": "#F5E9E2", "Secondary": "#2E2826", "OnSecondary": "#D6CFC7",
                   "Accent": "#9A3412", "OnAccent": "#F5E9E2", "TextPrimary": "#E7E0DA", "TextMuted": "#A39A92",
                   "Outline": "#3A2F2C", "Success": "#4D7C0F", "Danger": "#DC2626", "Currency": "#D6B370", "Scrim": "#000000"},
        "fonts": {"FontDisplay": ("Oswald", "Bold"), "FontBody": ("SourceSansPro", "Regular"), "FontNumber": ("Oswald", "SemiBold")},
        "radius": (0, 2, 4), "stroke": {"StrokePanel": 1, "StrokeCard": 1, "StrokeButton": 1, "TextOutline": 0},
    },
    "fantasy-medieval": {
        "description": "Pergament, Holz und Gold, warme Farben. Fuer Fantasy und Mittelalter.",
        "imageStyle": "hand-painted fantasy game icon, warm lighting, parchment and gold, painterly, transparent background",
        "colors": {"Background": "#2B1D12", "Surface": "#4A3220", "SurfaceRaised": "#6B4A2E", "Primary": "#8B5A16",
                   "PrimaryHover": "#A0671A", "OnPrimary": "#FFF8E7", "Secondary": "#E9D8A6", "OnSecondary": "#3B2A1A",
                   "Accent": "#F6E05E", "OnAccent": "#3B2A1A", "TextPrimary": "#FFF8E7", "TextMuted": "#E9D8A6",
                   "Outline": "#1F140B", "Success": "#68A357", "Danger": "#C53030", "Currency": "#F6E05E", "Scrim": "#120C06"},
        "fonts": {"FontDisplay": ("Oswald", "SemiBold"), "FontBody": ("Ubuntu", "Medium"), "FontNumber": ("Oswald", "Bold")},
        "radius": (4, 8, 12), "stroke": {"StrokePanel": 3, "StrokeCard": 2, "StrokeButton": 2, "TextOutline": 1.5},
    },
    "minimal-competitive": {
        "description": "Klar, grau, ein oranger Akzent, viel Luft. Fuer Shooter, Rennen und kompetitive Spiele.",
        "imageStyle": "minimal flat game icon, single color glyph, high contrast, no texture, transparent background",
        "colors": {"Background": "#111214", "Surface": "#1B1C1F", "SurfaceRaised": "#26282C", "Primary": "#F97316",
                   "PrimaryHover": "#FB923C", "OnPrimary": "#111214", "Secondary": "#2F3237", "OnSecondary": "#F4F4F5",
                   "Accent": "#F97316", "OnAccent": "#111214", "TextPrimary": "#F4F4F5", "TextMuted": "#A1A1AA",
                   "Outline": "#2F3237", "Success": "#22C55E", "Danger": "#EF4444", "Currency": "#FACC15", "Scrim": "#000000"},
        "fonts": {"FontDisplay": ("Montserrat", "Bold"), "FontBody": ("Montserrat", "Medium"), "FontNumber": ("Montserrat", "SemiBold")},
        "radius": (4, 6, 8), "stroke": {"StrokePanel": 0, "StrokeCard": 0, "StrokeButton": 0, "TextOutline": 0},
    },
    "comic-action": {
        "description": "Gelb, rot und schwarz, Comic-Schrift, harte Kanten. Fuer Kampf- und Action-Spiele.",
        "imageStyle": "comic book style game icon, bold black ink outline, halftone shading, yellow and red, transparent background",
        "colors": {"Background": "#111111", "Surface": "#FFD60A", "SurfaceRaised": "#FFF1A8", "Primary": "#C1121F",
                   "PrimaryHover": "#D62828", "OnPrimary": "#FFFFFF", "Secondary": "#111111", "OnSecondary": "#FFD60A",
                   "Accent": "#C1121F", "OnAccent": "#FFFFFF", "TextPrimary": "#111111", "TextMuted": "#3D3D3D",
                   "Outline": "#111111", "Success": "#2A9D8F", "Danger": "#C1121F", "Currency": "#111111", "Scrim": "#000000"},
        "fonts": {"FontDisplay": ("Bangers", "Regular"), "FontBody": ("Ubuntu", "Bold"), "FontNumber": ("Bangers", "Regular")},
        "radius": (0, 4, 8), "stroke": {"StrokePanel": 4, "StrokeCard": 3, "StrokeButton": 3, "TextOutline": 0},
    },
}

SIZES = {"TextXL": 56, "TextL": 36, "TextM": 28, "TextS": 24}
SPACE = {"Space1": 4, "Space2": 8, "Space3": 12, "Space4": 16, "Space6": 24}


def c3(h):
    return {"$type": "Color3", "value": h}


def udim(px, scale=0):
    return {"$type": "UDim", "value": [scale, px]}


def enum(e, v):
    return {"$type": "Enum", "enum": e, "value": v}


def tok(n):
    return {"$token": n}


def rule(rid, sel, props=None, rules=None, priority=None):
    r = {"id": rid, "selector": sel}
    if priority is not None:
        r["priority"] = priority
    if props:
        r["properties"] = props
    if rules:
        r["rules"] = rules
    return r


def corner(rid, t):
    return rule(rid, "::UICorner", {"CornerRadius": tok(t)})


def stroke(rid, color, thick, border=True):
    p = {"Color": tok(color), "Thickness": tok(thick)}
    if border:
        p["ApplyStrokeMode"] = enum("ApplyStrokeMode", "Border")
    return rule(rid, "::UIStroke", p)


def library():
    """Klassen fuer alle Stile (Tags an den Knoten). Werte kommen aus Tokens und dem aktiven Theme."""
    text_base = {"BackgroundTransparency": 1, "BorderSizePixel": 0}
    return [
        rule("lib-panel", ".Panel", {"BackgroundColor3": tok("Surface"), "BackgroundTransparency": 0, "BorderSizePixel": 0},
             [corner("lib-panel-corner", "RadiusL"), stroke("lib-panel-stroke", "Outline", "StrokePanel"),
              rule("lib-panel-pad", "::UIPadding", {k: tok("Space6") for k in ("PaddingLeft", "PaddingRight", "PaddingTop", "PaddingBottom")})]),
        rule("lib-card", ".Card", {"BackgroundColor3": tok("SurfaceRaised"), "BackgroundTransparency": 0, "BorderSizePixel": 0},
             [corner("lib-card-corner", "RadiusM"), stroke("lib-card-stroke", "Outline", "StrokeCard"),
              rule("lib-card-pad", "::UIPadding", {k: tok("Space3") for k in ("PaddingLeft", "PaddingRight", "PaddingTop", "PaddingBottom")})]),
        rule("lib-card-btn", "TextButton.Card", {"AutoButtonColor": False, "Text": ""}),
        rule("lib-card-imgbtn", "ImageButton.Card", {"AutoButtonColor": False}),
        rule("lib-stack", ".Stack > UIListLayout", {"Padding": tok("Space3")}),
        rule("lib-safe", ".SafeArea::UIPadding", {k: tok("Space6") for k in ("PaddingLeft", "PaddingRight", "PaddingTop", "PaddingBottom")}),
        rule("lib-safe-tv", "@Gamepad >> .SafeArea::UIPadding", {"PaddingLeft": udim(0, 0.05), "PaddingRight": udim(0, 0.05),
                                                                  "PaddingTop": udim(0, 0.05), "PaddingBottom": udim(0, 0.05)}, priority=10),
        rule("lib-card-selected", ".Card.Selected", None, [rule("lib-card-selected-stroke", "::UIStroke",
             {"Color": tok("Accent"), "Thickness": 4}, priority=5)], priority=5),
        rule("lib-btn", ".ButtonPrimary", {"BackgroundColor3": tok("Primary"), "BackgroundTransparency": 0, "BorderSizePixel": 0,
                                           "TextColor3": tok("OnPrimary"), "FontFace": tok("FontDisplay"), "TextSize": tok("TextM"),
                                           "AutoButtonColor": False},
             [corner("lib-btn-corner", "RadiusM"), stroke("lib-btn-stroke", "Outline", "StrokeButton"),
              rule("lib-btn-hover", ":Hover", {"BackgroundColor3": tok("PrimaryHover")}),
              rule("lib-btn-press", ":Press::UIScale", {"Scale": 0.95})]),
        rule("lib-btn-danger", ".ButtonPrimary.Danger", {"BackgroundColor3": tok("Danger")}, priority=3),
        rule("lib-btn2", ".ButtonSecondary", {"BackgroundColor3": tok("Secondary"), "BackgroundTransparency": 0, "BorderSizePixel": 0,
                                              "TextColor3": tok("OnSecondary"), "FontFace": tok("FontDisplay"), "TextSize": tok("TextM"),
                                              "AutoButtonColor": False},
             [corner("lib-btn2-corner", "RadiusM"), stroke("lib-btn2-stroke", "Outline", "StrokeButton"),
              rule("lib-btn2-press", ":Press::UIScale", {"Scale": 0.95})]),
        rule("lib-icon-btn", ".IconButton", {**text_base, "TextColor3": tok("TextPrimary"), "FontFace": tok("FontDisplay"),
                                             "TextSize": tok("TextL"), "AutoButtonColor": False},
             [rule("lib-icon-btn-hover", ":Hover::UIScale", {"Scale": 1.08})]),
        rule("lib-title", ".Title", {**text_base, "TextColor3": tok("TextPrimary"), "FontFace": tok("FontDisplay"), "TextSize": tok("TextXL")},
             [rule("lib-title-outline", "::UIStroke", {"Color": tok("Outline"), "Thickness": tok("TextOutline")})]),
        rule("lib-heading", ".Heading", {**text_base, "TextColor3": tok("TextPrimary"), "FontFace": tok("FontDisplay"), "TextSize": tok("TextL")},
             [rule("lib-heading-outline", "::UIStroke", {"Color": tok("Outline"), "Thickness": tok("TextOutline")})]),
        rule("lib-body", ".Body", {**text_base, "TextColor3": tok("TextPrimary"), "FontFace": tok("FontBody"), "TextSize": tok("TextM"),
                                   "TextWrapped": True}),
        rule("lib-small", ".Small", {**text_base, "TextColor3": tok("TextMuted"), "FontFace": tok("FontBody"), "TextSize": tok("TextS")}),
        rule("lib-muted", ".Muted", {"TextColor3": tok("TextMuted")}, priority=2),
        rule("lib-number", ".Number", {**text_base, "TextColor3": tok("Currency"), "FontFace": tok("FontNumber"), "TextSize": tok("TextM")},
             [rule("lib-number-outline", "::UIStroke", {"Color": tok("Outline"), "Thickness": tok("TextOutline")})]),
        rule("lib-badge", ".Badge", {"BackgroundColor3": tok("Accent"), "BackgroundTransparency": 0, "BorderSizePixel": 0,
                                     "TextColor3": tok("OnAccent"), "FontFace": tok("FontDisplay"), "TextSize": tok("TextS")},
             [corner("lib-badge-corner", "RadiusPill")]),
        rule("lib-scrim", ".Scrim", {"BackgroundColor3": tok("Scrim"), "BackgroundTransparency": 0.35, "BorderSizePixel": 0}),
        rule("lib-track", ".Track", {"BackgroundColor3": tok("Background"), "BackgroundTransparency": 0, "BorderSizePixel": 0},
             [corner("lib-track-corner", "RadiusPill")]),
        rule("lib-fill", ".Fill", {"BackgroundColor3": tok("Accent"), "BackgroundTransparency": 0, "BorderSizePixel": 0},
             [corner("lib-fill-corner", "RadiusPill")]),
        rule("lib-divider", ".Divider", {"BackgroundColor3": tok("Outline"), "BackgroundTransparency": 0, "BorderSizePixel": 0}),
    ]


def design(name, spec):
    rs, rm, rl = spec["radius"]
    tokens = {f: {"$type": "Font", "family": FAM.format(fam), "weight": w} for f, (fam, w) in spec["fonts"].items()}
    tokens.update({k: v for k, v in SIZES.items()})
    tokens.update({k: udim(v) for k, v in SPACE.items()})
    tokens.update({"RadiusS": udim(rs), "RadiusM": udim(rm), "RadiusL": udim(rl), "RadiusPill": udim(0, 1)})
    tokens.update(spec["stroke"])
    theme = {k: c3(v) for k, v in spec["colors"].items()}
    return {
        "$schema": "../../schema/rui.design.schema.json",
        "designVersion": 1,
        "name": name,
        "description": spec["description"],
        "imageStyle": spec["imageStyle"],
        "stylesheets": [
            {"id": "tokens", "name": "Tokens", "role": "tokens", "tokens": tokens},
            {"id": "theme-main", "name": "ThemeMain", "role": "theme", "derives": [{"stylesheet": "tokens"}], "tokens": theme},
            {"id": "library", "name": "Library", "role": "library",
             "derives": [{"stylesheet": "tokens"}, {"activeTheme": True}], "rules": library()},
        ],
        "themes": {"default": "theme-main", "available": ["theme-main"]},
    }


def build():
    return {f"{n}.design.json": json.dumps(design(n, s), indent=2, ensure_ascii=False) + "\n" for n, s in STYLES.items()}


def previews():
    """Rendert die Shop-Vorlage in jedem Stil (1280 x 720) nach docs/images/styles/<stil>.png."""
    import shutil
    sys.path.insert(0, os.path.join(ROOT, "ai"))
    import rui_core as core
    tmp = os.path.join(ROOT, "out", "style-previews")
    shutil.rmtree(tmp, ignore_errors=True)
    dest = os.path.join(ROOT, "docs", "images", "styles")
    os.makedirs(dest, exist_ok=True)
    for name in STYLES:
        doc = core.new("Shop", "shop", os.path.join(tmp, f"{name}.json"), name)["path"]
        img = core.render(doc, ["1280x720"], out_dir=os.path.join(tmp, name))["images"][0]
        shutil.copyfile(os.path.join(ROOT, img["out"]), os.path.join(dest, f"{name}.png"))
        print("Vorschau", name)


def main(argv):
    if "--previews" in argv:
        previews()
        return 0
    files = build()
    stale = []
    os.makedirs(OUT, exist_ok=True)
    for f, text in files.items():
        p = os.path.join(OUT, f)
        old = open(p, encoding="utf-8").read() if os.path.exists(p) else None
        if old != text:
            stale.append(f)
            if "--check" not in argv:
                with open(p, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
    if "--check" in argv and stale:
        print("Veraltet (python tools/build_styles.py ausfuehren):", ", ".join(stale))
        return 1
    print(f"{len(files)} Stile, {len(stale)} {'veraltet' if '--check' in argv else 'geschrieben'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
