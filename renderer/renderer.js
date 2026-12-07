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
  let OPTS = {};
  const log = (m) => { if (!LOG.includes(m)) LOG.push(m); };

  // ---------- Roblox-Defaults (Studio 0.749, nur was wir brauchen) ----------
  const GUI_CLASSES = new Set(["Frame", "TextLabel", "TextButton", "ImageLabel", "ImageButton", "ScrollingFrame", "TextBox", "CanvasGroup"]);
  const TEXT_CLASSES = new Set(["TextLabel", "TextButton", "TextBox"]);
  const DEFAULTS = {
    _gui: {
      Size: [0, 100, 0, 100], Position: [0, 0, 0, 0], AnchorPoint: [0, 0],
      BackgroundColor3: "#A3A2A5", BackgroundTransparency: 0, BorderSizePixel: 1, BorderColor3: "#1B2A35",
      Visible: true, ZIndex: 1, LayoutOrder: 0, AutomaticSize: "None", ClipsDescendants: false,
    },
    _text: {
      Text: "Label", TextSize: 14, TextColor3: "#1B2A35", TextTransparency: 0,
      FontFace: { family: "rbxasset://fonts/families/LegacyArial.json", weight: "Regular" },
      TextXAlignment: "Center", TextYAlignment: "Center", TextWrapped: false, TextScaled: false,
    },
    TextButton: { Text: "Button" },
    ScrollingFrame: { ClipsDescendants: true, ScrollBarThickness: 12, CanvasSize: [0, 0, 2, 0], AutomaticCanvasSize: "None", ScrollBarImageColor3: "#FFFFFF", ScrollBarImageTransparency: 0 },
    UIListLayout: { FillDirection: "Vertical", Padding: [0, 0], SortOrder: "Name", HorizontalAlignment: "Left", VerticalAlignment: "Top" },
    UIGridLayout: { CellSize: [0, 100, 0, 100], CellPadding: [0, 5, 0, 5], FillDirection: "Horizontal", SortOrder: "Name", // Instance.new-Default in Studio 0.749 gemessen
      StartCorner: "TopLeft", HorizontalAlignment: "Left", VerticalAlignment: "Top", FillDirectionMaxCells: 0 },
    UIPadding: { PaddingTop: [0, 0], PaddingBottom: [0, 0], PaddingLeft: [0, 0], PaddingRight: [0, 0] },
    UICorner: { CornerRadius: [0, 8] },
    UIStroke: { Thickness: 1, Color: "#000000", Transparency: 0, ApplyStrokeMode: "Contextual", BorderStrokePosition: "Outer" },
    UIGradient: { Rotation: 0, Offset: [0, 0], Enabled: true },
    UISizeConstraint: { MinSize: [0, 0], MaxSize: [Infinity, Infinity] },
    UITextSizeConstraint: { MinTextSize: 1, MaxTextSize: 100 },
    UIScale: { Scale: 1 },
  };
  function defaultsFor(cls) {
    let d = {};
    if (GUI_CLASSES.has(cls)) Object.assign(d, DEFAULTS._gui);
    if (TEXT_CLASSES.has(cls)) Object.assign(d, DEFAULTS._text);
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
      case "UDim2": case "UDim": case "Vector2": case "NumberRange": return v.value.slice();
      case "Color3": return v.value;
      case "Enum": return v.value;
      case "Font": return { family: v.family, weight: v.weight || "Regular", style: v.style || "Normal" };
      case "Content": if (v.uri) return v.uri; if (v.asset) { const a = ctx.assets[v.asset]; return (a && a.source && a.source.uri) || ""; } return "";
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
        buildTree(ctx, Object.assign({}, nd, { repeat: undefined }), parent, sub, `${suffix}[${key}]`, out);
      });
      return;
    }
    const node = {
      id: nd.id + suffix, className: nd.className, name: nd.name || nd.className,
      tags: nd.tags || [], parent, children: [], explicit: {}, scope, src: nd, conditions: nd.conditions,
    };
    for (const [k, v] of Object.entries(nd.properties || {})) node.explicit[k] = decode(ctx, v, scope);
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
  }

  // ---------- Layout ----------
  const udim = (u, base) => u[0] * base + u[1];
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
    let w = s[0] * base.w + s[1], h = s[2] * base.h + s[3];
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
    const list = n.children.find((c) => c.className === "UIListLayout");
    const grid = n.children.find((c) => c.className === "UIGridLayout");
    // 1. Groessen
    for (const k of kids) { const s = sizeOf(k, base); k.abs = { x: 0, y: 0, w: s.w, h: s.h }; }
    // 2. Positionen
    if (grid) {
      const g = grid.props;
      const cw = udim([g.CellSize[0], g.CellSize[1]], base.w), ch = udim([g.CellSize[2], g.CellSize[3]], base.h);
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
      let cur = 0;
      sortLayout(kids, l.SortOrder).forEach((k) => {
        if (vertical) {
          const off = l.HorizontalAlignment === "Center" ? (base.w - k.abs.w) / 2 : l.HorizontalAlignment === "Right" ? base.w - k.abs.w : 0;
          k.abs.x = base.x + off; k.abs.y = base.y + cur; cur += k.abs.h + pad;
        } else {
          const off = l.VerticalAlignment === "Center" ? (base.h - k.abs.h) / 2 : l.VerticalAlignment === "Bottom" ? base.h - k.abs.h : 0;
          k.abs.y = base.y + off; k.abs.x = base.x + cur; cur += k.abs.w + pad;
        }
      });
      n.contentSize = { w: vertical ? base.w : Math.max(0, cur - pad), h: vertical ? Math.max(0, cur - pad) : base.h };
    } else {
      for (const k of kids) {
        const p = k.props.Position, a = k.props.AnchorPoint;
        k.abs.x = base.x + p[0] * base.w + p[1] - a[0] * k.abs.w;
        k.abs.y = base.y + p[2] * base.h + p[3] - a[1] * k.abs.h;
      }
    }
    // 3. Rekursion (ScrollingFrame: Canvas bestimmen)
    for (const k of kids) {
      if (k.className === "ScrollingFrame") {
        const cs = k.props.CanvasSize;
        // Canvas ist mindestens so gross wie das Fenster (AbsoluteCanvasSize in Studio gemessen)
        k.canvas = { w: Math.max(udim([cs[0], cs[1]], k.abs.w), k.abs.w), h: Math.max(udim([cs[2], cs[3]], k.abs.h), k.abs.h) };
        k.scroll = 0;
      }
      layoutNode(k);
      // AutomaticSize Y: nach Inhalt wachsen (Size wirkt als Minimum)
      if (k.props.AutomaticSize === "Y" || k.props.AutomaticSize === "XY") {
        const ext = k.contentSize ? k.contentSize.h : 0;
        const pad = childrenOf(k, "UIPadding");
        const extra = pad ? udim(pad.PaddingTop, k.abs.h) + udim(pad.PaddingBottom, k.abs.h) : 0;
        if (ext + extra > k.abs.h) { k.abs.h = ext + extra; layoutNode(k); }
      }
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
  };
  const WEIGHTS = { Thin: 100, ExtraLight: 200, Light: 300, Regular: 400, Medium: 500, SemiBold: 600, Bold: 700, ExtraBold: 800, Heavy: 900 };
  const hexToRgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const rgba = (h, transp) => { const [r, g, b] = hexToRgb(h); return `rgba(${r},${g},${b},${1 - (transp || 0)})`; };
  const mulHex = (a, b) => { const x = hexToRgb(a), y = hexToRgb(b); return "#" + x.map((v, i) => Math.round((v * y[i]) / 255).toString(16).padStart(2, "0")).join(""); };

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
      if (p.BackgroundTransparency < 1) {
        el.style.background = rgba(p.BackgroundColor3, p.BackgroundTransparency);
        if (p.BorderSizePixel > 0 && !corner) el.style.boxShadow = `0 0 0 ${p.BorderSizePixel}px ${rgba(p.BorderColor3, p.BackgroundTransparency)}`;
      }
      if (radius) el.style.borderRadius = radius + "px";
      if (n.transitions && n.transitions.BackgroundColor3) el.style.transition = `background-color ${n.transitions.BackgroundColor3.time}s ease-out`;
      if (TEXT_CLASSES.has(n.className) && p.Text) {
        let ts = p.TextSize;
        const tc = n.children.find((c) => c.className === "UITextSizeConstraint");
        if (tc) ts = Math.min(Math.max(ts, tc.props.MinTextSize), tc.props.MaxTextSize);
        const uis = n.uiScale || 1; ts = ts * uis;
        const f = FONT_MAP[p.FontFace.family] || { css: "sans-serif", substitute: true };
        if (f.substitute) log(`Font ${p.FontFace.family.split("/").pop()} durch Web-Ersatz dargestellt`);
        // Textbreite aus Studio-Metriken (font-metrics.js), falls vorhanden: Breite wie Roblox,
        // Browser-Glyphen werden per font-size (Glyphgroesse) und letter-spacing (Restbreite) angepasst.
        let weight = WEIGHTS[p.FontFace.weight] || 400;
        const fm = OPTS.useFontMetrics !== false ? fontMetricsFor(p.FontFace) : null;
        let cssSize = ts, letterSpacing = 0;
        if (fm) {
          // UIScale: Studio misst TextBounds wie ungeskaliert * Scale, abgerundet (gemessen: 78x24 -> 75x23 bei 0.97)
          const target = uis === 1 ? robloxTextWidth(fm, ts, p.Text) : Math.floor(robloxTextWidth(fm, ts / uis, p.Text) * uis);
          const cal = (window.RUI_RENDER_CAL || {})[fontKey(p.FontFace)] || {};
          if (cal.weight) weight = cal.weight;
          cssSize = ts * cssScaleFor(fm, f.css, weight) * (cal.glyphScale || 1);
          const natural = canvasWidth(f.css, weight, cssSize, p.Text);
          const len = Array.from(p.Text).length;
          letterSpacing = len ? (target - natural) / len : 0;
          TEXT_BOUNDS.set(n.id, [target, uis === 1 ? ts : Math.floor(ts)]);
        } else if (window.RUI_FONT_METRICS && OPTS.useFontMetrics !== false) {
          log(`Keine Studio-Metriken fuer ${fontKey(p.FontFace)}, Textbreite nur geschaetzt`);
        }
        const t = document.createElement("span");
        t.textContent = p.Text;
        Object.assign(t.style, {
          fontFamily: f.css, fontWeight: weight, fontSize: cssSize + "px", letterSpacing: letterSpacing + "px",
          lineHeight: ts + "px", color: rgba(p.TextColor3, p.TextTransparency), whiteSpace: p.TextWrapped ? "normal" : "pre",
        });
        if (fm) { const cal = (window.RUI_RENDER_CAL || {})[fontKey(p.FontFace)] || {}; if (cal.baselineShift) t.style.transform = `translateY(${cal.baselineShift * ts}px)`; }
        el.classList.add("tx" + p.TextXAlignment, "ty" + p.TextYAlignment);
        el.appendChild(t);
      }
      if ((n.className === "ImageLabel" || n.className === "ImageButton") && p.Image) {
        if (!/^https?:/.test(p.Image)) log(`Bild ${p.Image} kann im Browser nicht geladen werden (kein Asset-Proxy)`);
      }
      // Hover/Press fuer GuiState-Selektoren
      if (n.className === "TextButton" || n.className === "ImageButton") {
        el.addEventListener("pointerenter", () => { env.hover.add(n.id); env.rerender(); });
        el.addEventListener("pointerleave", () => { env.hover.delete(n.id); env.press.delete(n.id); env.rerender(); });
        el.addEventListener("pointerdown", () => { env.press.add(n.id); env.rerender(); });
        el.addEventListener("pointerup", () => { env.press.delete(n.id); env.rerender(); });
      }
      host.appendChild(el);
      // UIStroke (Border): als Ring ausserhalb der Kontur
      for (const s of n.children.filter((c) => c.className === "UIStroke")) {
        const sp = s.props; const th = sp.Thickness;
        if (sp.ApplyStrokeMode !== "Border" && TEXT_CLASSES.has(n.className)) { log("Text-Stroke (Contextual) nicht implementiert"); continue; }
        const ring = document.createElement("div");
        ring.className = "rui stroke"; ring.dataset.ruiId = s.id;
        Object.assign(ring.style, { left: a.x - th + "px", top: a.y - th + "px", width: a.w + 2 * th + "px", height: a.h + 2 * th + "px", padding: th + "px", borderRadius: (radius ? radius + th : 0) + "px" });
        const g = s.children.find((c) => c.className === "UIGradient");
        if (g && g.props.Color) {
          const stops = g.props.Color.map((k) => `${rgba(mulHex(sp.Color, k.c), sp.Transparency)} ${k.t * 100}%`).join(",");
          ring.style.background = `linear-gradient(${90 + (g.props.Rotation || 0)}deg, ${stops})`;
        } else ring.style.background = rgba(sp.Color, sp.Transparency);
        host.appendChild(ring);
      }
      if (n.children.some((c) => c.className === "ParticleEmitter2D")) log("ParticleEmitter2D (Beta) im Preview nicht dargestellt");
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
  const SUPPORTED = ["StyleQuery", "UISizeConstraint", "UIListLayout", "UIGridLayout", "UIPadding", "UICorner", "UIStroke", "UIGradient", "UITextSizeConstraint", "UIScale", "ParticleEmitter2D", "ScreenGui"];
  function render(doc, host, opts) {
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
        else if (span) { const r = span.getBoundingClientRect(); e.tbW = Math.round(r.width); e.tbH = Math.round(r.height); e.tbSource = "browser"; } else { e.tbW = 0; e.tbH = 0; }
      }
      if (n.className === "ScrollingFrame") e.canvasH = n.canvas.h;
      const corner = childrenOf(n, "UICorner"); if (corner) e.corner = corner.CornerRadius.join(", ");
      layout.push(e);
    }
    const activeQ = [...env.activeQueries];
    window.__rui = {
      layout, log: LOG.slice(), activeQueries: activeQ, rounds, zones, touchControls,
      screens: screens.map((s) => ({ id: s.root.id, name: s.root.name, displayOrder: s.displayOrder, screenInsets: s.insets, enabled: s.enabled, styleLink: s.linkedSheet })),
      screenInsets: opts.play ? Object.fromEntries(["None", "DeviceSafeInsets", "CoreUISafeInsets", "TopbarSafeInsets"].map((k) => [k, screenInsetsRect(k, W, H, notch)])) : null,
    };
    return window.__rui;
  }
  window.RobloxUIRenderer = { render };
})();
