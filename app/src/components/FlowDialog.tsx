import { useEffect, useMemo, useState } from "react";

// Ausbaustufe 10: Fluss-Karte (UIs als Knoten, Uebergaenge als Pfeile) und Prototyp zum Durchklicken.
// Die Navigation folgt dem Navigator im Spiel: page ersetzt die offene page, modal legt sich darueber,
// Zurueck schliesst die oberste UI. Die Vorschau zeigt jeweils die oberste UI.

interface FlowUi { name: string; kind: "hud" | "page" | "modal" | "toast"; entry: boolean; docId: string | null }
interface FlowTransition { from: string; signal: string; action: "open" | "replace" | "close" | "back"; to: string | null }
interface Flow { file: string; label: string; error?: string; uis: FlowUi[]; transitions: FlowTransition[] }

const COLS: FlowUi["kind"][] = ["hud", "page", "modal", "toast"];
const KIND_LABEL: Record<FlowUi["kind"], string> = { hud: "HUD (immer sichtbar)", page: "Seite", modal: "Dialog", toast: "Meldung" };
const W = 180, H = 46, GAP_X = 90, GAP_Y = 30, PAD = 40;

export function FlowDialog({ onOpenDoc, onClose }: { onOpenDoc(id: string): void; onClose(): void }) {
  const [flows, setFlows] = useState<Flow[] | null>(null);
  const [index, setIndex] = useState(0);
  const [stack, setStack] = useState<string[]>([]);

  useEffect(() => {
    fetch("/api/flows").then((r) => r.json()).then(setFlows).catch(() => setFlows([]));
  }, []);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", esc);
    return () => removeEventListener("keydown", esc);
  }, [onClose]);

  const flow = flows?.[index];
  const pos = useMemo(() => {
    const out: Record<string, { x: number; y: number }> = {};
    if (!flow) return out;
    COLS.forEach((kind, c) => {
      flow.uis.filter((u) => u.kind === kind).forEach((u, r) => {
        out[u.name] = { x: PAD + c * (W + GAP_X), y: PAD + 20 + r * (H + GAP_Y) };
      });
    });
    return out;
  }, [flow]);
  const rows = flow ? Math.max(1, ...COLS.map((k) => flow.uis.filter((u) => u.kind === k).length)) : 1;
  const width = PAD * 2 + COLS.length * W + (COLS.length - 1) * GAP_X;
  const height = PAD * 2 + 20 + rows * (H + GAP_Y);

  const byName = (n: string) => flow?.uis.find((u) => u.name === n);
  const show = (names: string[]) => {
    const top = names[names.length - 1] ?? flow?.uis.find((u) => u.kind === "hud")?.name;
    const ui = top ? byName(top) : undefined;
    if (ui?.docId) onOpenDoc(ui.docId);
  };
  const run = (t: FlowTransition) => {
    let next = [...stack];
    const target = t.to ? byName(t.to) : undefined;
    if (t.action === "open" || t.action === "replace") {
      if (t.action === "replace") next.pop();
      if (target?.kind === "page") next = [target.name];
      else if (target?.kind === "modal") next = [...next.filter((n) => n !== target.name), target.name];
    } else if (t.action === "close") next = next.filter((n) => n !== t.from);
    else next.pop();
    setStack(next);
    show(next);
  };
  const back = () => { const next = stack.slice(0, -1); setStack(next); show(next); };
  const openNames = new Set([...(flow?.uis.filter((u) => u.kind === "hud").map((u) => u.name) ?? []), ...stack]);
  const available = flow?.transitions.filter((t) => {
    if (!openNames.has(t.from)) return false;
    // unter einem Dialog sind Eingaben gesperrt: nur die oberste modal-UI meldet Signale
    const top = stack[stack.length - 1];
    return !(top && byName(top)?.kind === "modal" && t.from !== top);
  }) ?? [];

  return (
    // Kein Vollbild-Dialog: die Vorschau bleibt sichtbar, waehrend man durchklickt
    <div className="flow-panel">
      <div className="flow-inner">
        <header>
          <h2>Bildschirm-Fluss</h2>
          {flows && flows.length > 1 && (
            <select value={index} onChange={(e) => { setIndex(Number(e.target.value)); setStack([]); }}>
              {flows.map((f, i) => <option key={f.file} value={i}>{f.label}</option>)}
            </select>
          )}
          <button onClick={onClose}>Schliessen</button>
        </header>
        {!flows && <p>Lade …</p>}
        {flows && flows.length === 0 && (
          <p>Keine Fluss-Datei gefunden. Lege im Spielprojekt eine <code>ui.flow.json</code> an (Schema <code>schema/rui.flow.schema.json</code>) und trage sie in <code>rui.project.json</code> unter <code>flow</code> ein.</p>
        )}
        {flow?.error && <p className="warn">{flow.error}</p>}
        {flow && !flow.error && (
          <>
            <svg className="flow-map" width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
              <defs>
                <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M0,0 L10,5 L0,10 z" fill="currentColor" />
                </marker>
              </defs>
              {COLS.map((k, c) => (
                <text key={k} x={PAD + c * (W + GAP_X)} y={PAD} className="flow-col">{KIND_LABEL[k]}</text>
              ))}
              {flow.transitions.map((t, i) => {
                const a = pos[t.from];
                const b = t.to ? pos[t.to] : undefined;
                if (!a) return null;
                if (!b) {
                  return <text key={i} x={a.x + W + 6} y={a.y + H - 4} className="flow-edge-label">{t.signal} → {t.action === "close" ? "schliessen" : "zurück"}</text>;
                }
                const x1 = a.x + W, y1 = a.y + H / 2, x2 = b.x, y2 = b.y + H / 2;
                const mx = (x1 + x2) / 2;
                return (
                  <g key={i} className="flow-edge">
                    <path d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`} fill="none" markerEnd="url(#arrow)" />
                    <text x={mx} y={(y1 + y2) / 2 - 6} textAnchor="middle" className="flow-edge-label">{t.signal}</text>
                  </g>
                );
              })}
              {flow.uis.map((u) => {
                const p = pos[u.name];
                const active = openNames.has(u.name);
                return (
                  <g key={u.name} className={"flow-node " + u.kind + (active ? " active" : "") + (u.docId ? "" : " missing")}
                    onClick={() => u.docId && onOpenDoc(u.docId)}>
                    <rect x={p.x} y={p.y} width={W} height={H} rx={10} />
                    <text x={p.x + W / 2} y={p.y + H / 2 + 5} textAnchor="middle">{u.name}{u.docId ? "" : " (Dokument fehlt)"}</text>
                  </g>
                );
              })}
            </svg>
            <section className="flow-play">
              <h3>Durchklicken</h3>
              <p>Offen: {[...openNames].join(" · ") || "nichts"}</p>
              <div className="flow-actions">
                {available.map((t, i) => (
                  <button key={i} onClick={() => run(t)}>{t.from}: {t.signal} → {t.to ?? (t.action === "close" ? "schliessen" : "zurück")}</button>
                ))}
                <button disabled={stack.length === 0} onClick={back}>Zurück (B / Esc)</button>
                <button disabled={stack.length === 0} onClick={() => { setStack([]); show([]); }}>Neu starten</button>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
