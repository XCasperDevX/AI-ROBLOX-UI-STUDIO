"""Erzeugt ref2ui/roblox_fonts.json: alle Schriften, die Roblox ohne eigenen Upload darstellen kann.

  python tools/build_roblox_fonts.py <roblox-fonts-ordner> [<marketplace.json>]

- Eingebaute Familien: aus den Familien-Dateien der Studio-Installation (content/fonts/families/*.json),
  je Schnitt Gewicht und Stil. Es werden nur Namen und Zahlen übernommen, keine Schriftdateien.
- Creator-Store-Familien (Font.fromId): Name und Asset-ID aus der Ankündigung "Fonts in Creator Marketplace"
  (DevForum, 2023); Schnitte aus den Metadaten von Google Fonts (github.com/google/fonts). Ob Roblox jeden
  dieser Schnitte führt, ist nicht einzeln geprüft ("faces_verified": false): fehlt einer, nimmt Roblox den
  nächsten.
- "css": gleich benannte Familie bei Google Fonts für die Browser-Vorschau; null = nur mit lokalen
  Roblox-Schriftdateien darstellbar (ROBLOX_FONTS_DIR oder Studio-Installation).
"""
import glob
import json
import os
import sys

# Google-Fonts-Name der eingebauten Familien (None = keine freie Web-Quelle mit gleichem Schriftbild)
CSS = {"AccanthisADFStd": None, "AmaticSC": "Amatic SC", "Arimo": "Arimo", "Balthazar": "Balthazar", "Bangers": "Bangers",
       "BuilderExtended": None, "BuilderMono": None, "BuilderSans": None, "ComicNeueAngular": None,
       "Creepster": "Creepster", "DenkOne": "Denk One", "Fondamento": "Fondamento", "FredokaOne": "Fredoka",
       "GrenzeGotisch": "Grenze Gotisch", "Guru": None, "HighwayGothic": None, "Inconsolata": "Inconsolata",
       "IndieFlower": "Indie Flower", "JosefinSans": "Josefin Sans", "Jura": "Jura", "Kalam": "Kalam",
       "LegacyArial": "Arimo", "LuckiestGuy": "Luckiest Guy", "Merriweather": "Merriweather", "Michroma": "Michroma",
       "Montserrat": "Montserrat", "Nunito": "Nunito", "Oswald": "Oswald", "PatrickHand": "Patrick Hand",
       "PermanentMarker": "Permanent Marker", "PressStart2P": "Press Start 2P", "Roboto": "Roboto",
       "RobotoCondensed": "Roboto Condensed", "RobotoMono": "Roboto Mono", "RomanAntique": None, "Sarpanch": "Sarpanch",
       "SourceSansPro": "Source Sans 3", "SpecialElite": "Special Elite", "TitilliumWeb": "Titillium Web",
       "Ubuntu": "Ubuntu", "Zekton": None}
# Vorschau-Ersatz, wenn die lokale Datei fehlt (Schriftbild ähnlich, nicht gleich)
SUBSTITUTE = {"ComicNeueAngular": "Comic Neue", "BuilderSans": "Montserrat", "BuilderExtended": "Montserrat",
              "BuilderMono": "Roboto Mono", "HighwayGothic": "Oswald", "Zekton": "Jura", "Guru": "Lora",
              "AccanthisADFStd": "Playfair Display", "RomanAntique": "Playfair Display"}
SUBSTITUTE_WEIGHT = {"Comic Neue": 700}  # Comic Neue Angular gibt es in Roblox nur fett
SKIP = {"LegacyArimo", "NotoSansCJKFallback"}


def _dump(data):
    """Eine Zeile je Familie (lesbare Diffs)."""
    L = ['{', ' "source": ' + json.dumps(data["source"]) + ',']
    for gi, grp in enumerate(("builtin", "market")):
        L.append(f' "{grp}": {{')
        items = list(data[grp].items())
        for i, (k, v) in enumerate(items):
            v = dict(v, faces=[list(x) for x in v["faces"]])
            L.append(f'  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}' + ("," if i < len(items) - 1 else ""))
        L.append(' }' + ("," if gi == 0 else ""))
    L.append('}')
    return "\n".join(L) + "\n"


def main(fonts_dir, market_file=None):
    here = os.path.dirname(os.path.abspath(__file__))
    out_p = os.path.join(here, "..", "ref2ui", "roblox_fonts.json")
    old = json.load(open(out_p, encoding="utf8")) if os.path.exists(out_p) else {}
    builtin = {}
    for f in sorted(glob.glob(os.path.join(fonts_dir, "families", "*.json"))):
        key = os.path.basename(f)[:-5]
        if key in SKIP:
            continue
        d = json.load(open(f, encoding="utf8"))
        builtin[key] = {"name": d["name"], "family": f"rbxasset://fonts/families/{key}.json", "css": CSS.get(key),
                        "faces": sorted({(int(fc["weight"]), fc["style"]) for fc in d["faces"]})}
        if key in SUBSTITUTE:
            builtin[key]["substitute"] = SUBSTITUTE[key]
    market = old.get("market", {})
    if market_file:
        for key, m in json.load(open(market_file, encoding="utf8")).items():
            market[key] = {"name": m["name"], "family": f"rbxassetid://{m['id']}", "css": m["name"],
                           "faces": sorted({(int(w), s) for w, s in m["faces"]}), "faces_verified": False}
    data = {"source": "tools/build_roblox_fonts.py", "builtin": builtin, "market": market}
    with open(out_p, "w", encoding="utf8", newline="\n") as f:
        f.write(_dump(data))
    # Browser-Seite: Familien-URI -> Web-Schrift und Schnitte (renderer/roblox-fonts.js)
    web = {}
    for grp in (builtin, market):
        for v in grp.values():
            e = {"css": v.get("css"), "faces": [list(x) for x in v["faces"]]}
            if v.get("substitute"):
                e["substitute"] = v["substitute"]
                if v["substitute"] in SUBSTITUTE_WEIGHT:
                    e["weight"] = SUBSTITUTE_WEIGHT[v["substitute"]]
            web[v["family"]] = e
    with open(os.path.join(here, "..", "renderer", "roblox-fonts.js"), "w", encoding="utf8", newline="\n") as f:
        f.write("// Erzeugt von tools/build_roblox_fonts.py, nicht von Hand ändern.\nwindow.RUI_ROBLOX_FONTS = "
                + json.dumps(web, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(len(builtin), "eingebaute,", len(market), "Creator-Store-Familien ->", os.path.normpath(out_p))


if __name__ == "__main__":
    main(*sys.argv[1:3])
