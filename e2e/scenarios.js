// Testszenarien: gleiche Namen wie die Studio-Aufnahmen in fixtures/<lauf>/
// Studio-Seite: Device Simulator Custom Devices RUI_<w>x<h> (Desktop), "iPhone 6 Plus" fuer Touch.
exports.SCENARIOS = [
  { name: "1920x1080", w: 1920, h: 1080 },
  { name: "1280x720", w: 1280, h: 720 },
  { name: "1024x768", w: 1024, h: 768 },
  { name: "844x390", w: 844, h: 390 },
  { name: "736x414-touch", w: 736, h: 414, query: "&input=Touch" },
  { name: "1280x720-light", w: 1280, h: 720, query: "&theme=theme-light" },
  { name: "1280x720-press", w: 1280, h: 720, query: "&press=buy-btn" }, // Studio nur Geometrie (Play-Modus)
];
