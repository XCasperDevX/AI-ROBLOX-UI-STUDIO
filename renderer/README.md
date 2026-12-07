# Web-Renderer (Live-Preview)

Platzhalter. Der Browser-Renderer (`renderer.js`, `index.html`) liegt noch auf dem Rechner, auf dem der E2E-Test lief, und wird hierher übernommen.

Grundsätze (Stand v0.1):
- Eigene Layout-Engine nach Roblox-Regeln (UDim2, AnchorPoint, UIPadding, UIListLayout, UIGridLayout, UISizeConstraint, AutomaticSize, ScrollingFrame), kein CSS-Flexbox fürs Layout.
- StyleSheets mit Tokens, StyleDerive, Selektoren, Pseudo-Instanzen, GuiState (`:Hover`, `:Press`) und StyleQuery.
- Zeichnet mit absolut positionierten DIVs und liefert dasselbe Layout-JSON wie die Studio-Messung, damit `e2e/` beide vergleichen kann.
- Textbreiten kommen aus `e2e/calibration/font-metrics.json` (in Studio gemessen).
