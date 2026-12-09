#!/usr/bin/env node
// SVG -> PNG mit transparentem Hintergrund (Chromium ueber playwright-core, wie ai/render.js).
// Eingabe auf stdin: [{"svg": "<svg ...>", "out": "/abs/datei.png", "size": 256}]
"use strict";
const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..", "..");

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

(async () => {
  const jobs = JSON.parse(fs.readFileSync(0, "utf8"));
  const { chromium } = loadPlaywright();
  const browser = await launch(chromium);
  try {
    const page = await browser.newPage({ deviceScaleFactor: 1 });
    for (const j of jobs) {
      const size = Math.max(16, Math.min(1024, j.size | 0));
      const svg = j.svg.replace(/<svg\b/, `<svg style="width:${size}px;height:${size}px;display:block"`);
      await page.setViewportSize({ width: size, height: size });
      await page.setContent(`<html><body style="margin:0;background:transparent">${svg}</body></html>`);
      await page.screenshot({ path: j.out, omitBackground: true, clip: { x: 0, y: 0, width: size, height: size } });
    }
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(String(e && e.message || e)); process.exit(1); });
