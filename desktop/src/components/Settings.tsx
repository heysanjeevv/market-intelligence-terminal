import { useEffect, useState } from "react";
import { api, isTauri, Watchlist } from "../lib/api";
import { loadTapePrefs, TAPE_MODE_KEY, TAPE_PREFS_KEY } from "../ticker/feed";

type W = Record<string, number>;

export default function Settings({ onClose, lists }: { onClose: () => void; lists: Watchlist[] }) {
  const [tape, setTape] = useState(loadTapePrefs());
  const [mode, setMode] = useState(localStorage.getItem(TAPE_MODE_KEY) ?? "All");
  const [weights, setWeights] = useState<W | null>(null);
  const [msg, setMsg] = useState("");
  const [position, setPosition] = useState("bottom");
  const [monitor, setMonitor] = useState(0);
  const [autostart, setAutostart] = useState<boolean | null>(null);

  useEffect(() => { api<W>("/api/settings/score-weights").then(setWeights); }, []);
  useEffect(() => {
    if (!isTauri()) return;
    import("@tauri-apps/plugin-autostart").then((a) => a.isEnabled().then(setAutostart)).catch(() => setAutostart(null));
  }, []);

  const saveTape = (next = tape) => {
    localStorage.setItem(TAPE_PREFS_KEY, JSON.stringify(next));
    localStorage.setItem(TAPE_MODE_KEY, mode);
    window.dispatchEvent(new StorageEvent("storage", { key: TAPE_PREFS_KEY }));
    setMsg("Ticker settings saved. Reopen the ticker (or press T twice) to apply a new ticker mode.");
  };
  const native = async (cmd: string, args: Record<string, unknown>) => {
    if (!isTauri()) { setMsg("Window placement, monitor and autostart controls work in the desktop app only."); return; }
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke(cmd, args);
  };

  const importFile = async (f: File) => {
    try {
      const payload = JSON.parse(await f.text());
      const r = await api<{ symbol: string; periods: number }>("/api/fundamentals/import", { method: "POST", body: JSON.stringify(payload) });
      setMsg(`Imported ${r.periods} annual periods for ${r.symbol}.`);
    } catch (e) { setMsg(`Import failed: ${(e as Error).message}`); }
  };

  return (
    <div className="modal" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}>
        <h3 style={{ marginTop: 0 }}>Settings</h3>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 }}>
          <div>
            <h4>Ticker tape</h4>
            {(["speed", "fontSize", "height", "gap"] as const).map((k) => (
              <label key={k} style={{ display: "grid", gridTemplateColumns: "100px 1fr 50px", alignItems: "center", gap: 6 }}>
                {k}
                <input type="range" min={k === "speed" ? 10 : k === "fontSize" ? 10 : k === "height" ? 28 : 10}
                  max={k === "speed" ? 300 : k === "fontSize" ? 24 : k === "height" ? 60 : 80}
                  value={tape[k]} onChange={(e) => { const n = { ...tape, [k]: +e.target.value }; setTape(n); saveTape(n); }} />
                <span className="num">{tape[k]}</span>
              </label>
            ))}
            <label>Ticker mode&nbsp;
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option>All</option>{lists.map((l) => <option key={l.id}>{l.name}</option>)}
              </select></label>
            <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap" }}>
              <button onClick={() => saveTape()}>Save</button>
              <select value={position} onChange={(e) => { setPosition(e.target.value); native("set_ticker_position", { position: e.target.value, monitor, height: tape.height }); }}>
                <option value="bottom">Bottom edge</option><option value="top">Top edge</option></select>
              <select value={monitor} onChange={(e) => { setMonitor(+e.target.value); native("set_ticker_position", { position, monitor: +e.target.value, height: tape.height }); }}>
                {[0, 1, 2, 3].map((m) => <option key={m} value={m}>Monitor {m + 1}</option>)}</select>
              <button onClick={() => native("toggle_ticker", {})}>Show / hide ticker</button>
              {autostart !== null && <label><input type="checkbox" checked={autostart} onChange={async (e) => {
                const a = await import("@tauri-apps/plugin-autostart");
                if (e.target.checked) await a.enable(); else await a.disable();
                setAutostart(await a.isEnabled());
              }} /> Start on login</label>}
            </div>
          </div>
          <div>
            <h4>Company score weights</h4>
            {weights && Object.entries(weights).map(([k, v]) => (
              <label key={k} style={{ display: "grid", gridTemplateColumns: "160px 1fr", gap: 6, marginBottom: 3 }}>{k.replace(/_/g, " ")}
                <input type="number" min={0} max={100} value={v} onChange={(e) => setWeights({ ...weights, [k]: +e.target.value })} /></label>
            ))}
            <button onClick={async () => { await api("/api/settings/score-weights", { method: "PUT", body: JSON.stringify(weights) }); setMsg("Weights saved; scores recompute on next load."); }}>Save weights</button>
            <h4>Import fundamentals</h4>
            <p className="note">JSON from your licensed vendor, in the schema of docs/FUNDAMENTALS_SCHEMA.md. Every row needs a source id.</p>
            <input type="file" accept="application/json" onChange={(e) => e.target.files?.[0] && importFile(e.target.files[0])} />
            <h4>Provider credentials</h4>
            <p className="note">API keys are stored in the macOS Keychain / Windows Credential Manager, never in this window. Use the desktop app's tray → “Provider credentials…”, or run <code>python -m app.cli set-secret kite_api_key</code>.</p>
          </div>
        </div>
        {msg && <p className="warn">{msg}</p>}
        <button onClick={onClose}>Close</button>
      </div>
    </div>
  );
}
