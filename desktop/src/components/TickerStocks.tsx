import { useEffect, useRef, useState } from "react";
import { api, Watchlist } from "../lib/api";
import { TAPE_MODE_KEY } from "../ticker/feed";

/* eslint-disable @typescript-eslint/no-explicit-any */
const MY = "My list";
const bump = () => localStorage.setItem("mit.tape.rev", String(Date.now())); // ticker window re-subscribes

/** Choose which stocks the ticker shows and edit your own list (any NSE stock). */
export default function TickerStocks() {
  const [lists, setLists] = useState<Watchlist[]>([]);
  const [mode, setMode] = useState(localStorage.getItem(TAPE_MODE_KEY) ?? "All");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const timer = useRef<number>(undefined);

  const load = () => api<Watchlist[]>("/api/watchlists").then(setLists);
  useEffect(() => { load(); }, []);
  useEffect(() => {
    clearTimeout(timer.current);
    if (q.trim().length < 2) { setHits([]); return; }
    timer.current = window.setTimeout(() => api<any[]>(`/api/search?all_nse=1&q=${encodeURIComponent(q.trim())}`).then(setHits).catch(() => setHits([])), 200);
  }, [q]);

  const mine = lists.find((l) => l.name === MY)?.symbols ?? [];
  const choose = (m: string) => { setMode(m); localStorage.setItem(TAPE_MODE_KEY, m); bump(); };
  const saveMine = async (symbols: string[]) => {
    await api("/api/watchlists", { method: "PUT", body: JSON.stringify({ name: MY, symbols }) });
    await load();
    if (mode === MY) bump();
  };
  const add = async (h: any) => {
    setMsg(null);
    try {
      if (h.not_in_universe) await api("/api/universe/custom", { method: "POST", body: JSON.stringify({ symbol: h.symbol }) });
      if (!mine.includes(h.symbol)) await saveMine([...mine, h.symbol]);
      setQ(""); setHits([]);
      setMsg({ ok: true, text: `${h.symbol} added to ${MY}.` });
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  };

  const options: [string, string][] = [["All", "Everything (indices + Nifty 50)"], ["Nifty 50", "Nifty 50"], ["Indices", "Indices"], [MY, `${MY} (${mine.length})`]];
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <div className="segmented" style={{ flexWrap: "wrap" }}>
        {options.map(([k, l]) => <button key={k} className={mode === k ? "on" : ""} onClick={() => choose(k)} disabled={k === MY && mine.length === 0}>{l}</button>)}
      </div>
      <div className="panel" style={{ padding: 12, display: "grid", gap: 8 }}>
        <div style={{ fontWeight: 600 }}>{MY}</div>
        <div style={{ position: "relative" }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search any NSE stock to add (e.g. IRCTC, Zomato…)" style={{ width: "100%" }} />
          {hits.length > 0 && (
            <div className="results" style={{ top: 38, left: 0, right: 0 }}>
              {hits.map((h) => (
                <div key={h.symbol} onMouseDown={() => add(h)}>
                  <span><b>{h.symbol}</b> <span className="muted">{h.not_in_universe ? "NSE" : h.name}</span></span>
                  <span className="up">＋ add</span>
                </div>))}
            </div>)}
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {mine.length === 0 && <span className="note">Empty — search above to add stocks.</span>}
          {mine.map((s) => (
            <span key={s} className="pill" style={{ fontSize: 12, padding: "3px 6px 3px 10px", display: "inline-flex", alignItems: "center", gap: 4 }}>
              {s}<button className="ghost icon" style={{ padding: "0 4px", fontSize: 11 }} onClick={() => saveMine(mine.filter((x) => x !== s))} title="Remove">✕</button>
            </span>))}
        </div>
        {msg && <div className={msg.ok ? "up" : "down"} style={{ fontSize: 12.5 }}>{msg.text}</div>}
        <div className="note">Choose “{MY}” above to show only these on the ticker. Adding a stock outside the Nifty 50 needs Angel One as the data source (or works with any symbol on Yahoo).</div>
      </div>
    </div>
  );
}
