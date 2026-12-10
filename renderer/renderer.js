// Minimaler Web-Renderer fuer Roblox UI Documents (Prototyp v0.1, E2E-Test)
// Nach Entwurf "Web-Renderer v0.1", Option B: eigene Layout-Engine nach Roblox-Regeln,
// DOM nur zum Zeichnen (jedes Objekt position:absolute mit berechneten Pixeln).
// Unterstuetzt nur, was das Shop-Beispiel braucht. Alles andere wird in LOG gemeldet.
(function () {
  "use strict";
  const LOG = [];
  const METRIC_CACHE = {};
  const TEXT_BOUNDS = new Map();
  // ---------- Studio-Fontmetriken ----------
  const fontKey = (ff) => ff.family.split("/").pop().replace(".json", "") + "|" + (ff.weight || "Regular");
  function fontMetricsFor(ff) {
    const M = window.RUI_FONT_METRICS;
    return M && M.fonts[fontKey(ff)] ? M.fonts[fontKey(ff)] : null;
  }
  // Breite wie TextService:GetTextBoundsAsync (Modell, gemessen in Studio)
  function robloxTextWidth(fm, s, text) {
    const size = Math.round(s);
    const hi = Math.min(Math.max(size - fm.hintFrom, 0), fm.hint.length - 1);
    let sum = 0, prev = null;
    for (const ch of Array.from(text)) {
      const a = fm.a100[ch] !== undefined ? fm.a100[ch] : (log(`Zeichen '${ch}' fehlt in den Fontmetriken`), fm.a100["?"]);
      sum += (a * s) / 100 + fm.hint[hi];
      if (prev !== null && fm.kern100[prev + ch] !== undefined) sum += (fm.kern100[prev + ch] * s) / 100;
      prev = ch;
    }
    return Math.round(sum);
  }
  const SAMPLE = "Hamburgefonstiv HAMBURGEFONSTIV 0123456789";
  function canvasWidth(css, weight, px, text) {
    const c = (canvasWidth.ctx = canvasWidth.ctx || document.createElement("canvas").getContext("2d"));
    c.font = `${weight} ${px}px ${css}`;
    return c.measureText(text).width;
  }
  // Glyphgroesse: Browser-Schrift so skalieren, dass ihre mittlere Breite der Roblox-Breite bei 100 entspricht
  function cssScaleFor(fm, css, weight) {
    const k = css + "|" + weight;
    if (!METRIC_CACHE[k]) METRIC_CACHE[k] = robloxTextWidth(fm, 100, SAMPLE) / canvasWidth(css, weight, 100, SAMPLE);
    return METRIC_CACHE[k];
  }
  // Ohne Studio-Metriken: TextSize ist in Roblox die Zeilenhoehe (Ober- plus Unterlaenge der Schrift), CSS font-size
  // die Geviertgroesse. Faktor = 1 / (Ascent + Descent je Geviert), aus der geladenen Schrift gelesen (rund 1 / 1.215).
  // Gegen die in Studio gemessenen Breiten (Montserrat ExtraBold, FredokaOne) liegt die Regel um 1 % zu tief: EM_FIX.
  const EM_FIX = 1.0105;
  function emScaleFor(css, weight, italic) {
    const k = "em|" + css + "|" + weight + (italic ? "|i" : "");
    if (METRIC_CACHE[k] !== undefined) return METRIC_CACHE[k];
    const font = `${italic ? "italic " : ""}${weight} 100px ${css}`;
    const c = (canvasWidth.ctx = canvasWidth.ctx || document.createElement("canvas").getContext("2d"));
    c.font = font;
    const m = c.measureText("Hg");
    const lh = (m.fontBoundingBoxAscent || 0) + (m.fontBoundingBoxDescent || 0);
    const v = lh > 60 && lh < 260 ? EM_FIX * 100 / lh : 1 / 1.215;
    let loaded = true;
    try { loaded = document.fonts.check(font); } catch (e) { loaded = true; }
    if (loaded) METRIC_CACHE[k] = v; // erst merken, wenn die Schrift wirklich geladen ist
    return v;
  }
  let OPTS = {};
  const IMAGE_SIZE = new Map(); // Bild-URL -> [Breite, Hoehe] aus doc.assets[].size (fuer ScaleType Slice)
  const log = (m) => { if (!LOG.includes(m)) LOG.push(m); };

  // ---------- Roblox-Defaults (Studio 0.749, nur was wir brauchen) ----------
  const GUI_CLASSES = new Set(["Frame", "TextLabel", "TextButton", "ImageLabel", "ImageButton", "ScrollingFrame", "TextBox", "CanvasGroup", "ViewportFrame"]);
  const TEXT_CLASSES = new Set(["TextLabel", "TextButton", "TextBox"]);
  const DEFAULTS = {
    _gui: {
      Size: [0, 100, 0, 100], Position: [0, 0, 0, 0], AnchorPoint: [0, 0],
      BackgroundColor3: "#A3A2A5", BackgroundTransparency: 0, BorderSizePixel: 1, BorderColor3: "#1B2A35",
      Visible: true, ZIndex: 1, LayoutOrder: 0, AutomaticSize: "None", ClipsDescendants: false, Rotation: 0,
    },
    _text: {
      Text: "Label", TextSize: 14, TextColor3: "#1B2A35", TextTransparency: 0,
      FontFace: { family: "rbxasset://fonts/families/LegacyArial.json", weight: "Regular" },
      TextXAlignment: "Center", TextYAlignment: "Center", TextWrapped: false, TextScaled: false,
    },
    TextButton: { Text: "Button" },
    TextBox: { Text: "TextBox", PlaceholderText: "", PlaceholderColor3: "#B3B3B3" },
    ScrollingFrame: { ClipsDescendants: true, ScrollBarThickness: 12, CanvasSize: [0, 0, 2, 0], AutomaticCanvasSize: "None", ScrollBarImageColor3: "#FFFFFF", ScrollBarImageTransparency: 0 },
    UIListLayout: { FillDirection: "Vertical", Padding: [0, 0], SortOrder: "Name", HorizontalAlignment: "Left", VerticalAlignment: "Top" },
    UIGridLayout: { CellSize: [0, 100, 0, 100], CellPadding: [0, 5, 0, 5], FillDirection: "Horizontal", SortOrder: "Name", // Instance.new-Default in Studio 0.749 gemessen
      StartCorner: "TopLeft", HorizontalAlignment: "Left", VerticalAlignment: "Top", FillDirectionMaxCells: 0 },
    UIPadding: { PaddingTop: [0, 0], PaddingBottom: [0, 0], PaddingLeft: [0, 0], PaddingRight: [0, 0] },
    UICorner: { CornerRadius: [0, 8] },
    UIStroke: { Thickness: 1, Color: "#000000", Transparency: 0, ApplyStrokeMode: "Contextual", BorderStrokePosition: "Outer", Enabled: true },
    UIGradient: { Rotation: 0, Offset: [0, 0], Enabled: true, Type: "Linear", Color: [{ t: 0, c: "#FFFFFF" }, { t: 1, c: "#FFFFFF" }], Transparency: [{ t: 0, v: 0 }, { t: 1, v: 0 }] },
    UIShadow: { Enabled: true, Color: "#000000", Transparency: 0, BlurRadius: [0, 0], Offset: [0, 0, 0, 0], Spread: [0, 0, 0, 0], Mode: "Shape" },
    UISizeConstraint: { MinSize: [0, 0], MaxSize: [Infinity, Infinity] },
    UITextSizeConstraint: { MinTextSize: 1, MaxTextSize: 100 },
    UIScale: { Scale: 1 },
    UIAspectRatioConstraint: { AspectRatio: 1, AspectType: "FitWithinMaxSize", DominantAxis: "Width" },
    _image: { Image: "", ImageColor3: "#FFFFFF", ImageTransparency: 0, ScaleType: "Stretch", SliceCenter: [0, 0, 0, 0], SliceScale: 1, TileSize: [1, 0, 1, 0] },
  };
  function defaultsFor(cls) {
    let d = {};
    if (GUI_CLASSES.has(cls)) Object.assign(d, DEFAULTS._gui);
    if (TEXT_CLASSES.has(cls)) Object.assign(d, DEFAULTS._text);
    if (cls === "ImageLabel" || cls === "ImageButton") Object.assign(d, DEFAULTS._image);
    Object.assign(d, DEFAULTS[cls] || {});
    return d;
  }

  // ---------- Wert-Dekodierung ----------
  function makeCtx(doc) {
    const sheets = {}; (doc.stylesheets || []).forEach((s) => (sheets[s.id] = s));
    const assets = {}; (doc.assets || []).forEach((a) => (assets[a.id] = a));
    return { doc, sheets, assets, theme: (OPTS.theme && sheets[OPTS.theme] ? OPTS.theme : (doc.themes && doc.themes.default)) || null };
  }
  // Token-Aufloesung entlang StyleDerive-Kette (wie Roblox: Sheet -> abgeleitete Sheets)
  function tokenLookup(ctx, sheetId, name, seen = new Set()) {
    if (seen.has(sheetId)) return undefined; seen.add(sheetId);
    const s = ctx.sheets[sheetId]; if (!s) return undefined;
    if (s.tokens && name in s.tokens) return s.tokens[name];
    for (const d of s.derives || []) {
      const target = d.activeTheme ? ctx.theme : d.stylesheet;
      const v = tokenLookup(ctx, target, name, seen); if (v !== undefined) return v;
    }
    return undefined;
  }
  function resolveToken(ctx, name, depth = 0) {
    if (depth > 8) { log(`Token-Zyklus bei ${name}`); return undefined; }
    const v = tokenLookup(ctx, ctx.linkedSheet, name);
    if (v === undefined) { log(`Token ${name} nicht gefunden`); return undefined; }
    if (v && v["$token"]) return resolveToken(ctx, v["$token"], depth + 1);
    return v;
  }
  function readState(ctx, scope, path) {
    const parts = path.split(".");
    let cur = scope[parts[0]];
    if (cur === undefined) {
      const v = ctx.doc.state && ctx.doc.state.variables && ctx.doc.state.variables[parts[0]];
      if (v) cur = v.mock !== undefined ? v.mock : v.default;
    }
    for (let i = 1; i < parts.length; i++) cur = cur == null ? undefined : cur[parts[i]];
    return cur;
  }
  function decode(ctx, v, scope) {
    if (v === null || typeof v !== "object" || Array.isArray(v)) return v;
    if (v["$token"]) { const t = resolveToken(ctx, v["$token"]); return t === undefined ? undefined : decode(ctx, t, scope); }
    if (v["$state"]) {
      let val = readState(ctx, scope || {}, v["$state"]);
      if (v.map) { const c = (v.map.cases || []).find((c) => c.when === val); val = c ? c.value : v.map.default; }
      if (v.format && val !== undefined) return v.format.replace("{value}", String(val));
      return typeof val === "number" ? String(val) : val;
    }
    switch (v["$type"]) {
      case "UDim2": case "UDim": case "Vector2": case "NumberRange": case "Rect": return v.value.slice();
      case "Color3": return v.value;
      case "Enum": return v.value;
      case "Font": return { family: v.family, weight: v.weight || "Regular", style: v.style || "Normal" };
      case "Content": {
        if (v.uri) return v.uri;
        const a = v.asset && ctx.assets[v.asset];
        if (!a || !a.source) return "";
        // Nur Browser-Vorschau (ref2ui): asset.source.preview = Pfad, file:-URL oder data:-URI; Exporter ignorieren es
        if (a.source.preview) { if (a.size && a.size.value) IMAGE_SIZE.set(a.source.preview, a.size.value); return a.source.preview; }
        if (a.source.uri) return a.source.uri;
        // lokale Datei: nur wenn der Host einen Asset-Pfad anbietet (Web-App); sonst leer wie in Studio ohne Upload
        if (a.source.file && OPTS.assetBase) {
          const url = OPTS.assetBase.endsWith("/") ? OPTS.assetBase + encodeURI(a.source.file) : OPTS.assetBase + encodeURIComponent(a.source.file);
          if (a.size && a.size.value) IMAGE_SIZE.set(url, a.size.value);
          return url;
        }
        return "";
      }
      case "Rect": return v.value.slice();
      case "LocalizedString": return v.source;
      case "ColorSequence": return v.keypoints.map((k) => ({ t: k.time, c: k.color }));
      case "NumberSequence": return v.keypoints.map((k) => ({ t: k.time, v: k.value }));
      case "TweenInfo": return { time: v.time, easingStyle: v.easingStyle, easingDirection: v.easingDirection };
    }
    log(`Unbekannter Typ ${v["$type"]}`);
    return undefined;
  }

  // ---------- Baum aufbauen (repeat expandieren) ----------
  function buildTree(ctx, nd, parent, scope, suffix, out) {
    if (nd.repeat) {
      const list = readState(ctx, scope, nd.repeat["$state"]) || [];
      list.forEach((item, i) => {
        const sub = Object.assign({}, scope, { [nd.repeat.as]: item });
        const key = nd.repeat.key ? item[nd.repeat.key] : String(i + 1);
        // Reihenfolge der Daten = LayoutOrder, wenn der Knoten keine setzt (wie der Studio-Export)
        const props = Object.assign({}, nd.properties);
        if (props.LayoutOrder === undefined) props.LayoutOrder = i + 1;
        buildTree(ctx, Object.assign({}, nd, { repeat: undefined, properties: props }), parent, sub, `${suffix}[${key}]`, out);
      });
      return;
    }
    const node = {
      id: nd.id + suffix, className: nd.className, name: nd.name || nd.className,
      tags: [], parent, children: [], explicit: {}, scope, src: nd, conditions: nd.conditions,
    };
    // Tags: Strings oder {"$state": ...} (String oder Liste aus den Daten, z. B. Seltenheit eines Items)
    for (const t of nd.tags || []) {
      const v = typeof t === "string" ? t : decode(ctx, t, scope);
      for (const x of Array.isArray(v) ? v : [v]) if (x) node.tags.push(String(x));
    }
    for (const [k, v] of Object.entries(nd.properties || {})) node.explicit[k] = v && v["$keyHint"] ? keyHintValue(k, v["$keyHint"]) : decode(ctx, v, scope);
    if (parent) parent.children.push(node);
    out.push(node);
    (nd.children || []).forEach((c) => buildTree(ctx, c, node, scope, suffix, out));
    return node;
  }

  // ---------- Styles ----------
  // Regeln flach machen; verschachtelte ':'/'::'-Selektoren haengen am Eltern-Selektor
  function collectRules(ctx, sheetId, out, seen = new Set()) {
    if (seen.has(sheetId)) return; seen.add(sheetId);
    const s = ctx.sheets[sheetId]; if (!s) return;
    for (const d of s.derives || []) collectRules(ctx, d.activeTheme ? ctx.theme : d.stylesheet, out, seen);
    const walk = (r, prefix) => {
      const cs = r.selector.trim();
      const sel = prefix ? (cs.startsWith(":") ? prefix + cs : cs.startsWith(">") ? `${prefix} ${cs}` : `${prefix} >> ${cs}`) : cs;
      out.push({ id: r.id, selector: sel, priority: r.priority || 0, order: out.length, properties: r.properties || {}, transitions: r.transitions });
      (r.rules || []).forEach((c) => walk(c, sel));
    };
    (s.rules || []).forEach((r) => walk(r, ""));
  }
  // Selektor -> Liste von {combinator, compound}
  function parseSelector(sel) {
    const toks = sel.trim().split(/\s+/);
    const parts = []; let comb = null;
    for (const t of toks) {
      if (t === ">" || t === ">>") { comb = t; continue; }
      parts.push({ comb, c: parseCompound(t) }); comb = null;
    }
    return parts;
  }
  function parseCompound(s) {
    const c = { cls: null, tags: [], name: null, queries: [], states: [], pseudo: null };
    const re = /(::[A-Za-z0-9_]+)|(:[A-Za-z0-9_]+)|(\.[A-Za-z0-9_]+)|(#[A-Za-z0-9_]+)|(@[A-Za-z0-9_]+)|([A-Za-z0-9_]+)/g;
    let m;
    while ((m = re.exec(s))) {
      if (m[1]) c.pseudo = m[1].slice(2);
      else if (m[2]) c.states.push(m[2].slice(1));
      else if (m[3]) c.tags.push(m[3].slice(1));
      else if (m[4]) c.name = m[4].slice(1);
      else if (m[5]) c.queries.push(m[5].slice(1));
      else if (m[6]) c.cls = m[6];
    }
    return c;
  }
  function matchCompound(node, c, env) {
    if (c.cls && node.className !== c.cls) return false;
    if (c.name && node.name !== c.name) return false;
    for (const t of c.tags) if (!node.tags.includes(t)) return false;
    for (const q of c.queries) {
      const sq = node.children.find((ch) => ch.className === "StyleQuery" && ch.name === q);
      if (!sq) { env.missingQueries.add(q); return false; }
      if (!env.activeQueries.has(sq.id)) return false;
    }
    for (const st of c.states) {
      if (st === "Hover" && !env.hover.has(node.id)) return false;
      if (st === "Press" && !env.press.has(node.id)) return false;
      if (st !== "Hover" && st !== "Press") return false;
    }
    return true;
  }
  function matchSelector(node, parts, env) {
    // von rechts nach links
    let i = parts.length - 1, cur = node;
    if (!matchCompound(cur, parts[i].c, env)) return false;
    while (i > 0) {
      const comb = parts[i].comb || ">>"; i--;
      if (comb === ">") { cur = cur.parent; if (!cur || !matchCompound(cur, parts[i].c, env)) return false; }
      else { let p = cur.parent; while (p && !matchCompound(p, parts[i].c, env)) p = p.parent; if (!p) return false; cur = p; }
    }
    return true;
  }
  function applyStyles(ctx, nodes, rules, env) {
    const sorted = rules.slice().sort((a, b) => a.priority - b.priority || a.order - b.order);
    for (const n of nodes) { n.styled = {}; n.pseudo = {}; n.transitions = {}; n.uiScale = 1; }
    for (const r of sorted) {
      const parts = parseSelector(r.selector);
      const last = parts[parts.length - 1].c;
      const pseudo = last.pseudo;
      const probe = pseudo ? Object.assign({}, last, { pseudo: null }) : last;
      const partsNoPseudo = parts.slice(0, -1).concat([{ comb: parts[parts.length - 1].comb, c: probe }]);
      for (const n of nodes) {
        if (!matchSelector(n, partsNoPseudo, env)) continue;
        const target = pseudo ? (n.pseudo[pseudo] = n.pseudo[pseudo] || {}) : n.styled;
        for (const [k, v] of Object.entries(r.properties)) target[k] = decode(ctx, v, n.scope);
        if (r.transitions && !pseudo) Object.assign(n.transitions, r.transitions);
        (n.appliedRules = n.appliedRules || new Set()).add(r.id);
      }
    }
    // Endwerte: Default < Style < explizit gesetzt
    for (const n of nodes) n.props = Object.assign(defaultsFor(n.className), n.styled, n.explicit);
    // Stufe 12: lange Texte (Pseudo-Sprache, +40 %) und groessere Schrift
    if (OPTS.pseudo || OPTS.textScale) for (const n of nodes) {
      if (!TEXT_CLASSES.has(n.className)) continue;
      const p = n.props;
      if (OPTS.pseudo && typeof p.Text === "string" && p.Text) p.Text = pseudoText(p.Text);
      if (OPTS.textScale && !p.TextScaled) p.TextSize = Math.round(p.TextSize * OPTS.textScale);
    }
  }
  const PSEUDO_MAP = { a: "á", e: "é", i: "í", o: "ö", u: "ü", A: "Å", E: "É", I: "Î", O: "Ø", U: "Û", c: "ç", n: "ñ", s: "š", y: "ý" };
  function pseudoText(t) {
    const body = [...t].map((ch) => PSEUDO_MAP[ch] || ch).join("");
    const extra = Math.max(1, Math.ceil(t.length * 0.4) - 2);
    return "[" + body + " " + "~".repeat(extra) + "]";
  }
  // Stufe 12: Tasten-Hinweis in der Vorschau (Gamepad: runder Knopf mit Buchstabe, Tastatur: Tastenname)
  const PAD_LABEL = { ButtonA: "A", ButtonB: "B", ButtonX: "X", ButtonY: "Y", ButtonL1: "LB", ButtonR1: "RB", ButtonL2: "LT", ButtonR2: "RT",
    ButtonL3: "LS", ButtonR3: "RS", ButtonStart: "≡", ButtonSelect: "⧉", DPadUp: "↑", DPadDown: "↓", DPadLeft: "←", DPadRight: "→" };
  const IMAGE_PROPS = new Set(["Image", "HoverImage", "PressedImage"]);
  function keyHintValue(prop, h) {
    const input = OPTS.preferredInput || "KeyboardAndMouse";
    const kind = input === "Gamepad" ? "gamepad" : input === "Touch" ? "touch" : "keyboard";
    if (prop === "Visible") return (kind === "gamepad" && !!h.gamepad) || (kind === "keyboard" && !!h.keyboard);
    if (IMAGE_PROPS.has(prop)) {
      if (kind !== "gamepad" || !h.gamepad) return "";
      const label = PAD_LABEL[h.gamepad] || h.gamepad.replace(/^Button/, "");
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="#1b1b1f" stroke="#ffffff" stroke-width="3"/>` +
        `<text x="32" y="42" font-family="Arial" font-weight="bold" font-size="${label.length > 1 ? 22 : 30}" fill="#ffffff" text-anchor="middle">${label}</text></svg>`;
      return "data:image/svg+xml;utf8," + encodeURIComponent(svg);
    }
    return kind === "keyboard" && h.keyboard ? h.keyboard : "";
  }
  // Stufe 12: Farbsehschwaeche (Machado 2009, volle Auspraegung)
  const CVD = {
    protanopia: "0.152286 1.052583 -0.204868 0 0 0.114503 0.786281 0.099216 0 0 -0.003882 -0.048116 1.051998 0 0 0 0 0 1 0",
    deuteranopia: "0.367322 0.860646 -0.227968 0 0 0.280085 0.672501 0.047413 0 0 -0.011820 0.042940 0.968881 0 0 0 0 0 1 0",
    tritanopia: "1.255528 -0.076749 -0.178779 0 0 -0.078411 0.930809 0.147602 0 0 0.004733 0.691367 0.303900 0 0 0 0 0 1 0",
  };
  function applyVision(host) {
    host.style.filter = "";
    if (!OPTS.vision) return;
    if (!CVD[OPTS.vision]) { log(`Sehschwaeche ${OPTS.vision} unbekannt (protanopia, deuteranopia, tritanopia)`); return; }
    let svg = document.getElementById("rui-cvd-svg");
    if (!svg) {
      svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.id = "rui-cvd-svg"; svg.setAttribute("width", "0"); svg.setAttribute("height", "0");
      svg.style.position = "absolute";
      document.body.appendChild(svg);
    }
    svg.innerHTML = `<filter id="rui-cvd" color-interpolation-filters="linearRGB"><feColorMatrix type="matrix" values="${CVD[OPTS.vision]}"/></filter>`;
    host.style.filter = "url(#rui-cvd)";
    log(`Vorschau mit Filter ${OPTS.vision}: Information nur ueber Farbe? Pruefliste in docs/barrierefreiheit.md`);
  }

  // ---------- Layout ----------
  const udim = (u, base) => u[0] * base + u[1];
  // TextBounds ohne Zeichnen (fuer AutomaticSize): Studio-Metrik, sonst Browser-Messung
  function textOf(p, cls) { return cls === "TextBox" && !p.Text ? "" : p.Text; }
  function textBoundsOf(n) {
    const p = n.props; const txt = textOf(p, n.className);
    if (!txt) return { w: 0, h: p.TextSize };
    const fm = OPTS.useFontMetrics !== false ? fontMetricsFor(p.FontFace) : null;
    if (fm) return { w: robloxTextWidth(fm, p.TextSize, txt), h: p.TextSize };
    const f = fontFor(p.FontFace, { css: "sans-serif" });
    return { w: Math.ceil(canvasWidth(f.css, WEIGHTS[p.FontFace.weight] || 400, p.TextSize, txt)), h: p.TextSize };
  }
  function padOf(n, w, h) {
    const p = childrenOf(n, "UIPadding");
    if (!p) return { l: 0, r: 0, t: 0, b: 0 };
    return { l: udim(p.PaddingLeft, w), r: udim(p.PaddingRight, w), t: udim(p.PaddingTop, h), b: udim(p.PaddingBottom, h) };
  }
  // AutomaticSize: Size ist das Minimum, Inhalt (TextBounds bzw. Kinder) + Padding vergroessert
  function autoSize(k) {
    const as = k.props.AutomaticSize; if (!as || as === "None") return;
    const ax = as === "X" || as === "XY", ay = as === "Y" || as === "XY";
    let cw = 0, ch = 0;
    if (TEXT_CLASSES.has(k.className)) { const tb = textBoundsOf(k); cw = tb.w; ch = tb.h; }
    else {
      layoutNode(k);
      const base = contentRect(k);
      if (k.contentSize) { cw = k.contentSize.w; ch = k.contentSize.h; }
      for (const c of guiKids(k)) { cw = Math.max(cw, c.abs.x + c.abs.w - base.x); ch = Math.max(ch, c.abs.y + c.abs.h - base.y); }
    }
    const pd = padOf(k, k.abs.w, k.abs.h);
    if (ax) k.abs.w = Math.max(k.abs.w, cw + pd.l + pd.r);
    if (ay) k.abs.h = Math.max(k.abs.h, ch + pd.t + pd.b);
  }
  // UIStroke-Kinder inklusive Pseudo-Instanz (StyleRule "::UIStroke" legt in Roblox eine echte UIStroke an)
  function strokesOf(n) {
    const out = n.children.filter((c) => c.className === "UIStroke" && c.props.Enabled !== false);
    if (n.pseudo && n.pseudo.UIStroke) {
      const props = Object.assign(defaultsFor("UIStroke"), n.pseudo.UIStroke);
      if (props.Enabled !== false) out.push({ id: n.id + "::UIStroke", className: "UIStroke", props, children: [] });
    }
    return out;
  }
  function childrenOf(n, cls) {
    const real = n.children.filter((c) => c.className === cls)[0];
    if (real) return real.props;
    if (n.pseudo && n.pseudo[cls]) return Object.assign(defaultsFor(cls), n.pseudo[cls]);
    return null;
  }
  function contentRect(n) {
    const p = childrenOf(n, "UIPadding");
    const r = { x: n.abs.x, y: n.abs.y, w: n.abs.w, h: n.abs.h };
    if (n.className === "ScrollingFrame") { r.y -= n.scroll || 0; r.w = n.canvas.w; r.h = n.canvas.h; }
    if (!p) return r;
    const l = udim(p.PaddingLeft, n.abs.w), rt = udim(p.PaddingRight, n.abs.w);
    const t = udim(p.PaddingTop, n.abs.h), b = udim(p.PaddingBottom, n.abs.h);
    return { x: r.x + l, y: r.y + t, w: r.w - l - rt, h: r.h - t - b };
  }
  function sizeOf(n, base) {
    const s = n.props.Size;
    // SizeConstraint: RelativeXX / RelativeYY beziehen beide Achsen auf Breite bzw. Hoehe des Parents
    const sc = n.props.SizeConstraint;
    const bx = sc === "RelativeYY" ? base.h : base.w, by = sc === "RelativeXX" ? base.w : base.h;
    let w = s[0] * bx + s[1], h = s[2] * by + s[3];
    const c = n.children.find((ch) => ch.className === "UISizeConstraint");
    if (c) {
      const mn = c.props.MinSize, mx = c.props.MaxSize;
      w = Math.min(Math.max(w, mn[0]), mx[0]); h = Math.min(Math.max(h, mn[1]), mx[1]);
    }
    return { w, h };
  }
  const isGui = (n) => GUI_CLASSES.has(n.className);
  function guiKids(n) {
    return n.children.filter((c) => isGui(c) && c.props.Visible !== false);
  }
  function sortLayout(kids, order) {
    const k = kids.slice();
    // Gleichstand: Roblox legt die Reihenfolge nicht fest (in Studio je nach Erzeugungsreihenfolge verschieden gemessen)
    const key = (c) => (order === "LayoutOrder" ? c.props.LayoutOrder + "|" : "") + c.name;
    const seen = new Map();
    for (const c of k) { const kk = key(c); if (seen.has(kk)) log(`${seen.get(kk)} und ${c.id}: gleicher Sortierschluessel (SortOrder ${order}), Reihenfolge in Roblox nicht festgelegt`); else seen.set(kk, c.id); }
    if (order === "LayoutOrder") k.sort((a, b) => a.props.LayoutOrder - b.props.LayoutOrder || a.name.localeCompare(b.name));
    else k.sort((a, b) => a.name.localeCompare(b.name));
    return k;
  }
  function layoutNode(n) {
    const base = contentRect(n);
    const kids = guiKids(n);
    // Unsichtbare Objekte haben in Roblox trotzdem AbsolutePosition/-Size (Layouts ueberspringen sie)
    const allKids = n.children.filter(isGui);
    const hiddenKids = allKids.filter((k) => !kids.includes(k));
    const list = n.children.find((c) => c.className === "UIListLayout");
    const grid = n.children.find((c) => c.className === "UIGridLayout");
    // 1. Groessen
    for (const k of allKids) { const s = sizeOf(k, base); k.abs = { x: 0, y: 0, w: s.w, h: s.h }; autoSize(k); }
    // 2. Positionen
    if (grid) {
      const g = grid.props;
      let cw = udim([g.CellSize[0], g.CellSize[1]], base.w), ch = udim([g.CellSize[2], g.CellSize[3]], base.h);
      // UIAspectRatioConstraint unter dem UIGridLayout: Zellen auf Seitenverhaeltnis begrenzen (FitWithinMaxSize)
      const ar = grid.children.find((c) => c.className === "UIAspectRatioConstraint");
      if (ar) { const r = ar.props.AspectRatio; if (cw / ch > r) cw = ch * r; else ch = cw / r; }
      const px = udim([g.CellPadding[0], g.CellPadding[1]], base.w), py = udim([g.CellPadding[2], g.CellPadding[3]], base.h);
      let perRow = Math.max(1, Math.floor((base.w + px) / (cw + px)));
      if (g.FillDirectionMaxCells > 0) perRow = Math.min(perRow, g.FillDirectionMaxCells);
      sortLayout(kids, g.SortOrder).forEach((k, i) => {
        const col = i % perRow, row = Math.floor(i / perRow);
        k.abs = { x: base.x + col * (cw + px), y: base.y + row * (ch + py), w: cw, h: ch };
      });
      const rows = Math.ceil(kids.length / perRow);
      n.contentSize = { w: base.w, h: rows ? rows * ch + (rows - 1) * py : 0 };
      grid.meta = { cellW: cw, cellH: ch, perRow };
    } else if (list) {
      const l = list.props; const vertical = l.FillDirection === "Vertical";
      const pad = udim(l.Padding, vertical ? base.h : base.w);
      const sorted = sortLayout(kids, l.SortOrder);
      // Ausrichtung entlang der Fuellrichtung: ganzer Lauf wird verschoben
      const run = sorted.reduce((s, k) => s + (vertical ? k.abs.h : k.abs.w), 0) + pad * Math.max(0, sorted.length - 1);
      const along = vertical ? l.VerticalAlignment : l.HorizontalAlignment;
      const free = (vertical ? base.h : base.w) - run;
      let cur = along === "Center" ? free / 2 : along === "Bottom" || along === "Right" ? free : 0;
      const start = cur;
      sorted.forEach((k) => {
        if (vertical) {
          const off = l.HorizontalAlignment === "Center" ? (base.w - k.abs.w) / 2 : l.HorizontalAlignment === "Right" ? base.w - k.abs.w : 0;
          k.abs.x = base.x + off; k.abs.y = base.y + cur; cur += k.abs.h + pad;
        } else {
          const off = l.VerticalAlignment === "Center" ? (base.h - k.abs.h) / 2 : l.VerticalAlignment === "Bottom" ? base.h - k.abs.h : 0;
          k.abs.y = base.y + off; k.abs.x = base.x + cur; cur += k.abs.w + pad;
        }
      });
      n.contentSize = { w: vertical ? base.w : Math.max(0, cur - start - pad), h: vertical ? Math.max(0, cur - start - pad) : base.h };
    }
    for (const k of grid || list ? hiddenKids : allKids) {
      {
        const p = k.props.Position, a = k.props.AnchorPoint;
        k.abs.x = base.x + p[0] * base.w + p[1] - a[0] * k.abs.w;
        k.abs.y = base.y + p[2] * base.h + p[3] - a[1] * k.abs.h;
      }
    }
    // 3. Rekursion (ScrollingFrame: Canvas bestimmen)
    for (const k of allKids) {
      if (k.className === "ScrollingFrame") {
        const cs = k.props.CanvasSize;
        // Canvas ist mindestens so gross wie das Fenster (AbsoluteCanvasSize in Studio gemessen)
        k.canvas = { w: Math.max(udim([cs[0], cs[1]], k.abs.w), k.abs.w), h: Math.max(udim([cs[2], cs[3]], k.abs.h), k.abs.h) };
        k.scroll = 0;
      }
      layoutNode(k);
      if (k.className === "ScrollingFrame" && k.props.AutomaticCanvasSize !== "None") {
        // Inhaltsausdehnung der Kinder relativ zum Canvas-Ursprung
        let maxY = 0, maxX = 0;
        for (const c of guiKids(k)) { maxY = Math.max(maxY, c.abs.y + c.abs.h - k.abs.y); maxX = Math.max(maxX, c.abs.x + c.abs.w - k.abs.x); }
        if (k.props.AutomaticCanvasSize.includes("Y")) k.canvas.h = Math.max(k.canvas.h, maxY);
        if (k.props.AutomaticCanvasSize.includes("X")) k.canvas.w = Math.max(k.canvas.w, maxX);
      }
      if (k.className === "ScrollingFrame") { k.canvas.w = Math.max(k.canvas.w, k.abs.w); k.canvas.h = Math.max(k.canvas.h, k.abs.h); }
      // UIScale (echte Instance oder Pseudo-Instance): Teilbaum um den AnchorPoint skalieren (in Studio gemessen)
      const sc = childrenOf(k, "UIScale");
      if (sc && sc.Scale !== 1) scaleSubtree(k, sc.Scale);
    }
  }
  function scaleSubtree(k, f) {
    const a = k.props.AnchorPoint || [0, 0];
    const ox = k.abs.x + a[0] * k.abs.w, oy = k.abs.y + a[1] * k.abs.h;
    const walk = (n) => {
      if (n.abs) { n.abs = { x: ox + (n.abs.x - ox) * f, y: oy + (n.abs.y - oy) * f, w: n.abs.w * f, h: n.abs.h * f }; }
      if (n.canvas) n.canvas = { w: n.canvas.w * f, h: n.canvas.h * f };
      n.uiScale = (n.uiScale || 1) * f;
      n.children.forEach(walk);
    };
    walk(k);
  }
  function evalQueries(nodes, env) {
    const mine = nodes.filter((n) => n.className === "StyleQuery").map((n) => n.id);
    const before = mine.filter((id) => env.activeQueries.has(id)).sort().join(",");
    mine.forEach((id) => env.activeQueries.delete(id));
    for (const n of nodes) {
      if (n.className !== "StyleQuery" || !n.parent || !n.parent.abs) continue;
      const c = {}; for (const [k, v] of Object.entries(n.conditions || {})) c[k] = v.value || v;
      const s = n.parent.abs; let ok = true;
      if (c.MaxSize) ok = ok && s.w < c.MaxSize[0] && s.h < c.MaxSize[1];
      if (c.MinSize) ok = ok && s.w >= c.MinSize[0] && s.h >= c.MinSize[1];
      if (c.AspectRatioRange) { const r = s.w / s.h; ok = ok && r >= c.AspectRatioRange[0] && r < c.AspectRatioRange[1]; }
      if (c.PreferredInput) ok = ok && c.PreferredInput === (env.preferredInput || "KeyboardAndMouse");
      if (ok) env.activeQueries.add(n.id);
    }
    return before !== mine.filter((id) => env.activeQueries.has(id)).sort().join(",");
  }

  // ---------- Zeichnen ----------
  const FONT_MAP = {
    "rbxasset://fonts/families/Montserrat.json": { css: "'Montserrat', sans-serif", substitute: false },
    "rbxasset://fonts/families/GothamSSm.json": { css: "'Montserrat', sans-serif", substitute: true }, // Gotham nicht frei verfuegbar
    "rbxasset://fonts/families/LegacyArial.json": { css: "Arial, sans-serif", substitute: true },
    "rbxasset://fonts/families/FredokaOne.json": { css: "'Fredoka', sans-serif", substitute: true }, // Fredoka (variabel) statt Fredoka One
    // Roblox-Fonts mit identischer Google-Fonts-Quelle (fuer Font-Matching im Referenz-Nachbau)
    "rbxasset://fonts/families/LuckiestGuy.json": { css: "'Luckiest Guy', sans-serif", substitute: false },
    "rbxasset://fonts/families/Bangers.json": { css: "'Bangers', sans-serif", substitute: false },
    "rbxasset://fonts/families/Nunito.json": { css: "'Nunito', sans-serif", substitute: false },
    "rbxasset://fonts/families/Oswald.json": { css: "'Oswald', sans-serif", substitute: false },
    "rbxasset://fonts/families/Ubuntu.json": { css: "'Ubuntu', sans-serif", substitute: false },
    "rbxasset://fonts/families/TitilliumWeb.json": { css: "'Titillium Web', sans-serif", substitute: false },
    "rbxasset://fonts/families/SourceSansPro.json": { css: "'Source Sans 3', sans-serif", substitute: true },
    "rbxasset://fonts/families/Merriweather.json": { css: "'Merriweather', serif", substitute: false },
    "rbxasset://fonts/families/RobotoCondensed.json": { css: "'Roboto Condensed', sans-serif", substitute: false },
    "rbxasset://fonts/families/Roboto.json": { css: "'Roboto', sans-serif", substitute: false },
    "rbxasset://fonts/families/Arimo.json": { css: "'Arimo', sans-serif", substitute: false },
    "rbxasset://fonts/families/DenkOne.json": { css: "'Denk One', sans-serif", substitute: false },
    "rbxasset://fonts/families/Sarpanch.json": { css: "'Sarpanch', sans-serif", substitute: false },
    // Schriften aus dem Creator Marketplace (Google Fonts, per Asset-ID geladen)
    "rbxassetid://12187365769": { css: "'Libre Baskerville', serif", substitute: false },
    "rbxassetid://12187366657": { css: "'Lora', serif", substitute: false },
    "rbxassetid://12187606624": { css: "'PT Serif', serif", substitute: false },
    "rbxassetid://12187374765": { css: "'Playfair Display', serif", substitute: false },
  };
  // Lokale Roblox-Schriften (aus der Studio-Installation, vom Render-Server registriert): exakte Glyphen.
  // Schlüssel "<family json>|<weight>" -> CSS-Familie. Fehlt eine Schnitt-Datei lokal, gilt FONT_MAP.
  function fontFor(ff, dflt) {
    const loc = window.RUI_LOCAL_FONTS || {};
    const w = WEIGHTS[ff.weight] || 400;
    const css = loc[ff.family + "|" + w + (ff.style === "Italic" ? "|italic" : "")] || loc[ff.family + "|" + w];
    let base = FONT_MAP[ff.family];
    if (!base) {
      // alle Roblox-Schriften (roblox-fonts.js, erzeugt von tools/build_roblox_fonts.py)
      const t = (window.RUI_ROBLOX_FONTS || {})[ff.family];
      if (t && (t.css || t.substitute)) base = { css: `'${t.css || t.substitute}', sans-serif`, substitute: !t.css, weight: t.css ? undefined : t.weight };
    }
    base = base || dflt;
    if (css) return { css: `'${css}', ${base ? base.css : "sans-serif"}`, substitute: false, local: true };
    return base;
  }
  const WEIGHTS = { Thin: 100, ExtraLight: 200, Light: 300, Regular: 400, Medium: 500, SemiBold: 600, Bold: 700, ExtraBold: 800, Heavy: 900 };
  const hexToRgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const rgba = (h, transp) => { const [r, g, b] = hexToRgb(h); return `rgba(${r},${g},${b},${1 - (transp || 0)})`; };
  const mulHex = (a, b) => { const x = hexToRgb(a), y = hexToRgb(b); return "#" + x.map((v, i) => Math.round((v * y[i]) / 255).toString(16).padStart(2, "0")).join(""); };

  // UIGradient -> CSS: ColorSequence * Grundfarbe, Transparenz = Grund * NumberSequence.
  // In Studio 0.749 gemessen: Farben werden in Gamma-2-Raum interpoliert (c = sqrt(lerp(a^2, b^2))),
  // Transparenz linear; Radial = Kreis mit Radius (Breite + Hoehe) / 4 um die Mitte.
  const lerpHex = (a, b, f) => { const x = hexToRgb(a), y = hexToRgb(b); return "#" + x.map((v, i) => Math.round(Math.sqrt(v * v + (y[i] * y[i] - v * v) * f)).toString(16).padStart(2, "0")).join(""); };
  function seqAt(seq, t, key, lerp) {
    if (t <= seq[0].t) return seq[0][key];
    for (let i = 1; i < seq.length; i++) if (t <= seq[i].t) { const a = seq[i - 1], b = seq[i]; const f = b.t > a.t ? (t - a.t) / (b.t - a.t) : 0; return lerp(a[key], b[key], f); }
    return seq[seq.length - 1][key];
  }
  function gradientCss(g, baseHex, baseT, w, h) {
    const cs = g.Color, ts = g.Transparency;
    const keyTimes = [...new Set([...cs.map((k) => k.t), ...ts.map((k) => k.t)])].sort((a, b) => a - b);
    // Zwischenstopps, damit der Browser (sRGB-linear zwischen Stopps) der Gamma-2-Kurve folgt
    const times = [];
    keyTimes.forEach((t, i) => { times.push(t); const n = keyTimes[i + 1]; if (n !== undefined) for (let j = 1; j < 8; j++) times.push(t + ((n - t) * j) / 8); });
    const stops = times.map((t) => {
      const c = mulHex(baseHex, seqAt(cs, t, "c", lerpHex));
      const tr = seqAt(ts, t, "v", (a, b, f) => a + (b - a) * f);
      return `${rgba(c, 1 - (1 - (baseT || 0)) * (1 - tr))} ${+(t * 100).toFixed(2)}%`;
    }).join(", ");
    if (g.Offset && (g.Offset[0] || g.Offset[1])) log("UIGradient.Offset im Preview ignoriert");
    if (g.Type === "Radial") return `radial-gradient(circle ${((w || 0) + (h || 0)) / 4}px at 50% 50%, ${stops})`;
    if (g.Type && g.Type !== "Linear") log(`UIGradient.Type ${g.Type} als linear dargestellt`);
    return `linear-gradient(${90 + (g.Rotation || 0)}deg, ${stops})`;
  }
  const gradOf = (n) => { const g = n.children.find((c) => c.className === "UIGradient"); return g && g.props.Enabled !== false ? g.props : null; };
  function strokeShadow(th, color) {
    // runde Ecken wie LineJoinMode Round: Ring aus Schatten-Kopien
    const out = []; const steps = Math.max(12, Math.ceil(th * 8));
    for (let i = 0; i < steps; i++) { const a = (2 * Math.PI * i) / steps; out.push(`${(Math.cos(a) * th).toFixed(2)}px ${(Math.sin(a) * th).toFixed(2)}px 0 ${color}`); }
    return out.join(", ");
  }

  // Bildebene mit UIGradient oder ImageColor3: Roblox multipliziert Farbe und Deckung des Bildes je Pixel
  // mit dem Verlauf. CSS-Mischmodi stimmen an halbtransparenten Kanten nicht, darum exakt auf einem Canvas.
  let PENDING = [];
  function gradientLut(g, tint, baseT) {
    const N = 1024, lut = new Float32Array(N * 4), tc = hexToRgb(tint || "#FFFFFF");
    const cs = (g && g.Color) || [{ t: 0, c: "#FFFFFF" }, { t: 1, c: "#FFFFFF" }], ts = (g && g.Transparency) || [{ t: 0, v: 0 }, { t: 1, v: 0 }];
    for (let i = 0; i < N; i++) {
      const t = i / (N - 1), c = hexToRgb(seqAt(cs, t, "c", lerpHex)), tr = seqAt(ts, t, "v", (a, b, f) => a + (b - a) * f);
      lut[i * 4] = (c[0] * tc[0]) / 65025; lut[i * 4 + 1] = (c[1] * tc[1]) / 65025; lut[i * 4 + 2] = (c[2] * tc[2]) / 65025;
      lut[i * 4 + 3] = (1 - (baseT || 0)) * (1 - tr);
    }
    return lut;
  }
  function drawImageScaled(ctx, im, n, p, W, H) {
    const st = p.ScaleType || "Stretch", iw = im.naturalWidth, ih = im.naturalHeight;
    if (st === "Slice") {
      const c = p.SliceCenter || [0, 0, iw, ih], k = (p.SliceScale || 1) * (n.uiScale || 1);
      const sx = [0, c[0], c[2], iw], sy = [0, c[1], c[3], ih];
      const l = Math.min(c[0] * k, W / 2), r = Math.min((iw - c[2]) * k, W / 2), t = Math.min(c[1] * k, H / 2), b = Math.min((ih - c[3]) * k, H / 2);
      const dx = [0, l, W - r, W], dy = [0, t, H - b, H];
      for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) {
        const sw = sx[i + 1] - sx[i], sh = sy[j + 1] - sy[j], dw = dx[i + 1] - dx[i], dh = dy[j + 1] - dy[j];
        if (sw > 0 && sh > 0 && dw > 0 && dh > 0) ctx.drawImage(im, sx[i], sy[j], sw, sh, dx[i], dy[j], dw, dh);
      }
    } else if (st === "Tile") {
      const t = p.TileSize || [1, 0, 1, 0], tw = t[0] * W + t[1], th = t[2] * H + t[3];
      const pat = ctx.createPattern(im, "repeat");
      pat.setTransform(new DOMMatrix().scale(tw / iw, th / ih));
      ctx.fillStyle = pat; ctx.fillRect(0, 0, W, H);
    } else if (st === "Fit" || st === "Crop") {
      const k = st === "Fit" ? Math.min(W / iw, H / ih) : Math.max(W / iw, H / ih);
      ctx.drawImage(im, (W - iw * k) / 2, (H - ih * k) / 2, iw * k, ih * k);
    } else ctx.drawImage(im, 0, 0, W, H);
  }
  function canvasImageLayer(n, p, grad) {
    const a = n.abs, W = Math.max(1, Math.round(a.w)), H = Math.max(1, Math.round(a.h));
    const cv = document.createElement("canvas");
    cv.width = W; cv.height = H; cv.className = "img"; cv.dataset.layer = "image";
    Object.assign(cv.style, { position: "absolute", left: "0", top: "0", width: "100%", height: "100%", pointerEvents: "none" });
    const im = new Image();
    PENDING.push(new Promise((done) => {
      im.onerror = () => done();
      im.onload = () => {
        try {
          const ctx = cv.getContext("2d");
          ctx.imageSmoothingQuality = "high";
          drawImageScaled(ctx, im, n, p, W, H);
          const d = ctx.getImageData(0, 0, W, H), px = d.data, lut = gradientLut(grad, p.ImageColor3, p.ImageTransparency);
          const ang = ((90 + ((grad && grad.Rotation) || 0)) * Math.PI) / 180, vx = Math.sin(ang), vy = -Math.cos(ang);
          const len = Math.abs(W * vx) + Math.abs(H * vy) || 1;
          for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i += 4) {
            let t = ((x + 0.5 - W / 2) * vx + (y + 0.5 - H / 2) * vy) / len + 0.5;
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            const k = Math.round(t * 1023) * 4;
            px[i] *= lut[k]; px[i + 1] *= lut[k + 1]; px[i + 2] *= lut[k + 2]; px[i + 3] *= lut[k + 3];
          }
          ctx.putImageData(d, 0, 0);
        } catch (e) { log(`Bild ${n.id}: UIGradient/ImageColor3 nicht darstellbar (${e.name}); Bild ohne Einfaerbung`); }
        done();
      };
    }));
    im.src = p.Image;
    return cv;
  }

  // Bildebene fuer ImageLabel/ImageButton: liegt ueber dem Hintergrund, unter Text und Kindern
  function imageLayer(n, p, radius) {
    const g = gradOf(n);
    if (g || String(p.ImageColor3).toUpperCase() !== "#FFFFFF") return canvasImageLayer(n, p, g);
    const img = document.createElement("div");
    img.className = "img"; img.dataset.layer = "image";
    const url = `url("${p.Image.replace(/"/g, '\\"')}")`;
    Object.assign(img.style, { position: "absolute", inset: "0", pointerEvents: "none", opacity: String(1 - p.ImageTransparency), boxSizing: "border-box" });
    if (radius) { img.style.borderRadius = radius + "px"; img.style.overflow = "hidden"; }
    if (String(p.ImageColor3).toUpperCase() !== "#FFFFFF") log(`ImageColor3 ${p.ImageColor3} auf ${n.id}: Einfaerbung im Preview nicht dargestellt`);
    if (p.ImageRectSize && (p.ImageRectSize[0] || p.ImageRectSize[1])) log(`ImageRectOffset/ImageRectSize auf ${n.id} im Preview nicht dargestellt`);
    const st = p.ScaleType || "Stretch";
    if (st === "Slice") {
      const size = IMAGE_SIZE.get(p.Image);
      const c = p.SliceCenter || [0, 0, 0, 0];
      if (!size) { log(`ScaleType Slice auf ${n.id}: Bildgroesse unbekannt (assets[].size fehlt), gestreckt`); img.style.background = `${url} center / 100% 100% no-repeat`; return img; }
      const sl = [c[1], size[0] - c[2], size[1] - c[3], c[0]].map((v) => Math.max(0, v)); // oben, rechts, unten, links
      const k = (p.SliceScale || 1) * (n.uiScale || 1);
      Object.assign(img.style, { borderStyle: "solid", borderColor: "transparent", borderWidth: sl.map((v) => v * k + "px").join(" "), borderImage: `${url} ${sl.join(" ")} fill / ${sl.map((v) => v * k + "px").join(" ")} / 0 stretch` });
    } else if (st === "Fit") img.style.background = `${url} center / contain no-repeat`;
    else if (st === "Crop") img.style.background = `${url} center / cover no-repeat`;
    else if (st === "Tile") { const t = p.TileSize || [1, 0, 1, 0]; img.style.background = `${url} 0 0 / calc(${t[0] * 100}% + ${t[1]}px) calc(${t[2] * 100}% + ${t[3]}px) repeat`; }
    else img.style.background = `${url} center / 100% 100% no-repeat`;
    return img;
  }

  function draw(root, nodes, host, env) {
    const paint = (n, clip) => {
      if (!isGui(n) || n.props.Visible === false) return;
      const p = n.props, a = n.abs;
      const el = document.createElement("div");
      el.dataset.ruiId = n.id; el.className = "rui " + n.className;
      Object.assign(el.style, { left: a.x + "px", top: a.y + "px", width: a.w + "px", height: a.h + "px" });
      if (clip) el.style.clipPath = `inset(${clip.y - a.y}px ${a.x + a.w - (clip.x + clip.w)}px ${a.y + a.h - (clip.y + clip.h)}px ${clip.x - a.x}px)`;
      const corner = childrenOf(n, "UICorner");
      let radius = 0;
      if (corner) radius = Math.min(udim(corner.CornerRadius, Math.min(a.w, a.h)), Math.min(a.w, a.h) / 2);
      const grad = gradOf(n);
      if (p.BackgroundTransparency < 1) {
        el.style.background = grad ? gradientCss(grad, p.BackgroundColor3, p.BackgroundTransparency, a.w, a.h) : rgba(p.BackgroundColor3, p.BackgroundTransparency);
        if (p.BorderSizePixel > 0 && !corner) el.style.boxShadow = `0 0 0 ${p.BorderSizePixel}px ${rgba(p.BorderColor3, p.BackgroundTransparency)}`;
      }
      if (radius) el.style.borderRadius = radius + "px";
      if (p.Rotation) el.style.transform = `rotate(${p.Rotation}deg)`;
      for (const sh of n.children.filter((c) => c.className === "UIShadow" && c.props.Enabled !== false)) {
        const s = sh.props; const m = Math.min(a.w, a.h);
        if (s.Mode === "Text") { log("UIShadow Mode=Text nicht implementiert"); continue; }
        const ox = udim([s.Offset[0], s.Offset[1]], a.w), oy = udim([s.Offset[2], s.Offset[3]], a.h);
        const sp = (udim([s.Spread[0], s.Spread[1]], a.w) + udim([s.Spread[2], s.Spread[3]], a.h)) / 2;
        el.style.boxShadow = `${ox}px ${oy}px ${udim(s.BlurRadius, m)}px ${sp}px ${rgba(s.Color, s.Transparency)}`;
        log("UIShadow als CSS box-shadow angenaehert (Unschaerfe nicht kalibriert)");
      }
      if (n.transitions && n.transitions.BackgroundColor3) el.style.transition = `background-color ${n.transitions.BackgroundColor3.time}s ease-out`;
      const shownText = n.className === "TextBox" && !p.Text ? p.PlaceholderText : p.Text;
      if (TEXT_CLASSES.has(n.className) && shownText) {
        let ts = p.TextSize;
        const tc = n.children.find((c) => c.className === "UITextSizeConstraint");
        if (tc) ts = Math.min(Math.max(ts, tc.props.MinTextSize), tc.props.MaxTextSize);
        const uis = n.uiScale || 1; ts = ts * uis;
        const f = fontFor(p.FontFace, { css: "sans-serif", substitute: true });
        if (f.substitute) log(`Font ${p.FontFace.family.split("/").pop()} durch Web-Ersatz dargestellt`);
        // Textbreite aus Studio-Metriken (font-metrics.js), falls vorhanden: Breite wie Roblox,
        // Browser-Glyphen werden per font-size (Glyphgroesse) und letter-spacing (Restbreite) angepasst.
        let weight = f.weight || WEIGHTS[p.FontFace.weight] || 400;
        const fm = OPTS.useFontMetrics !== false ? fontMetricsFor(p.FontFace) : null;
        let cssSize = ts, letterSpacing = 0;
        if (fm) {
          // UIScale: Studio misst TextBounds wie ungeskaliert * Scale, abgerundet (gemessen: 78x24 -> 75x23 bei 0.97)
          const target = uis === 1 ? robloxTextWidth(fm, ts, shownText) : Math.floor(robloxTextWidth(fm, ts / uis, shownText) * uis);
          const cal = (window.RUI_RENDER_CAL || {})[fontKey(p.FontFace)] || {};
          if (cal.weight) weight = cal.weight;
          cssSize = ts * cssScaleFor(fm, f.css, weight) * (cal.glyphScale || 1);
          const natural = canvasWidth(f.css, weight, cssSize, shownText);
          const len = Array.from(shownText).length;
          letterSpacing = len ? (target - natural) / len : 0;
          if (p.Text) TEXT_BOUNDS.set(n.id, [target, uis === 1 ? ts : Math.floor(ts)]);
        } else {
          cssSize = ts * emScaleFor(f.css, weight, p.FontFace.style === "Italic");
          if (window.RUI_FONT_METRICS && OPTS.useFontMetrics !== false) log(`Keine Studio-Metriken fuer ${fontKey(p.FontFace)}, Textbreite aus der Schrift geschaetzt`);
        }
        const isPh = shownText !== p.Text;
        const textColor = isPh ? p.PlaceholderColor3 : p.TextColor3;
        const mk = () => {
          const t = document.createElement("span");
          t.textContent = shownText;
          Object.assign(t.style, {
            fontFamily: f.css, fontWeight: weight, fontStyle: p.FontFace.style === "Italic" ? "italic" : "normal", fontSize: cssSize + "px", letterSpacing: letterSpacing + "px",
            lineHeight: ts + "px", color: rgba(textColor, p.TextTransparency), whiteSpace: p.TextWrapped ? "normal" : "pre", gridArea: "1 / 1",
          });
          if (fm) { const cal = (window.RUI_RENDER_CAL || {})[fontKey(p.FontFace)] || {}; if (cal.baselineShift) t.style.transform = `translateY(${cal.baselineShift * ts}px)`; }
          return t;
        };
        el.classList.add("tx" + p.TextXAlignment, "ty" + p.TextYAlignment);
        // UIPadding verschiebt den Text innerhalb des Objekts
        const tp = childrenOf(n, "UIPadding");
        if (tp) { const pd = padOf(n, a.w, a.h); el.style.padding = `${pd.t}px ${pd.r}px ${pd.b}px ${pd.l}px`; }
        // Ebenen in einer Grid-Zelle: Kontur (UIStroke Contextual) unten, Fuellung (ggf. UIGradient) oben
        const wrap = document.createElement("span"); wrap.className = "txt";
        const tStroke = strokesOf(n).find((c) => c.props.ApplyStrokeMode !== "Border");
        if (tStroke) {
          const sp = tStroke.props; const s = mk(); const th = sp.Thickness * (n.uiScale || 1);
          const sg = gradOf(tStroke);
          const col = rgba(sp.Color, sp.Transparency);
          if (sg) log("UIGradient auf Text-Kontur als Einzelfarbe dargestellt");
          Object.assign(s.style, { color: col, textShadow: strokeShadow(th, col) });
          s.setAttribute("aria-hidden", "true"); s.dataset.layer = "stroke";
          wrap.appendChild(s);
        }
        const fill = mk();
        if (grad) {
          Object.assign(fill.style, { backgroundImage: gradientCss(grad, textColor, p.TextTransparency, a.w, a.h), color: "transparent" });
          fill.style.webkitBackgroundClip = "text"; fill.style.backgroundClip = "text";
        }
        wrap.appendChild(fill);
        el.appendChild(wrap);
      }
      if ((n.className === "ImageLabel" || n.className === "ImageButton") && p.Image) {
        const loadable = !/^rbxasset/.test(p.Image); // http(s), /pfad, data:, file: oder relativer Vorschau-Pfad
        if (!loadable) log(`Bild ${p.Image} kann im Browser nicht geladen werden (kein Asset-Proxy)`);
        else if (p.ImageTransparency < 1) el.insertBefore(imageLayer(n, p, radius), el.firstChild);
      } else if ((n.className === "ImageLabel" || n.className === "ImageButton") && n.src.properties && n.src.properties.Image && n.src.properties.Image.asset) {
        log(`Bild-Asset ${n.src.properties.Image.asset} ist nur lokal (kein Upload, keine URI): leer wie in Studio`);
      }
      if (n.className === "ViewportFrame") log("ViewportFrame: 3D-Inhalt (WorldModel/Camera) im Preview nicht dargestellt");
      // Hover/Press fuer GuiState-Selektoren
      if (n.className === "TextButton" || n.className === "ImageButton") {
        el.addEventListener("pointerenter", () => { env.hover.add(n.id); env.rerender(); });
        el.addEventListener("pointerleave", () => { env.hover.delete(n.id); env.press.delete(n.id); env.rerender(); });
        el.addEventListener("pointerdown", () => { env.press.add(n.id); env.rerender(); });
        el.addEventListener("pointerup", () => { env.press.delete(n.id); env.rerender(); });
      }
      host.appendChild(el);
      // UIStroke (Border): als Ring ausserhalb der Kontur
      for (const s of strokesOf(n)) {
        const sp = s.props; const th = sp.Thickness * (n.uiScale || 1);
        if (sp.ApplyStrokeMode !== "Border" && TEXT_CLASSES.has(n.className)) continue; // Text-Kontur oben
        const out = sp.BorderStrokePosition === "Inner" ? 0 : sp.BorderStrokePosition === "Center" ? th / 2 : th;
        const ring = document.createElement("div");
        ring.className = "rui stroke"; ring.dataset.ruiId = s.id;
        Object.assign(ring.style, { left: a.x - out + "px", top: a.y - out + "px", width: a.w + 2 * out + "px", height: a.h + 2 * out + "px", padding: th + "px", borderRadius: (radius ? Math.max(0, radius + out) : 0) + "px" });
        if (p.Rotation) ring.style.transform = `rotate(${p.Rotation}deg)`;
        if (clip) { const rx = a.x - out, ry = a.y - out, rw = a.w + 2 * out, rh = a.h + 2 * out; ring.style.clipPath = `inset(${clip.y - ry}px ${rx + rw - (clip.x + clip.w)}px ${ry + rh - (clip.y + clip.h)}px ${clip.x - rx}px)`; }
        const g = s.children.find((c) => c.className === "UIGradient");
        if (g && g.props.Color) {
          const stops = g.props.Color.map((k) => `${rgba(mulHex(sp.Color, k.c), sp.Transparency)} ${k.t * 100}%`).join(",");
          ring.style.background = `linear-gradient(${90 + (g.props.Rotation || 0)}deg, ${stops})`;
        } else ring.style.background = rgba(sp.Color, sp.Transparency);
        host.appendChild(ring);
      }
      if (n.children.some((c) => c.className === "ParticleEmitter2D")) log("ParticleEmitter2D (Beta) im Preview nicht dargestellt");
      if (n.children.some((c) => c.className === "UIAspectRatioConstraint")) log("UIAspectRatioConstraint nicht implementiert");
      let childClip = clip;
      if (p.ClipsDescendants) {
        const r = { x: a.x, y: a.y, w: a.w, h: a.h };
        childClip = clip ? intersect(clip, r) : r;
      }
      const kids = n.children.filter(isGui).slice().sort((x, y) => x.props.ZIndex - y.props.ZIndex);
      kids.forEach((k) => paint(k, childClip));
      if (n.className === "ScrollingFrame" && n.canvas.h > a.h + 0.5) {
        const bar = document.createElement("div");
        bar.className = "rui scrollbar";
        const t = p.ScrollBarThickness;
        Object.assign(bar.style, { left: a.x + a.w - t + "px", top: a.y + "px", width: t + "px", height: (a.h * a.h) / n.canvas.h + "px", background: rgba(p.ScrollBarImageColor3, p.ScrollBarImageTransparency), borderRadius: t / 2 + "px", opacity: 0.55 });
        log("Scrollbar nur angenaehert (Roblox zeichnet scroll-top/middle/bottom.png-Texturen)");
        host.appendChild(bar);
      }
    };
    root.children.forEach((c) => paint(c, null));
  }
  const intersect = (a, b) => { const x = Math.max(a.x, b.x), y = Math.max(a.y, b.y); return { x, y, w: Math.min(a.x + a.w, b.x + b.w) - x, h: Math.min(a.y + a.h, b.y + b.h) - y }; };

  // ---------- CoreGui (Play-Modus), in Studio 0.749 gemessen (e2e/studio/measure-coregui.luau) ----------
  // Koordinaten im sicheren Viewport (W x H, ohne Notch). Topbar-Inset 58 px auf allen Geraeten.
  const TOPBAR_H = 58;
  function screenInsetsRect(kind, W, H, notch) {
    switch (kind) {
      case "None": return { x: -notch, y: 0, w: W + 2 * notch, h: H };
      case "DeviceSafeInsets": return { x: 0, y: 0, w: W, h: H };
      case "TopbarSafeInsets": return { x: 164, y: 0, w: W - 164, h: TOPBAR_H };
      default: return { x: 0, y: TOPBAR_H, w: W, h: H - TOPBAR_H }; // CoreUISafeInsets (Default einer ScreenGui)
    }
  }
  function coreGuiZones(W, H, touch) {
    const z = [
      { id: "topbar-reserved", kind: "reserved", label: "Roblox-Menue + Unibar", x: 0, y: 0, w: 164, h: TOPBAR_H },
      { id: "topbar-menu", kind: "button", label: "Menue", x: 16, y: 12, w: 44, h: 44, round: true },
      { id: "topbar-unibar", kind: "button", label: "Chat / Unibar", x: 68, y: 12, w: 96, h: 44, round: true },
      { id: "topbar-healthbar", kind: "optional", label: "Lebensleiste (nur bei Schaden)", x: W - 141, y: 12, w: 125, h: 44 },
      { id: "chat-window", kind: "optional", label: "Chatfenster", x: 8, y: TOPBAR_H + 4, w: Math.min(0.4 * W, 475), h: 0.25 * (H - TOPBAR_H) },
    ];
    if (touch) {
      const ty = TOPBAR_H + (H - TOPBAR_H) / 3;
      z.push({ id: "touch-thumbstick", kind: "reserved", label: "Thumbstick-Bereich", x: 0, y: ty, w: 0.4 * W, h: H - ty });
      const small = Math.min(W, H) <= 500, s = small ? 70 : 120;
      z.push({ id: "touch-jump", kind: "reserved", label: "Sprung-Button", x: W - (1.5 * s - 10), y: small ? H - s - 20 : H - 1.75 * s, w: s, h: s, round: true });
    }
    return z;
  }
  const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  function drawZones(host, zones, dx) {
    for (const z of zones) {
      const el = document.createElement("div");
      el.className = "rui zone zone-" + z.kind; el.dataset.zone = z.id; el.title = z.label;
      Object.assign(el.style, { left: z.x + dx + "px", top: z.y + "px", width: z.w + "px", height: z.h + "px", borderRadius: z.round ? z.h / 2 + "px" : "0" });
      const t = document.createElement("span"); t.textContent = z.label; el.appendChild(t);
      host.appendChild(el);
    }
  }


  // ---------- Pipeline ----------
  // Ein Dokument hat entweder root (eine ScreenGui) oder screens[] (mehrere ScreenGuis, Schema v2.0.2).
  // Jede ScreenGui wird fuer sich gestylt und gelayoutet (eigener StyleLink, eigene ScreenInsets),
  // gezeichnet wird nach DisplayOrder (bei Gleichstand in Dokumentreihenfolge).
  const SUPPORTED = ["StyleQuery", "UISizeConstraint", "UIListLayout", "UIGridLayout", "UIPadding", "UICorner", "UIStroke", "UIGradient", "UITextSizeConstraint", "UIScale", "ParticleEmitter2D", "ScreenGui", "UIShadow", "LocalScript", "UIAspectRatioConstraint"];
  function render(doc, host, opts) {
    PENDING = [];
    OPTS = opts; LOG.length = 0; TEXT_BOUNDS.clear();
    const ctx = makeCtx(doc);
    const screenDocs = doc.screens || (doc.root ? [doc.root] : []);
    if (!screenDocs.length) log("Dokument hat weder root noch screens");
    // services: nur GuiService.TouchControlsEnabled wirkt auf die Vorschau (blendet die Touch-Zonen aus)
    const gs = (doc.services && doc.services.GuiService) || {};
    const touchControls = gs.TouchControlsEnabled === undefined ? true : decode(ctx, gs.TouchControlsEnabled, {}) !== false;
    for (const [svc, props] of Object.entries(doc.services || {})) for (const k of Object.keys(props)) {
      if (!(svc === "GuiService" && k === "TouchControlsEnabled")) log(`services.${svc}.${k} wird in der Vorschau nicht nachgebildet`);
    }
    const env = opts.env || { hover: new Set(), press: new Set(), activeQueries: new Set(), missingQueries: new Set(), preferredInput: opts.preferredInput || "KeyboardAndMouse" };
    if (opts.pressIds) opts.pressIds.forEach((id) => env.press.add(id));
    env.missingQueries = new Set();
    // Play-Vorschau: ScreenInsets je ScreenGui wie in Studio; Edit-Vorschau: ganzer Viewport
    const notch = opts.play ? opts.notch || 0 : 0;
    const W = opts.width - 2 * notch, H = opts.height;
    const screens = []; const nodes = []; let rounds = 0;
    screenDocs.forEach((sd, index) => {
      const sNodes = [];
      ctx.linkedSheet = sd.styleLink;
      const root = buildTree(ctx, sd, null, {}, "", sNodes);
      const rules = []; collectRules(ctx, ctx.linkedSheet, rules);
      const sgInsets = root.explicit.ScreenInsets || "CoreUISafeInsets";
      const rootRect = opts.play ? screenInsetsRect(sgInsets, W, H, notch) : { x: 0, y: opts.insetTop || 0, w: opts.width, h: opts.height - (opts.insetTop || 0) };
      if (notch) rootRect.x += notch;
      // Style <-> Layout im Wechsel bis stabil, max. 3 Runden (StyleQuery)
      let r = 0;
      do {
        applyStyles(ctx, sNodes, rules, env);
        sNodes.forEach((n) => { if (isGui(n) && n.props.Visible === undefined) n.props.Visible = true; });
        root.abs = rootRect;
        layoutNode(root);
        r++;
      } while (evalQueries(sNodes, env) && r < 3);
      if (r >= 3) log(`StyleQuery schwingt (${sd.name || sd.id})`);
      rounds = Math.max(rounds, r);
      const enabled = root.explicit.Enabled !== false;
      screens.push({ root, nodes: sNodes, index, enabled, displayOrder: root.explicit.DisplayOrder || 0, insets: sgInsets, linkedSheet: ctx.linkedSheet });
      nodes.push(...sNodes);
    });
    const allQ = new Set(nodes.filter((n) => n.className === "StyleQuery").map((n) => n.name));
    env.missingQueries.forEach((q) => !allQ.has(q) && log(`Selektor verweist auf StyleQuery @${q}, die im Baum fehlt (Regel greift nie)`));
    for (const n of nodes) if (!SUPPORTED.includes(n.className) && !isGui(n)) log(`Klasse ${n.className} nicht unterstuetzt`);
    const seenIds = new Set();
    for (const n of nodes) { if (seenIds.has(n.id)) log(`id ${n.id} kommt mehrfach vor`); seenIds.add(n.id); }
    env.rerender = () => render(doc, host, Object.assign({}, opts, { env }));
    host.innerHTML = "";
    const order = screens.slice().sort((a, b) => a.displayOrder - b.displayOrder || a.index - b.index);
    for (const s of order) if (s.enabled) draw(s.root, s.nodes, host, env);
    let zones = [];
    const visibleNodes = screens.filter((s) => s.enabled).flatMap((s) => s.nodes);
    if (opts.play) {
      const touch = opts.touch || env.preferredInput === "Touch";
      if (touch && !touchControls) log("Touch-Steuerung per GuiService.TouchControlsEnabled = false ausgeblendet, keine Thumbstick-/Sprung-Zonen");
      zones = coreGuiZones(W, H, touch && touchControls);
      // Vollbild-Menue: Erweiterung rui.coregui blendet Chat / Touch-Steuerung aus, solange die UI offen ist
      const cg = (doc.extensions && doc.extensions["rui.coregui"]) || {};
      const off = new Set(cg.disableCoreGui || []);
      const hidden = (z) => (off.has("Chat") && z.id === "chat-window") || (off.has("Health") && z.id === "topbar-healthbar") || (cg.touchControls === false && z.id.startsWith("touch-"));
      zones.filter(hidden).forEach((z) => log(`CoreGui-Zone ${z.id} ausgeblendet (rui.coregui)`));
      zones = zones.filter((z) => !hidden(z));
      if (opts.zones) drawZones(host, zones, notch);
      // Interaktive Elemente in Sperrzonen melden
      for (const n of visibleNodes) {
        if (!["TextButton", "ImageButton", "TextBox"].includes(n.className) || !n.abs || n.props.Visible === false) continue;
        // sichtbarer Teil: mit allen clippenden Vorfahren schneiden (z. B. ScrollingFrame)
        let vis = { x: n.abs.x, y: n.abs.y, w: n.abs.w, h: n.abs.h };
        for (let p = n.parent; p; p = p.parent) if (p.abs && p.props && p.props.ClipsDescendants) vis = intersect(vis, p.abs);
        if (vis.w <= 0 || vis.h <= 0) continue;
        const r = { x: vis.x - notch, y: vis.y, w: vis.w, h: vis.h };
        for (const z of zones) if (z.kind !== "button" && overlaps(r, z)) log(`${n.id} liegt in CoreGui-Zone ${z.id} (${z.label})` + (z.kind === "optional" ? " [nur Hinweis]" : ""));
      }
    }
    // Layout-JSON fuer die Verification Engine (gleiche Felder wie Studio-Messung)
    const layout = [];
    for (const s of screens) for (const n of s.nodes.filter(isGui)) {
      const p = n.props;
      const e = { id: n.id, class: n.className, screen: s.root.id, x: n.abs.x - notch, y: n.abs.y, w: n.abs.w, h: n.abs.h, bg: p.BackgroundColor3.slice(1).toLowerCase(), bgT: p.BackgroundTransparency };
      if (!s.enabled) e.screenEnabled = false;
      if (TEXT_CLASSES.has(n.className)) {
        const span = host.querySelector(`[data-rui-id="${CSS.escape(n.id)}"] span`);
        e.text = p.Text; e.textSize = p.TextSize; e.textColor = p.TextColor3.slice(1).toLowerCase(); e.font = p.FontFace.family; e.weight = p.FontFace.weight;
        if (TEXT_BOUNDS.has(n.id)) { [e.tbW, e.tbH] = TEXT_BOUNDS.get(n.id); e.tbSource = "studio-metrics"; }
        else if (span) { const r = span.getBoundingClientRect(); e.tbW = Math.round(r.width); e.tbH = Math.round(r.height); e.tbSource = "browser"; }
        else if (p.Text) { const tb = textBoundsOf(n); e.tbW = tb.w; e.tbH = tb.h; e.tbSource = "layout (nicht gezeichnet)"; } else { e.tbW = 0; e.tbH = 0; }
      }
      if (n.className === "ScrollingFrame") e.canvasH = n.canvas.h;
      const corner = childrenOf(n, "UICorner"); if (corner) e.corner = corner.CornerRadius.join(", ");
      layout.push(e);
    }
    // Oberstes Element am Mittelpunkt (wie GetGuiObjectsAtPosition in Studio, Issue #9 Schritt 4)
    if (host.isConnected && typeof document.elementsFromPoint === "function") {
      const known = new Set(layout.map((e) => e.id));
      const hr = host.getBoundingClientRect();
      const sc = host.offsetWidth ? hr.width / host.offsetWidth : 1;
      for (const e of layout) {
        if (e.w <= 0 || e.h <= 0 || e.screenEnabled === false) continue;
        const cx = hr.left + (e.x + notch + e.w / 2) * sc, cy = hr.top + (e.y + e.h / 2) * sc;
        for (const el of document.elementsFromPoint(cx, cy)) {
          let a = el.closest ? el.closest("[data-rui-id]") : null;
          while (a && !known.has(a.dataset.ruiId)) a = a.parentElement && a.parentElement.closest("[data-rui-id]");
          if (a) { e.top = a.dataset.ruiId; break; }
        }
      }
    }
    // Stufe 12: abgeschnittene Texte melden (bei langen Texten oder groesserer Schrift)
    if (OPTS.pseudo || OPTS.textScale) {
      for (const e of layout) {
        if (e.text === undefined || !e.text || e.screenEnabled === false || e.w <= 0) continue;
        const nd = nodes.find((n) => n.id === e.id);
        if (!nd || nd.props.TextScaled || nd.props.Visible === false) continue;
        const pad = padOf(nd, e.w, e.h);
        const iw = e.w - pad.l - pad.r, ih = e.h - pad.t - pad.b;
        const tooWide = !nd.props.TextWrapped && e.tbW > iw + 1;
        const tooHigh = nd.props.TextWrapped && Math.ceil(e.tbW / Math.max(1, iw)) * e.textSize * 1.15 > ih + 1;
        if (tooWide || tooHigh) log(`Text abgeschnitten: ${e.id} (${tooWide ? "zu breit" : "zu hoch"}, ${Math.round(e.tbW)} px Text in ${Math.round(iw)} px)`);
      }
    }
    applyVision(host);
    const activeQ = [...env.activeQueries];
    window.__rui = {
      layout, log: LOG.slice(), activeQueries: activeQ, rounds, zones, touchControls,
      screens: screens.map((s) => ({ id: s.root.id, name: s.root.name, displayOrder: s.displayOrder, screenInsets: s.insets, enabled: s.enabled, styleLink: s.linkedSheet })),
      screenInsets: opts.play ? Object.fromEntries(["None", "DeviceSafeInsets", "CoreUISafeInsets", "TopbarSafeInsets"].map((k) => [k, screenInsetsRect(k, W, H, notch)])) : null,
    };
    return window.__rui;
  }
  // Laedt die Web-Schriften, die ein Dokument braucht (Google Fonts, je Familie ein Stylesheet mit allen Schnitten
  // aus roblox-fonts.js), und wartet, bis jeder benutzte Schnitt bereit ist. Vor render() aufrufen.
  const FONT_LINKS = new Set();
  async function ensureFonts(doc) {
    const T = window.RUI_ROBLOX_FONTS || {};
    const used = new Map();
    (function walk(n) {
      if (!n || typeof n !== "object") return;
      if (Array.isArray(n)) { n.forEach(walk); return; }
      if (n.$type === "Font" && n.family) used.set(n.family + "|" + (n.weight || "Regular") + "|" + (n.style || "Normal"), n);
      for (const k in n) if (n[k] && typeof n[k] === "object") walk(n[k]);
    })(doc);
    const loads = [];
    for (const ff of used.values()) {
      const t = T[ff.family];
      const w = WEIGHTS[ff.weight] || 400; const it = ff.style === "Italic";
      const loc = window.RUI_LOCAL_FONTS || {};
      if (loc[ff.family + "|" + w + (it ? "|italic" : "")] || (!it && loc[ff.family + "|" + w])) continue;
      const css = t && (t.css || t.substitute);
      if (t && css && !FONT_LINKS.has(css)) {
        FONT_LINKS.add(css);
        const src = (T[Object.keys(T).find((k) => T[k].css === css)] || t);
        const faces = (t.css ? t.faces : src.faces) || [[400, "normal"]];
        const hasIt = faces.some((f) => f[1] === "italic");
        const spec = faces.map((f) => (hasIt ? (f[1] === "italic" ? "1," : "0,") : "") + f[0]).sort().join(";");
        const link = document.createElement("link"); link.rel = "stylesheet";
        link.href = `https://fonts.googleapis.com/css2?family=${css.replace(/ /g, "+")}:${hasIt ? "ital," : ""}wght@${spec}&display=block`;
        loads.push(new Promise((ok) => { link.onload = link.onerror = ok; document.head.appendChild(link); }));
      }
    }
    await Promise.all(loads);
    const faces = [];
    for (const ff of used.values()) {
      const f = fontFor(ff, null); if (!f) continue;
      faces.push(document.fonts.load(`${ff.style === "Italic" ? "italic " : ""}${WEIGHTS[ff.weight] || 400} 40px ${f.css}`).catch(() => null));
    }
    await Promise.all(faces);
  }
  // settled(): wartet, bis nachtraeglich gezeichnete Bildebenen (Verlauf/Einfaerbung auf Bildern) fertig sind
  window.RobloxUIRenderer = { render, ensureFonts, settled: () => Promise.all(PENDING) };
})();
