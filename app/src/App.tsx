import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatPanel, type ChatMessage } from "./components/ChatPanel";
import { Preview } from "./components/Preview";
import { TreePanel } from "./components/TreePanel";
import { PropertiesPanel } from "./components/PropertiesPanel";
import { ExportDialog } from "./components/ExportDialog";
import { DEVICES, countNodes, timeLabel, type DocEntry, type RenderResult, type RuiDoc } from "./lib/rui";

const START_DOCS = ["shop-ui.json", "inventory-ui.json"];
const stored = (k: string) => localStorage.getItem("rui." + k);
const store = (k: string, v: string | null) => (v === null ? localStorage.removeItem("rui." + k) : localStorage.setItem("rui." + k, v));

let msgId = 0;
const sys = (text: string, kind: ChatMessage["kind"] = "activity"): ChatMessage => ({ id: ++msgId, kind, text, time: new Date() });

export default function App() {
  const [docs, setDocs] = useState<DocEntry[]>([]);
  const [docId, setDocId] = useState<string | null>(stored("doc"));
  const [doc, setDoc] = useState<RuiDoc | null>(null);
  const [docError, setDocError] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const [flash, setFlash] = useState(0);
  const [follow, setFollow] = useState(stored("follow") === "1");
  const [deviceId, setDeviceId] = useState(stored("device") || "desktop");
  const [theme, setTheme] = useState<string | null>(null);
  const [play, setPlay] = useState(stored("play") === "1");
  const [zones, setZones] = useState(stored("zones") === "1");
  const [selected, setSelected] = useState<string | null>(null);
  const [hovered, setHovered] = useState<string | null>(null);
  const [result, setResult] = useState<RenderResult | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>(() => [
    sys(
      "Willkommen! Hier entsteht deine Roblox-UI. Die Vorschau in der Mitte zeichnet das Dokument so, wie Roblox es zeichnen würde. " +
        "Sobald Claude in einem Projekt-Thread ein Dokument ändert, lädt sie automatisch neu. Rechts siehst du den Instance-Baum und die Properties.",
      "assistant",
    ),
  ]);
  const docIdRef = useRef(docId);
  docIdRef.current = docId;
  const followRef = useRef(follow);
  followRef.current = follow;
  const lastGood = useRef<string | null>(null);

  const device = DEVICES.find((d) => d.id === deviceId) ?? DEVICES[0];
  const addMsg = useCallback((m: ChatMessage) => setMessages((ms) => {
    // gleiche Aktivitaet kurz hintereinander zusammenfassen (z. B. eine Datei wird oft gespeichert)
    const last = ms[ms.length - 1];
    if (last && m.kind === "activity" && last.kind === "activity" && last.text === m.text && m.time.getTime() - last.time.getTime() < 60000)
      return [...ms.slice(0, -1), { ...m, count: (last.count ?? 1) + 1 }];
    return [...ms.slice(-200), m];
  }), []);

  const loadList = useCallback(async () => {
    const list: DocEntry[] = await fetch("/api/docs").then((r) => r.json());
    setDocs(list);
    return list;
  }, []);

  const loadDoc = useCallback(async (id: string, reason: "open" | "change") => {
    const res = await fetch("/api/doc?id=" + encodeURIComponent(id));
    if (!res.ok) { setDocError("Dokument nicht gefunden"); return; }
    const text = await res.text();
    if (id !== docIdRef.current) return;
    if (text === lastGood.current && reason === "change") return;
    try {
      const parsed = JSON.parse(text) as RuiDoc;
      if (!parsed.root && !parsed.screens) throw new Error("weder root noch screens");
      lastGood.current = text;
      setDoc(parsed);
      setDocError(null);
      setUpdatedAt(new Date());
      if (reason === "change") setFlash((f) => f + 1);
    } catch (e) {
      // Halb geschriebene Datei: letzte gute Fassung stehen lassen, beim naechsten Speichern geht es weiter
      setDocError("Dokument wird gerade geschrieben oder ist ungültig: " + (e as Error).message);
    }
  }, []);

  // Start: Liste laden, Shop und Inventar bevorzugen
  useEffect(() => {
    loadList().then((list) => {
      if (docIdRef.current && list.some((d) => d.id === docIdRef.current)) return;
      const first = START_DOCS.map((f) => list.find((d) => d.own && d.label.endsWith(f))).find(Boolean) ?? list[0];
      if (first) setDocId(first.id);
    });
  }, [loadList]);

  useEffect(() => {
    store("doc", docId);
    setSelected(null);
    setDoc(null);
    lastGood.current = null;
    if (docId) loadDoc(docId, "open");
  }, [docId, loadDoc]);

  useEffect(() => {
    setTheme(doc?.themes?.default ?? null);
  }, [doc?.themes?.default, docId]);

  useEffect(() => { store("device", deviceId); }, [deviceId]);
  useEffect(() => { store("play", play ? "1" : "0"); store("zones", zones ? "1" : "0"); store("follow", follow ? "1" : "0"); }, [play, zones, follow]);

  // Live: Dateiaenderungen vom Dev-Server
  useEffect(() => {
    if (!import.meta.hot) return;
    const onDocs = async (data: { changed: string; removed: boolean }) => {
      const list = await loadList();
      const entry = list.find((d) => d.id === data.changed);
      const name = entry ? `${entry.root}/${entry.label}` : data.changed.split(/[\\/]/).slice(-2).join("/");
      if (data.removed) { addMsg(sys(`${name} wurde entfernt.`)); return; }
      if (data.changed === docIdRef.current) {
        addMsg(sys(`${name} wurde geändert, Vorschau aktualisiert.`));
        loadDoc(data.changed, "change");
      } else if (followRef.current && entry) {
        addMsg(sys(`${name} wurde geändert. „Live folgen“ ist an, ich zeige es jetzt.`));
        setDocId(entry.id);
      } else {
        addMsg(sys(`${name} wurde geändert.`));
      }
    };
    const onRenderer = () => location.reload();
    import.meta.hot.on("rui:docs", onDocs);
    import.meta.hot.on("rui:renderer", onRenderer);
    return () => { import.meta.hot?.off("rui:docs", onDocs); import.meta.hot?.off("rui:renderer", onRenderer); };
  }, [addMsg, loadDoc, loadList]);

  const groups = useMemo(() => {
    const g = new Map<string, DocEntry[]>();
    for (const d of docs) g.set(d.root, [...(g.get(d.root) ?? []), d]);
    return [...g.entries()];
  }, [docs]);
  const current = docs.find((d) => d.id === docId) ?? null;
  const themeNames = useMemo(() => new Map((doc?.stylesheets ?? []).map((s) => [s.id, s.name ?? s.id])), [doc]);

  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 5000); return () => clearInterval(t); }, []);
  const ago = updatedAt ? Math.round((Date.now() - updatedAt.getTime()) / 1000) : null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand"><span className="logo">◆</span> AI Roblox UI Studio</div>
        <select className="doc-select" value={docId ?? ""} onChange={(e) => setDocId(e.target.value)} title="Dokument wählen">
          {groups.map(([root, list]) => (
            <optgroup key={root} label={root}>
              {list.map((d) => <option key={d.id} value={d.id}>{d.name} · {d.label}</option>)}
            </optgroup>
          ))}
        </select>
        <span className={"live" + (flash ? " pulse" : "")} key={flash} title={updatedAt ? "Zuletzt geladen " + timeLabel(updatedAt) : ""}>
          <i /> Live {ago !== null && <small>{ago < 5 ? "gerade aktualisiert" : `vor ${ago < 60 ? ago + " s" : Math.round(ago / 60) + " min"}`}</small>}
        </span>
        <label className="switch" title="Wechselt automatisch zu dem Dokument, das gerade geändert wurde">
          <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> Live folgen
        </label>
        <div className="spacer" />
        <span className="meta">{doc ? `${countNodes(doc)} Knoten` : ""}</span>
        <button className="primary" disabled={!docId} onClick={() => setExportOpen(true)}>Export</button>
      </header>

      <main className="panes">
        <ChatPanel messages={messages} onSend={(text) => {
          addMsg({ id: ++msgId, kind: "user", text, time: new Date() });
          setTimeout(() => addMsg(sys(
            "Die KI-Anbindung kommt im nächsten Schritt. Bis dahin baut Claude die UIs in den Projekt-Threads, und du siehst hier live, was entsteht.",
            "assistant")), 400);
        }} />

        <section className="center">
          <div className="toolbar">
            <div className="seg" role="group" aria-label="Gerät">
              {DEVICES.map((d) => (
                <button key={d.id} className={d.id === deviceId ? "on" : ""} onClick={() => setDeviceId(d.id)} title={d.hint}>{d.label}</button>
              ))}
            </div>
            <span className="dim">{device.w} × {device.h}{device.touch ? " · Touch" : ""}</span>
            <div className="spacer" />
            {doc?.themes?.available && doc.themes.available.length > 0 && (
              <label className="field">Theme
                <select value={theme ?? ""} onChange={(e) => setTheme(e.target.value)}>
                  {doc.themes.available.map((t) => <option key={t} value={t}>{themeNames.get(t) ?? t}</option>)}
                </select>
              </label>
            )}
            <label className="switch" title="Zeigt die UI wie im laufenden Spiel: 58 px Topbar, ScreenInsets">
              <input type="checkbox" checked={play || zones} onChange={(e) => { setPlay(e.target.checked); if (!e.target.checked) setZones(false); }} /> Spielansicht
            </label>
            <label className="switch" title="Blendet die Bereiche von Roblox selbst ein (Menü, Chat, Touch-Steuerung)">
              <input type="checkbox" checked={zones} onChange={(e) => setZones(e.target.checked)} /> CoreGui-Zonen
            </label>
          </div>
          <Preview
            doc={doc}
            device={device}
            theme={theme}
            play={play || zones}
            zones={zones}
            selected={selected}
            hovered={hovered}
            flash={flash}
            onSelect={setSelected}
            onResult={setResult}
          />
          {docError && <div className="banner warn">{docError}</div>}
          <Notes result={result} />
        </section>

        <aside className="right">
          <TreePanel doc={doc} selected={selected} onSelect={setSelected} onHover={setHovered} />
          <PropertiesPanel doc={doc} selected={selected} result={result} />
        </aside>
      </main>

      {exportOpen && docId && <ExportDialog docId={docId} docName={doc?.meta?.name ?? current?.name ?? "UI"} onClose={() => setExportOpen(false)} />}
    </div>
  );
}

function Notes({ result }: { result: RenderResult | null }) {
  const [open, setOpen] = useState(false);
  const log = result?.log ?? [];
  if (!log.length) return null;
  return (
    <div className={"notes" + (open ? " open" : "")}>
      <button className="notes-head" onClick={() => setOpen(!open)}>
        Hinweise des Renderers ({log.length}) <span>{open ? "▾" : "▸"}</span>
      </button>
      {open && <ul>{log.map((l, i) => <li key={i}>{l}</li>)}</ul>}
    </div>
  );
}
