---
name: roblox-ui
description: Roblox-UI (Menü, Shop, Inventar, HUD, Popup) mit AI Roblox UI Studio bauen, ändern, prüfen, als Bild ansehen oder nach Roblox exportieren. Nutzen, sobald die Person ein Roblox-Interface will oder ein Bild nachbauen lässt.
---

# Roblox-UI bauen

1. `rui_guide` aufrufen (ohne MCP: `python ai/rui.py guide`) und die Anleitung ganz lesen. Sie ist verbindlich.
2. `rui_documents`: Gibt es schon ein passendes Dokument? Sonst `rui_new` mit einem sprechenden Namen. Als Vorlage `blank` oder ein Beispiel aus `schema/examples/`, wenn es inhaltlich passt.
3. Vor dem Bauen kurz festlegen und der Person in einem Satz sagen: Genre/Stimmung, Farbpalette (eine Akzentfarbe), Schriften, welche Bildschirme wichtig sind.
4. Bauen mit `rui_patch` (gezielt per id) oder `rui_write` (ganzes Dokument). Die Antwort enthält die Prüfung: alle Fehler beheben, Warnungen möglichst auch.
5. `rui_render` mit `devices: ["desktop", "phone"]`, bei zwei Themes zusätzlich `theme` für das zweite. Bilder wirklich ansehen: Abstände, Hierarchie, abgeschnittene Texte, Kontrast, leere Flächen. Mindestens eine Verbesserungsrunde.
6. Bei Bedarf `play: true, zones: true`, um Roblox-Topbar, Chat und Touch-Steuerung zu sehen.
7. Export nur, wenn die Person es will: `rui_export` mit `instances` (Script für Studio) oder `react-luau`. Hat die Person den Roblox-Studio-MCP, kann das Instances-Script dort per `execute_luau` laufen, aber nur in einer leeren Test-Place.
8. `rui_live` mit `done: true`. Der Person kurz sagen: Pfad, 0 Fehler, Beta-Features, nächster Schritt.
