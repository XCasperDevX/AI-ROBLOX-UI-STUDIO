"""Erzeugt die Genre-Vorlagen (Ausbaustufe 13, Punkt 2): ai/templates/<vorlage>.json.

Jede Vorlage bindet eine Stilrichtung aus ai/styles/ ein (imports) und benutzt nur deren Klassen
(.Panel, .Card, .ButtonPrimary, .Heading, ...). Mit `rui new <name> --template shop --style horror` wird der Stil
getauscht, das Layout bleibt. Die Vorlagen sind geprueft (0 Fehler mit jedem Stil, tests/test_templates.py).

    python tools/build_templates.py          schreibt alle Vorlagen neu
    python tools/build_templates.py --check  prueft nur (CI)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ai", "templates")
DEFAULT_STYLE = "cartoon-simulator"


def u2(a, b, c, d):
    return {"$type": "UDim2", "value": [a, b, c, d]}


def v2(a, b):
    return {"$type": "Vector2", "value": [a, b]}


def udim(s, o):
    return {"$type": "UDim", "value": [s, o]}


def enum(e, v):
    return {"$type": "Enum", "enum": e, "value": v}


def st(path, **kw):
    return {"$state": path, **kw}


def n(id, cls, name, tags=None, props=None, children=None, events=None, **extra):
    node = {"id": id, "className": cls, "name": name}
    if tags:
        node["tags"] = tags
    node.update(extra)
    if props:
        node["properties"] = props
    if events:
        node["events"] = events
    if children:
        node["children"] = children
    return node


def list_layout(id, direction="Vertical", h="Center", v=None):
    """Abstand kommt aus der Klasse .Stack am Elternknoten (Token Space3)."""
    p = {"FillDirection": enum("FillDirection", direction), "SortOrder": enum("SortOrder", "LayoutOrder"),
         "HorizontalAlignment": enum("HorizontalAlignment", h)}
    if v:
        p["VerticalAlignment"] = enum("VerticalAlignment", v)
    return n(id, "UIListLayout", "Layout", props=p)


def screen(id, name, open_var, children, display_order=1):
    props = {"ResetOnSpawn": False, "ZIndexBehavior": enum("ZIndexBehavior", "Sibling"),
             "ScreenInsets": enum("ScreenInsets", "CoreUISafeInsets"), "DisplayOrder": display_order}
    if open_var:
        props["Enabled"] = st(open_var)
    queries = [n(f"{id}-q-touch", "StyleQuery", "Touch", conditions={"PreferredInput": enum("PreferredInput", "Touch")}),
               n(f"{id}-q-gamepad", "StyleQuery", "Gamepad", conditions={"PreferredInput": enum("PreferredInput", "Gamepad")})]
    return n(id, "ScreenGui", name, props=props, children=queries + children, styleLink="design")


def scrim(open_var):
    return n("scrim-gui", "ScreenGui", "Backdrop", props={
        "ResetOnSpawn": False, "ScreenInsets": enum("ScreenInsets", "None"), "IgnoreGuiInset": True,
        "DisplayOrder": 0, "Enabled": st(open_var)},
        children=[n("scrim", "Frame", "Scrim", tags=["Scrim"], props={"Size": u2(1, 0, 1, 0)})], styleLink="design")


def touch_off(open_var):
    return {"GuiService": {"TouchControlsEnabled": st(open_var, map={"cases": [{"when": True, "value": False}], "default": True})}}


def base(name, description, brief, style=DEFAULT_STYLE, rules=None):
    return {
        "$schema": "../../schema/roblox-ui-document.schema.json",
        "schemaVersion": 2, "target": "roblox",
        "meta": {"name": name, "description": description, "generator": "swissui-studio/templates",
                 "defaultLocale": "de-ch", "designViewport": v2(1920, 1080)},
        "imports": [f"../styles/{style}.design.json"],
        "brief": brief,
        "stylesheets": [{"id": "design", "name": "Design", "role": "design",
                         "derives": [{"stylesheet": "tokens"}, {"activeTheme": True}, {"stylesheet": "library"}],
                         "rules": rules or []}],
    }


def panel_size_rules(prefix, sel, desktop, touch, max_size):
    return [
        {"id": f"{prefix}-size", "selector": sel, "properties": {"Size": u2(*desktop)}},
        {"id": f"{prefix}-touch", "selector": f"@Touch >> {sel}", "priority": 10, "properties": {"Size": u2(*touch)}},
    ]


def close_button(id="close-btn", actions=("close",)):
    return n(id, "TextButton", "CloseButton", tags=["IconButton"], props={
        "Text": "X", "Size": u2(0, 56, 0, 56), "Position": u2(1, -20, 0, 20), "AnchorPoint": v2(0.5, 0.5)},
        events={"Activated": list(actions)})


def bottom_button(id, name, text, actions, width=(1, 0)):
    """Hauptknopf unten im Panel, AnchorPoint in der Mitte (UIScale beim Druecken skaliert um die Mitte, W4)."""
    return n(id, "TextButton", name, tags=["ButtonPrimary"], props={
        "Text": text, "Size": u2(width[0], width[1], 0, 72), "Position": u2(0.5, 0, 1, -36), "AnchorPoint": v2(0.5, 0.5)},
        events={"Activated": list(actions)})


# ---------------------------------------------------------------- Vorlagen

def shop():
    d = base("ShopUI", "Genre-Vorlage Shop: Raster mit Angeboten, Guthaben, Kaufen-Knopf. Stil per imports tauschbar.",
             {"purpose": "Gegenstaende fuer Spielwaehrung kaufen", "primaryAction": "buy-btn", "inputs": ["coins", "items"],
              "signals": ["PurchaseRequested", "Closed"], "devices": ["desktop", "phone", "console"]},
             rules=panel_size_rules("shop", ".ShopPanel", (0.62, 0, 0.78, 0), (0.94, 0, 0.9, 0), None) + [
                 {"id": "shop-grid", "selector": ".OfferGrid > UIGridLayout", "properties": {
                     "CellSize": u2(0.333, -12, 0, 220), "CellPadding": u2(0, 16, 0, 16)}},
                 {"id": "shop-grid-pad", "selector": ".OfferGrid::UIPadding", "properties": {
                     k: {"$token": "Space1"} for k in ("PaddingLeft", "PaddingRight", "PaddingTop", "PaddingBottom")}},
                 {"id": "shop-grid-touch", "selector": "@Touch >> .OfferGrid > UIGridLayout", "priority": 10,
                  "properties": {"CellSize": u2(0.333, -12, 0, 150)}}])
    d["state"] = {"variables": {
        "shopOpen": {"type": "boolean", "default": True, "source": "local"},
        "selectedId": {"type": "string", "default": "", "source": "local", "mock": "o2"},
        "coins": {"type": "number", "default": 0, "source": "external", "mock": 1250},
        "items": {"type": "list", "source": "external", "itemShape": {"id": "string", "name": "string", "price": "number", "icon": "Content"},
                  "mock": [{"id": f"o{i}", "name": nm, "price": pr, "icon": ""} for i, (nm, pr) in
                           enumerate([("Speed Boots", 250), ("Jetpack", 1200), ("Coin Magnet", 600),
                                      ("Lucky Egg", 900), ("Shield", 450), ("Mega Pet", 2500)], 1)]}}}
    d["signals"] = {"PurchaseRequested": {"fields": {"itemId": "string"}}, "Closed": {}}
    d["actions"] = [
        {"id": "close", "kind": "setState", "variable": "shopOpen", "value": False},
        {"id": "report-close", "kind": "fireSignal", "signal": "Closed"},
        {"id": "select", "kind": "setState", "variable": "selectedId", "value": st("item.id")},
        {"id": "buy", "kind": "fireSignal", "signal": "PurchaseRequested", "payload": {"itemId": st("selectedId")}},
    ]
    d["services"] = touch_off("shopOpen")
    d["gamepad"] = {"start": "buy-btn"}
    d["effects"] = [{"effect": "pop", "target": "shop-panel", "trigger": "mount"}, {"effect": "press", "target": "buy-btn"}]
    card = n("offer-card", "ImageButton", "Offer", tags=["Card"], repeat={"$state": "items", "as": "item", "key": "id"},
             events={"Activated": ["select"]}, children=[
                 n("offer-icon", "ImageLabel", "Icon", props={"Image": st("item.icon"), "BackgroundTransparency": 1,
                                                             "Size": u2(0.6, 0, 0.5, 0), "Position": u2(0.5, 0, 0.06, 0), "AnchorPoint": v2(0.5, 0),
                                                             "ScaleType": enum("ScaleType", "Fit")}),
                 n("offer-name", "TextLabel", "Name", tags=["Body"], props={"Text": st("item.name"), "Size": u2(1, -16, 0, 32),
                                                                             "Position": u2(0, 8, 1, -72), "TextScaled": False}),
                 n("offer-price", "TextLabel", "Price", tags=["Number"], props={"Text": st("item.price", format="{value}"),
                                                                                 "Size": u2(1, -16, 0, 32), "Position": u2(0, 8, 1, -36)}),
             ])
    d["screens"] = [scrim("shopOpen"), screen("shop-gui", "ShopUI", "shopOpen", [
        n("shop-panel", "Frame", "Panel", tags=["Panel", "ShopPanel"], props={"Position": u2(0.5, 0, 0.5, 0), "AnchorPoint": v2(0.5, 0.5)},
          children=[
              n("shop-limit", "UISizeConstraint", "SizeLimit", props={"MaxSize": v2(1200, 820)}),
              n("shop-title", "TextLabel", "Title", tags=["Heading"], props={"Text": "Shop", "Size": u2(0.5, 0, 0, 48),
                                                                               "TextXAlignment": enum("TextXAlignment", "Left")}),
              n("shop-coins", "TextLabel", "Coins", tags=["Number"], props={"Text": st("coins", format="{value} Coins", countUp=0.6),
                                                                              "Size": u2(0.4, 0, 0, 48), "Position": u2(1, -72, 0, 0),
                                                                              "AnchorPoint": v2(1, 0), "TextXAlignment": enum("TextXAlignment", "Right")}),
              close_button(actions=("close", "report-close")),
              n("offer-scroller", "ScrollingFrame", "Offers", props={
                  "Position": u2(0, 0, 0, 64), "Size": u2(1, 0, 1, -152), "BackgroundTransparency": 1, "BorderSizePixel": 0,
                  "ScrollBarThickness": 6, "CanvasSize": u2(0, 0, 0, 0), "AutomaticCanvasSize": enum("AutomaticSize", "Y")},
                children=[n("offer-grid", "Frame", "Grid", tags=["OfferGrid"], props={
                    "Size": u2(1, -12, 0, 0), "AutomaticSize": enum("AutomaticSize", "Y"), "BackgroundTransparency": 1},
                    children=[n("offer-layout", "UIGridLayout", "UIGridLayout", props={"SortOrder": enum("SortOrder", "LayoutOrder")}), card])]),
              bottom_button("buy-btn", "BuyButton", "Kaufen", ["buy"]),
          ])])]
    return d


def hud():
    d = base("HUD", "Genre-Vorlage HUD: Waehrung, Leben, Quest-Fortschritt, Knoepfe fuer Shop und Inventar.",
             {"purpose": "Wichtige Werte waehrend des Spiels zeigen und Menues oeffnen", "primaryAction": "hud-shop",
              "inputs": ["coins", "gems", "health", "questProgress", "questText"], "signals": ["OpenShop", "OpenInventory"],
              "devices": ["desktop", "phone", "console"]},
             rules=[{"id": "hud-menu-size", "selector": ".HudMenu", "properties": {"Size": u2(0, 452, 0, 64)}},
                    {"id": "hud-menu-touch", "selector": "@Touch >> .HudMenu", "priority": 10, "properties": {"Size": u2(0, 352, 0, 56)}},
                    {"id": "hud-holder-size", "selector": ".MenuHolder", "properties": {"Size": u2(0, 220, 0, 64)}},
                    {"id": "hud-holder-touch", "selector": "@Touch >> .MenuHolder", "priority": 10, "properties": {"Size": u2(0, 170, 0, 56)}}])
    d["state"] = {"variables": {
        "coins": {"type": "number", "default": 0, "source": "external", "mock": 12450},
        "gems": {"type": "number", "default": 0, "source": "external", "mock": 38},
        "health": {"type": "number", "default": 1, "source": "external", "mock": 0.72},
        "questProgress": {"type": "number", "default": 0, "source": "external", "mock": 0.4},
        "questText": {"type": "string", "default": "", "source": "external", "mock": "Sammle 10 Kristalle"}}}
    d["signals"] = {"OpenShop": {}, "OpenInventory": {}}
    d["actions"] = [{"id": "open-shop", "kind": "fireSignal", "signal": "OpenShop"},
                    {"id": "open-inventory", "kind": "fireSignal", "signal": "OpenInventory"}]
    d["effects"] = [{"effect": "press", "target": "hud-shop"}, {"effect": "press", "target": "hud-inventory"}]

    def counter(id, label_bind, order):
        return n(id, "Frame", id.title(), tags=["Card"], props={"Size": u2(0, 220, 0, 60), "LayoutOrder": order}, children=[
            n(f"{id}-value", "TextLabel", "Value", tags=["Number"], props={"Text": label_bind, "Size": u2(1, 0, 1, 0),
                                                                              "TextXAlignment": enum("TextXAlignment", "Right")})])

    def menu_button(id, text, action, order, hint):
        # Halter-Frame fuer das Layout, Knopf mittig darin (UIScale skaliert um die Mitte, W4)
        return n(f"{id}-holder", "Frame", f"{text}Holder", tags=["MenuHolder"], props={"LayoutOrder": order, "BackgroundTransparency": 1},
                 children=[n(id, "TextButton", text, tags=["ButtonSecondary"], props={
                     "Text": text, "Size": u2(1, 0, 1, 0), "Position": u2(0.5, 0, 0.5, 0), "AnchorPoint": v2(0.5, 0.5)},
                 events={"Activated": [action]}, children=[
                     n(f"{id}-hint", "TextLabel", "KeyHint", tags=["Badge"], props={
                         "Text": {"$keyHint": {"keyboard": hint[1]}}, "Visible": {"$keyHint": {"keyboard": hint[1]}},
                         "Size": u2(0, 36, 0, 36), "Position": u2(0, -12, 0, -12)}),
                     n(f"{id}-pad-glyph", "ImageLabel", "PadGlyph", props={
                         "Image": {"$keyHint": {"gamepad": hint[0]}}, "Visible": {"$keyHint": {"gamepad": hint[0]}},
                         "BackgroundTransparency": 1, "Size": u2(0, 40, 0, 40), "Position": u2(0, -14, 0, -14)})])])

    d["screens"] = [screen("hud-gui", "HUD", None, [n("hud-safe", "Frame", "SafeArea", tags=["SafeArea"], props={
        "Size": u2(1, 0, 1, 0), "BackgroundTransparency": 1}, children=[
        n("hud-currency", "Frame", "Currency", tags=["Stack"], props={"Position": u2(1, 0, 0, 0), "AnchorPoint": v2(1, 0), "Size": u2(0, 220, 0, 132),
                                                    "BackgroundTransparency": 1}, children=[
            list_layout("hud-currency-layout", h="Right"),
            counter("coins", st("coins", format="{value}", countUp=0.6), 1),
            counter("gems", st("gems", format="{value}"), 2)]),
        n("hud-health", "Frame", "Health", tags=["Track"], props={"Position": u2(0, 0, 0, 0), "Size": u2(0, 320, 0, 28)}, children=[
            n("hud-health-fill", "Frame", "Fill", tags=["Fill"], props={"Size": u2(0.72, 0, 1, 0)})]),
        n("hud-quest", "Frame", "Quest", tags=["Card"], props={"Position": u2(0, 0, 0, 44), "Size": u2(0, 320, 0, 96)}, children=[
            n("hud-quest-text", "TextLabel", "Text", tags=["Body"], props={"Text": st("questText"), "Size": u2(1, 0, 0, 36),
                                                                             "TextXAlignment": enum("TextXAlignment", "Left")}),
            n("hud-quest-track", "Frame", "Track", tags=["Track"], props={"Position": u2(0, 0, 1, -16), "Size": u2(1, 0, 0, 16)}, children=[
                n("hud-quest-fill", "Frame", "Fill", tags=["Fill"], props={"Size": u2(0.4, 0, 1, 0)})])]),
        n("hud-menu", "Frame", "Menu", tags=["Stack", "HudMenu"], props={"Position": u2(1, 0, 0, 148), "AnchorPoint": v2(1, 0),
                                              "BackgroundTransparency": 1}, children=[
            list_layout("hud-menu-layout", direction="Horizontal", h="Right"),
            menu_button("hud-shop", "Shop", "open-shop", 1, ("ButtonY", "B")),
            menu_button("hud-inventory", "Inventar", "open-inventory", 2, ("ButtonX", "I"))]),
    ])])]
    return d


def daily_reward():
    days = [(i, f"{amt}", "") for i, amt in enumerate([100, 150, 200, 300, 400, 600, 1000], 1)]
    d = base("DailyRewardUI", "Genre-Vorlage taegliche Belohnung: sieben Tage, heutiger Tag hervorgehoben, Abholen-Knopf.",
             {"purpose": "Taegliche Belohnung zeigen und abholen lassen", "primaryAction": "claim-btn",
              "inputs": ["days", "streak"], "signals": ["ClaimRequested", "Closed"], "devices": ["desktop", "phone", "console"]},
             rules=panel_size_rules("daily", ".DailyPanel", (0.6, 0, 0.62, 0), (0.94, 0, 0.9, 0), None) + [
                 {"id": "daily-row", "selector": ".DayRow > UIGridLayout", "properties": {"CellSize": u2(0.1428, -12, 1, 0),
                                                                                          "CellPadding": u2(0, 12, 0, 0)}}])
    d["state"] = {"variables": {
        "dailyOpen": {"type": "boolean", "default": True, "source": "local"},
        "streak": {"type": "number", "default": 1, "source": "external", "mock": 3},
        "days": {"type": "list", "source": "external", "itemShape": {"id": "string", "label": "string", "amount": "string", "state": "string"},
                 "mock": [{"id": f"d{i}", "label": f"Tag {i}", "amount": a, "state": "claimed" if i < 3 else "today" if i == 3 else "locked"}
                          for i, a, _ in days]}}}
    d["signals"] = {"ClaimRequested": {}, "Closed": {}}
    d["actions"] = [{"id": "close", "kind": "setState", "variable": "dailyOpen", "value": False},
                    {"id": "report-close", "kind": "fireSignal", "signal": "Closed"},
                    {"id": "claim", "kind": "fireSignal", "signal": "ClaimRequested"}]
    d["services"] = touch_off("dailyOpen")
    d["gamepad"] = {"start": "claim-btn"}
    d["effects"] = [{"effect": "pop", "target": "daily-panel", "trigger": "mount"}, {"effect": "press", "target": "claim-btn"},
                    {"effect": "shine", "target": "claim-btn"}]
    day = n("day-card", "Frame", "Day", tags=["Card", st("day.state")], repeat={"$state": "days", "as": "day", "key": "id"}, children=[
        n("day-label", "TextLabel", "Label", tags=["Small"], props={"Text": st("day.label"), "Size": u2(1, 0, 0, 32), "Position": u2(0, 0, 0, 8)}),
        n("day-amount", "TextLabel", "Amount", tags=["Number"], props={"Text": st("day.amount"), "Size": u2(1, 0, 0, 40),
                                                                         "Position": u2(0, 0, 0.5, 0), "AnchorPoint": v2(0, 0.5)}),
        n("day-state", "TextLabel", "State", tags=["Small"], props={
            "Text": st("day.state", map={"cases": [{"when": "claimed", "value": "OK"}, {"when": "today", "value": "Heute"}], "default": ""}),
            "Size": u2(1, 0, 0, 32), "Position": u2(0, 0, 1, -40)})])
    d["stylesheets"][0]["rules"] += [
        {"id": "day-today", "selector": ".Card.today", "priority": 5, "rules": [
            {"id": "day-today-stroke", "selector": "::UIStroke", "priority": 5, "properties": {"Color": {"$token": "Accent"}, "Thickness": 4}}]},
        {"id": "day-claimed", "selector": ".Card.claimed", "priority": 5, "properties": {"BackgroundTransparency": 0.45}}]
    d["screens"] = [scrim("dailyOpen"), screen("daily-gui", "DailyRewardUI", "dailyOpen", [
        n("daily-panel", "Frame", "Panel", tags=["Panel", "DailyPanel"], props={"Position": u2(0.5, 0, 0.5, 0), "AnchorPoint": v2(0.5, 0.5)},
          children=[
              n("daily-limit", "UISizeConstraint", "SizeLimit", props={"MaxSize": v2(1200, 640)}),
              n("daily-title", "TextLabel", "Title", tags=["Heading"], props={"Text": "Taegliche Belohnung", "Size": u2(1, -72, 0, 48),
                                                                                "TextXAlignment": enum("TextXAlignment", "Left")}),
              n("daily-streak", "TextLabel", "Streak", tags=["Small"], props={"Text": st("streak", format="Serie: {value} Tage"),
                                                                                "Size": u2(1, 0, 0, 32), "Position": u2(0, 0, 0, 52),
                                                                                "TextXAlignment": enum("TextXAlignment", "Left")}),
              close_button(actions=("close", "report-close")),
              n("day-row", "Frame", "Days", tags=["DayRow"], props={"Position": u2(0, 0, 0, 100), "Size": u2(1, 0, 1, -196),
                                                                    "BackgroundTransparency": 1}, children=[
                  n("day-layout", "UIGridLayout", "UIGridLayout", props={"SortOrder": enum("SortOrder", "LayoutOrder")}), day]),
              bottom_button("claim-btn", "ClaimButton", "Abholen", ["claim"], width=(0, 320)),
          ])])]
    return d


def settings():
    rows = [("music", "Musik", True), ("sfx", "Soundeffekte", True), ("shadows", "Schatten", False), ("hints", "Tasten-Hinweise", True)]
    d = base("SettingsUI", "Genre-Vorlage Einstellungen: Schalter je Option, Speichern und Schliessen.",
             {"purpose": "Spieler-Einstellungen aendern", "primaryAction": "save-btn",
              "inputs": [k for k, _, _ in rows], "signals": ["SettingsSaved", "Closed"], "devices": ["desktop", "phone", "console"]},
             rules=panel_size_rules("settings", ".SettingsPanel", (0.42, 0, 0.7, 0), (0.9, 0, 0.9, 0), None) + [
                 {"id": "settings-toggle", "selector": ".Toggle", "properties": {"TextSize": {"$token": "TextM"}}}])
    d["state"] = {"variables": {"settingsOpen": {"type": "boolean", "default": True, "source": "local"},
                                **{k: {"type": "boolean", "default": v, "source": "external"} for k, _, v in rows}}}
    d["signals"] = {"SettingsSaved": {"fields": {k: "boolean" for k, _, _ in rows}}, "Closed": {}}
    d["actions"] = [{"id": "close", "kind": "setState", "variable": "settingsOpen", "value": False},
                    {"id": "report-close", "kind": "fireSignal", "signal": "Closed"},
                    {"id": "save", "kind": "fireSignal", "signal": "SettingsSaved", "payload": {k: st(k) for k, _, _ in rows}}]
    d["actions"] += [{"id": f"flip-{k}", "kind": "fireSignal", "signal": "SettingsSaved",
                      "payload": {kk: (st(kk, map={"cases": [{"when": True, "value": False}], "default": True}) if kk == k else st(kk))
                                  for kk, _, _ in rows}} for k, _, _ in rows]
    d["services"] = touch_off("settingsOpen")
    d["gamepad"] = {"start": "toggle-music"}
    d["effects"] = [{"effect": "pop", "target": "settings-panel", "trigger": "mount"}]

    def row(k, label, order):
        return n(f"row-{k}", "Frame", f"Row{k.title()}", tags=["Card"], props={"Size": u2(1, -12, 0, 80), "LayoutOrder": order}, children=[
            n(f"row-{k}-label", "TextLabel", "Label", tags=["Body"], props={"Text": label, "Size": u2(0.6, 0, 1, 0),
                                                                               "TextXAlignment": enum("TextXAlignment", "Left")}),
            n(f"toggle-{k}", "TextButton", "Toggle", tags=["Toggle", st(k, map={"cases": [{"when": True, "value": "ButtonPrimary"}], "default": "ButtonSecondary"})],
              props={"Text": st(k, map={"cases": [{"when": True, "value": "An"}], "default": "Aus"}),
                     "Size": u2(0, 120, 0, 52), "Position": u2(1, 0, 0.5, 0), "AnchorPoint": v2(1, 0.5)},
              events={"Activated": [f"flip-{k}"]})])

    d["screens"] = [scrim("settingsOpen"), screen("settings-gui", "SettingsUI", "settingsOpen", [
        n("settings-panel", "Frame", "Panel", tags=["Panel", "SettingsPanel"], props={"Position": u2(0.5, 0, 0.5, 0), "AnchorPoint": v2(0.5, 0.5)},
          children=[
              n("settings-limit", "UISizeConstraint", "SizeLimit", props={"MaxSize": v2(820, 760)}),
              n("settings-title", "TextLabel", "Title", tags=["Heading"], props={"Text": "Einstellungen", "Size": u2(1, -72, 0, 48),
                                                                                   "TextXAlignment": enum("TextXAlignment", "Left")}),
              close_button(actions=("close", "report-close")),
              n("settings-list", "ScrollingFrame", "List", props={
                  "Position": u2(0, 0, 0, 64), "Size": u2(1, 0, 1, -152), "BackgroundTransparency": 1, "BorderSizePixel": 0,
                  "ScrollBarThickness": 6, "CanvasSize": u2(0, 0, 0, 0), "AutomaticCanvasSize": enum("AutomaticSize", "Y")},
                tags=["Stack"], children=[list_layout("settings-layout")] + [row(k, label, i) for i, (k, label, _) in enumerate(rows, 1)]),
              bottom_button("save-btn", "SaveButton", "Fertig", ["save", "close", "report-close"]),
          ])])]
    return d


TEMPLATES = {"shop": shop, "hud": hud, "daily-reward": daily_reward, "settings": settings}


def build():
    return {f"{k}.json": json.dumps(fn(), indent=2, ensure_ascii=False) + "\n" for k, fn in TEMPLATES.items()}


def main(argv):
    files = build()
    stale = []
    for f, text in files.items():
        p = os.path.join(OUT, f)
        old = open(p, encoding="utf-8").read() if os.path.exists(p) else None
        if old != text:
            stale.append(f)
            if "--check" not in argv:
                with open(p, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
    if "--check" in argv and stale:
        print("Veraltet (python tools/build_templates.py ausfuehren):", ", ".join(stale))
        return 1
    print(f"{len(files)} Vorlagen, {len(stale)} {'veraltet' if '--check' in argv else 'geschrieben'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
