import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChatPanel, type ChatMessage } from "./components/ChatPanel";
import { Preview } from "./components/Preview";
import { TreePanel } from "./components/TreePanel";
import { PropertiesPanel } from "./components/PropertiesPanel";
import { ExportDialog } from "./components/ExportDialog";
import { FlowDialog } from "./components/FlowDialog";
import { DEVICES, agoLabel, countNodes, isActive, timeLabel, type DocEntry, type LiveEntry, type RenderResult, type RuiDoc } from "./lib/rui";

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
  const [flowOpen, setFlowOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>(() => [
    sys(
      "Willkommen! Hier entsteht deine Roblox-UI. Die Vorschau in der Mitte zeichnet das Dokument so, wie Roblox es zeichnen würde. " +
        "Oben siehst du, ob gerade eine KI arbeitet und an welchem Dokument. Mit „Live folgen“ springt die Vorschau immer genau dorthin und markiert das Element, an dem sie arbeitet. Rechts siehst du den Instance-Baum und die Properties.",
      "assistant",
    ),
  ]);
  const docIdRef = useRef(docId);
  docIdRef.current = docId;
  const followRef = useRef(follow);
  followRef.current = follow;
  const lastGood = useRef<string | null>(null);
  const [live, setLive] = useState<LiveEntry[]>([]);
  const pendingFocus = useRef<string | null>(null);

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
    setSelected(pendingFocus.current);
    pendingFocus.current = null;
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
      }
      // Aenderungen an anderen Dateien nur still in der Liste: welche Datei "live" ist, sagt der Heartbeat
    };
    const onLive = async (data: LiveEntry & { removed?: boolean }) => {
      const [list, entries] = await Promise.all([loadList(), fetch("/api/live").then((r) => r.json() as Promise<LiveEntry[]>)]);
      setLive(entries);
      const e = entries.find((x) => x.key === data.key);
      if (!e) return;
      const d = list.find((x) => x.id === e.doc);
      const docName = d ? d.name + " (" + d.label + ")" : "einem Dokument";
      addMsg(sys(e.status === "done" ? `${e.thread} ist fertig mit ${docName}.` : `${e.thread}: ${e.note ?? "arbeitet an " + docName}`, "live"));
      if (followRef.current && e.status === "working" && e.doc) jumpTo(e);
    };
    const onRenderer = () => location.reload();
    import.meta.hot.on("rui:docs", onDocs);
    import.meta.hot.on("rui:renderer", onRenderer);
    import.meta.hot.on("rui:live", onLive);
    return () => { import.meta.hot?.off("rui:docs", onDocs); import.meta.hot?.off("rui:renderer", onRenderer); import.meta.hot?.off("rui:live", onLive); };
  }, [addMsg, loadDoc, loadList]); // eslint-disable-line react-hooks/exhaustive-deps

  // Zum Dokument (und Element) springen, an dem eine KI gerade arbeitet
  function jumpTo(e: LiveEntry) {
    if (!e.doc) return;
    if (e.doc === docIdRef.current) { if (e.focus) setSelected(e.focus); return; }
    pendingFocus.current = e.focus;
    setDocId(e.doc);
  }
  useEffect(() => { fetch("/api/live").then((r) => r.json()).then(setLive).catch(() => null); }, []);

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
  const active = live.filter((l) => isActive(l));
  const liveDocs = new Set(active.map((l) => l.doc));
  const lead = active[0] ?? null; // juengster Heartbeat
  const leadDoc = lead ? docs.find((d) => d.id === lead.doc) : null;
  // Live folgen einschalten: sofort zum aktiven Dokument
  useEffect(() => { if (follow && lead) jumpTo(lead); }, [follow]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand"><span className="logo">◆</span> SwissUI-Studio</div>
        <select className="doc-select" value={docId ?? ""} onChange={(e) => setDocId(e.target.value)} title="Dokument wählen">
          {groups.map(([root, list]) => (
            <optgroup key={root} label={root}>
              {list.map((d) => <option key={d.id} value={d.id}>{liveDocs.has(d.id) ? "● LIVE · " : ""}{d.name} · {d.label}</option>)}
            </optgroup>
          ))}
        </select>
        {lead ? (
          <button className={"ai-live" + (lead.doc === docId ? " here" : "")} onClick={() => jumpTo(lead)}
            title={`${lead.thread} bearbeitet ${leadDoc ? leadDoc.label : "ein Dokument"} (Heartbeat ${timeLabel(new Date(lead.updatedAt))}). Klick zeigt es.` + (active.length > 1 ? `\nAuch aktiv: ${active.slice(1).map((a) => a.thread).join(", ")}` : "")}>
            <i /> KI arbeitet: <b>{lead.thread}</b> · {leadDoc ? leadDoc.name : "?"} <small>{agoLabel(Date.now() - Date.parse(lead.updatedAt))}</small>
            {active.length > 1 && <small> +{active.length - 1}</small>}
            {lead.doc !== docId && <span className="go">anzeigen</span>}
          </button>
        ) : (
          <span className="ai-idle" title="Keine KI hat in den letzten 2 Minuten einen Heartbeat geschrieben">
            <i /> Keine KI arbeitet gerade{live[0] ? <small> · zuletzt {live[0].thread} {agoLabel(Date.now() - Date.parse(live[0].updatedAt))}</small> : null}
          </span>
        )}
        <span className={"live" + (flash ? " pulse" : "")} key={flash} title={updatedAt ? "Vorschau zuletzt geladen " + timeLabel(updatedAt) : ""}>
          <i /> {ago !== null && <small>{ago < 5 ? "aktualisiert" : `geladen vor ${ago < 60 ? ago + " s" : Math.round(ago / 60) + " min"}`}</small>}
        </span>
        <label className="switch" title="Springt immer zu dem Dokument und Element, an dem die KI gerade arbeitet">
          <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> Live folgen
        </label>
        <div className="spacer" />
        <span className="meta">{doc ? `${countNodes(doc)} Knoten` : ""}</span>
        <button onClick={() => setFlowOpen(true)} title="Wie die UIs des Spiels zusammenhängen (ui.flow.json)">Fluss</button>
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

      {flowOpen && <FlowDialog onOpenDoc={(id) => setDocId(id)} onClose={() => setFlowOpen(false)} />}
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
