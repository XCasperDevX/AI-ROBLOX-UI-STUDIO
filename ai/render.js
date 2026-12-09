// Rendert ein Roblox UI Document mit dem Browser-Renderer (renderer/) als PNG.
// Wird von ai/rui_core.py aufgerufen, kann aber auch direkt laufen:
//
//   node ai/render.js <dokument.json> <shots.json>
//
// shots.json: [{ "out": "x.png", "w": 1920, "h": 1080, "theme": "theme-light", "input": "Touch",
//                "play": true, "zones": true, "press": "buy-btn",
//                "pseudo": true, "textScale": 1.3, "vision": "deuteranopia" }, ...]
// Ausgabe (stdout): JSON mit Renderer-Hinweisen und aktiven StyleQueries pro Bild.
//
// Braucht playwright-core (e2e/node_modules oder global) und Chrome/Chromium
// (CHROME_PATH, sonst installiertes Chrome, sonst Playwright-Chromium).
const fs = require("fs");
const os = require("os");
const path = require("path");
const url = require("url");

const ROOT = path.resolve(__dirname, "..");

function loadPlaywright() {
  const tries = [
    path.join(ROOT, "e2e", "node_modules", "playwright-core"),
    path.join(ROOT, "ai", "node_modules", "playwright-core"),
    "playwright-core",
    "playwright",
  ];
  for (const t of tries) {
    try { return require(t); } catch { /* weiter */ }
  }
  throw new Error("playwright-core fehlt. Einmal ausfuehren: cd e2e && npm install");
}

function chromeCandidates() {
  const list = [];
  if (process.env.CHROME_PATH) list.push(process.env.CHROME_PATH);
  if (process.platform === "win32") {
    for (const base of [process.env["PROGRAMFILES"], process.env["PROGRAMFILES(X86)"], process.env.LOCALAPPDATA]) {
      if (!base) continue;
      list.push(path.join(base, "Google", "Chrome", "Application", "chrome.exe"));
      list.push(path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"));
    }
  } else if (process.platform === "darwin") {
    list.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
  } else {
    list.push("/opt/pw-browsers/chromium", "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser");
  }
  return list.filter((p) => { try { return fs.statSync(p).isFile(); } catch { return false; } });
}

async function launch(chromium) {
  for (const exe of chromeCandidates()) {
    try { return await chromium.launch({ executablePath: exe, headless: true, args: ["--no-sandbox"] }); } catch { /* naechster */ }
  }
  return chromium.launch({ headless: true, args: ["--no-sandbox"] });
}

function fileUrl(p) { return url.pathToFileURL(p).href; }

(async () => {
  const [docPath, shotsPath] = process.argv.slice(2);
  if (!docPath || !shotsPath) {
    console.error("Aufruf: node ai/render.js <dokument.json> <shots.json>");
    process.exit(2);
  }
  const doc = JSON.parse(fs.readFileSync(docPath, "utf8"));
  const shots = JSON.parse(fs.readFileSync(shotsPath, "utf8"));
  const fm = JSON.parse(fs.readFileSync(path.join(ROOT, "e2e", "calibration", "font-metrics.json"), "utf8"));

  // Eigene Seite im Temp-Ordner: Dokument und Metriken eingebettet, Renderer per absoluter URL.
  // So stoeren sich parallele Aufrufe nicht, und renderer/doc.js bleibt unberuehrt.
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "rui-render-"));
  fs.writeFileSync(path.join(tmp, "doc.js"), "window.RUI_DOC = " + JSON.stringify(doc) + ";\n");
  fs.writeFileSync(path.join(tmp, "font-metrics.js"), "window.RUI_FONT_METRICS = " + JSON.stringify(fm) + ";\n");
  let html = fs.readFileSync(path.join(ROOT, "renderer", "index.html"), "utf8");
  html = html
    .replace('src="../e2e/calibration/render-cal.js"', `src="${fileUrl(path.join(ROOT, "e2e", "calibration", "render-cal.js"))}"`)
    .replace('src="renderer.js"', `src="${fileUrl(path.join(ROOT, "renderer", "renderer.js"))}"`);
  const page0 = path.join(tmp, "index.html");
  fs.writeFileSync(page0, html);

  const { chromium } = loadPlaywright();
  const browser = await launch(chromium);
  const results = [];
  try {
    for (const s of shots) {
      const q = new URLSearchParams({ w: String(s.w), h: String(s.h) });
      if (s.theme) q.set("theme", s.theme);
      if (s.input) q.set("input", s.input);
      if (s.play) q.set("play", "1");
      if (s.zones) q.set("zones", "1");
      if (s.press) q.set("press", s.press);
      // Bilder mit relativem Pfad (source.file) liegen neben dem Dokument
      q.set("assets", fileUrl(path.dirname(path.resolve(docPath))) + "/");
      if (s.pseudo) q.set("pseudo", "1");
      if (s.textScale) q.set("textScale", String(s.textScale));
      if (s.vision) q.set("vision", s.vision);
      const page = await browser.newPage({ viewport: { width: s.w, height: s.h }, deviceScaleFactor: 1 });
      const errors = [];
      page.on("pageerror", (e) => errors.push(String(e.message || e)));
      await page.goto(fileUrl(page0) + "?" + q.toString());
      try {
        await page.waitForFunction(() => window.__ready === true, null, { timeout: 20000 });
      } catch {
        errors.push("Renderer wurde nicht fertig (20 s). Ohne Internet fehlt evtl. die Schrift Montserrat.");
      }
      fs.mkdirSync(path.dirname(path.resolve(s.out)), { recursive: true });
      await page.locator("#viewport").screenshot({ path: s.out });
      const data = await page.evaluate(() => window.__rui || null);
      results.push({
        out: path.resolve(s.out),
        w: s.w, h: s.h,
        activeQueries: data ? data.activeQueries : [],
        log: data ? data.log : [],
        errors,
      });
      await page.close();
    }
  } finally {
    await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  process.stdout.write(JSON.stringify(results));
})().catch((e) => { console.error(String(e && e.stack || e)); process.exit(1); });
