import { useEffect, useState } from "react";
import { api, fmt } from "../lib/api";

/* eslint-disable @typescript-eslint/no-explicit-any */
const KIND_LABEL: Record<string, string> = {
  price_above: "Price goes above", price_below: "Price goes below", move_pct: "Moves more than ±% today",
  news_strong: "Strong positive / negative news", results: "New official results filed",
};
const NEEDS_VALUE = new Set(["price_above", "price_below", "move_pct"]);

function describe(r: any) {
  if (r.kind === "price_above") return `Above ₹${fmt(r.value)}`;
  if (r.kind === "price_below") return `Below ₹${fmt(r.value)}`;
  if (r.kind === "move_pct") return `Moves ±${r.value}% in a day`;
  return KIND_LABEL[r.kind] ?? r.kind;
}

/** Alerts for one stock (popup) — or all alerts when `symbol` is omitted (Settings). */
export default function AlertsPanel({ symbol, price }: { symbol?: string; price?: number }) {
  const [data, setData] = useState<any>(null);
  const [kind, setKind] = useState("price_above");
  const [value, setValue] = useState<string>("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const load = () => api<any>(`/api/alerts${symbol ? `?symbol=${encodeURIComponent(symbol)}` : ""}`).then(setData).catch((e) => setMsg({ ok: false, text: e.message }));
  useEffect(() => { load(); }, [symbol]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!price) return;
    if (kind === "price_above") setValue((Math.ceil(price * 1.02 * 100) / 100).toString());
    else if (kind === "price_below") setValue((Math.floor(price * 0.98 * 100) / 100).toString());
    else if (kind === "move_pct") setValue("3");
  }, [kind, price]);

  const add = async () => {
    if (!symbol) return;
    try {
      await api("/api/alerts", { method: "POST", body: JSON.stringify({ symbol, kind, value: NEEDS_VALUE.has(kind) ? Number(value) : null }) });
      setMsg({ ok: true, text: "Alert set. You'll get a Mac notification and a notice on the ticker." });
      load();
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  };
  const remove = async (id: string) => { await api(`/api/alerts/${id}`, { method: "DELETE" }); load(); };

  const rules = data?.rules ?? [];
  const events = (data?.events ?? []).filter((e: any) => !symbol || e.symbol === symbol).slice(0, 6);
  return (
    <div style={{ display: "grid", gap: 10 }}>
      {symbol && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 120px auto", gap: 8, alignItems: "center" }}>
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(KIND_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
          {NEEDS_VALUE.has(kind)
            ? <input type="number" step="any" value={value} onChange={(e) => setValue(e.target.value)} placeholder={kind === "move_pct" ? "%" : "₹ price"} />
            : <span className="note">no value needed</span>}
          <button className="primary" onClick={add}>Add alert</button>
        </div>
      )}
      {msg && <div className={msg.ok ? "up" : "down"} style={{ fontSize: 12.5 }}>{msg.text}</div>}
      <div>
        <div className="label" style={{ marginBottom: 6 }}>{symbol ? "Alerts for this stock" : "All alerts"}</div>
        {rules.length === 0 && <div className="note">No alerts yet{symbol ? "" : " — open a stock and press 🔔 to add one"}.</div>}
        {rules.map((r: any) => (
          <div key={r.id} style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
            {!symbol && <b style={{ minWidth: 90 }}>{r.symbol}</b>}
            <span style={{ flex: 1 }}>{describe(r)}</span>
            <span className={`pill ${r.active ? "pass" : ""}`}>{r.active ? "watching" : "done"}</span>
            <button className="ghost icon" onClick={() => remove(r.id)} title="Delete">✕</button>
          </div>))}
      </div>
      {events.length > 0 && (
        <div>
          <div className="label" style={{ marginBottom: 6 }}>Recently triggered</div>
          {events.map((e: any) => (
            <div key={e.id} style={{ fontSize: 12.5, padding: "3px 0" }}>
              🔔 <b>{e.title}</b> <span className="note">· {new Date(e.time * 1000).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</span>
              <div className="note">{e.message}</div>
            </div>))}
        </div>
      )}
    </div>
  );
}
