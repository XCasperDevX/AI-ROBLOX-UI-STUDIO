"""Telefon-Layout für die Settings-Vorlage (nach jedem Neuaufbau aus ref2ui anwenden).

    python templates/settings-fantasy/tools/phone_layout.py templates/settings-fantasy/settings-fantasy.json

StyleQuery "Phone" (Bildschirm bis 1000x500, Telefon quer): Bühne auf 0.75, Kopf, Fusszeile, Seitenknöpfe und
offene Auswahllisten ausgeblendet, Reiter oben, Inhalt als ScrollingFrame darunter, Schliessen-Knopf rechts.
Feste Werte liegen in Grundregeln (priority 0), damit die Telefon-Regeln sie überschreiben dürfen (Prüfung V8).
"""
import json
import sys

p = sys.argv[1]
d = json.load(open(p, encoding="utf8"))
kids = d["root"]["children"]
if any(k.get("id") == "stage-q-phone" for k in kids):
    sys.exit("Telefon-Layout ist schon drin")
stage = next(x for x in kids if x.get("id") == "stage")
byid = {c["id"]: c for c in stage["children"]}
cont = byid["content"]
cont["className"] = "ScrollingFrame"
pr = cont["properties"]
pr["CanvasSize"] = {"$type": "UDim2", "value": [0, 0, 0, pr["Size"]["value"][3]]}
pr["ScrollBarThickness"] = 0
pr["ScrollingDirection"] = {"$type": "Enum", "enum": "ScrollingDirection", "value": "Y"}
pr["ScrollBarImageColor3"] = {"$type": "Color3", "value": "#C9A46A"}
pr["ElasticBehavior"] = {"$type": "Enum", "enum": "ElasticBehavior", "value": "Never"}
kids.insert(kids.index(stage), {"id": "stage-q-phone", "className": "StyleQuery", "name": "Phone",
                                "conditions": {"MaxSize": {"$type": "Vector2", "value": [1000, 500]}}})
ss = d["stylesheets"][0]
base = []
for nid, nm, keys in (("tabs", "Tabs", ["Position"]), ("content", "Content", ["Position", "Size", "ScrollBarThickness"]),
                      ("btn-close", "BtnClose", ["Position"])):
    base.append({"id": f"stage-r-base-{nid}", "selector": "#" + nm, "priority": 0,
                 "properties": {k: byid[nid]["properties"].pop(k) for k in keys}})
U = lambda x, y: {"$type": "UDim2", "value": [0, x, 0, y]}  # noqa: E731
rules = [("#StageScale", {"Scale": 0.75}), ("#Tabs", {"Position": U(397, 283)}),
         ("#Content", {"Position": U(397, 379), "Size": U(1052, 424), "ScrollBarThickness": 6}),
         ("#BtnClose", {"Position": U(1455, 283)})]
hide = [c["name"] for c in stage["children"] if c["id"] in ("header", "footer", "btn-back", "btn-next")
        or c["id"].endswith("-options") or c["id"].startswith("fx-")]
rules += [("#" + nm, {"Visible": False}) for nm in hide]
ss["rules"] = base + ss["rules"] + [{"id": f"stage-r-phone-{i}", "selector": "@Phone >> " + sel, "priority": 30, "properties": pr_}
                                    for i, (sel, pr_) in enumerate(rules)]
json.dump(d, open(p, "w", encoding="utf8"), indent=1, ensure_ascii=False)
print("Telefon-Layout eingefügt, ausgeblendet:", ", ".join(hide))
