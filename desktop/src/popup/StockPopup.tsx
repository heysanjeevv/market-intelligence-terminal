import { useEffect, useState } from "react";
import Chart, { TIMEFRAMES } from "../components/Chart";
import BusinessAnalysis from "../components/BusinessAnalysis";
import AlertsPanel from "../components/AlertsPanel";
import { Glance, News, Technicals } from "../components/Views";
import { useSmc } from "../components/useSmc";
import { api, fmt, Instrument, Quote, streamQuotes } from "../lib/api";
import { getTheme, setTheme, Theme } from "../lib/theme";

const TABS = ["Overview", "Business Analysis", "Technicals", "News"] as const;
type Tab = (typeof TABS)[number];

export function ThemeToggle() {
  const [t, setT] = useState<Theme>(getTheme());
  useEffect(() => {
    const h = (e: Event) => setT((e as CustomEvent).detail);
    window.addEventListener("mit-theme", h);
    return () => window.removeEventListener("mit-theme", h);
  }, []);
  return (
    <div className="segmented" title="Theme">
      <button className={t === "light" ? "on" : ""} onClick={() => setTheme("light")} aria-label="Light theme">☀ Light</button>
      <button className={t === "dark" ? "on" : ""} onClick={() => setTheme("dark")} aria-label="Dark theme">☾ Dark</button>
    </div>
  );
}

/** Everything about one symbol in one popup. */
export default function StockPopup({ symbol, onClose, onSymbol: _onSymbol, onSettings }: {
  symbol: string; onClose: () => void; onSymbol: (s: string) => void; onSettings: () => void;
}) {
  const [tab, setTab] = useState<Tab>((localStorage.getItem("mit.popup.tab") as Tab) || "Overview");
  const [tf, setTf] = useState(localStorage.getItem("mit.popup.tf") ?? "1d");
  const [style, setStyle] = useState<"candles" | "line">("candles");
  const [showSmc, setShowSmc] = useState(true);
  const [inst, setInst] = useState<Instrument | null>(null);
  const [q, setQ] = useState<Quote | null>(null);
  const [flash, setFlash] = useState<{ up: boolean; n: number } | null>(null);
  const [showAlerts, setShowAlerts] = useState(false);
  const smc = useSmc(symbol, tf);

  useEffect(() => localStorage.setItem("mit.popup.tf", tf), [tf]);
  useEffect(() => localStorage.setItem("mit.popup.tab", tab), [tab]);
  useEffect(() => {
    setQ(null);
    api<Instrument[]>(`/api/search?q=${encodeURIComponent(symbol)}`).then((r) => setInst(r.find((i) => i.symbol === symbol) ?? null));
    let last: number | null = null, n = 0;
    return streamQuotes([symbol], (d) => {
      const nq = d[symbol];
      if (!nq) return;
      if (last !== null && nq.ltp !== last) setFlash({ up: nq.ltp > last, n: ++n });
      last = nq.ltp;
      setQ(nq);
    }, () => {});
  }, [symbol]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "TEXTAREA") return;
      if (e.key === "Escape") onClose();
      const n = Number(e.key);
      if (tab === "Overview" && n >= 1 && n <= 8) setTf(TIMEFRAMES[n - 1]);
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose, tab]);

  const kind = inst?.kind ?? "equity";
  const up = (q?.change ?? 0) >= 0;
  return (
    <div className="popup">
      <header className="popup-head" data-tauri-drag-region>
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <span className={"sym " + (q ? (up ? "up" : "down") : "")}>{symbol}</span>
            {q && <span key={flash?.n ?? 0} className={"price num " + (up ? "up " : "down ") + (flash ? (flash.up ? "flash-up" : "flash-down") : "")}>{fmt(q.ltp)}</span>}
            {q && <span className={"chg num " + (up ? "up" : "down")}>{up ? "▲" : "▼"} {fmt(Math.abs(q.change))} ({up ? "+" : ""}{q.change_pct.toFixed(2)}%)</span>}
            {q && <span className={"badge " + q.status} title={q.source}>{q.source.includes("unofficial") ? "DELAYED" : q.status.toUpperCase()}</span>}
          </div>
          <div className="name">{inst?.name}{inst?.sector ? ` · ${inst.sector}` : ""}{smc.data?.range52 ? ` · 52-week range ${fmt(smc.data.range52.low, 0)} – ${fmt(smc.data.range52.high, 0)}` : ""}</div>
        </div>
        <div style={{ marginLeft: "auto", display: "flex", gap: 8, alignItems: "center" }}>
          <ThemeToggle />
          <button className={showAlerts ? "on icon" : "ghost icon"} onClick={() => setShowAlerts(!showAlerts)} title="Set an alert for this stock">🔔</button>
          <button className="ghost icon" onClick={onSettings} title="Settings: data source & API">⚙</button>
          <button className="ghost icon" onClick={onClose} title="Close (Esc)">✕</button>
        </div>
      </header>
      {showAlerts && (
        <div style={{ position: "absolute", right: 16, top: 62, width: 440, zIndex: 20, padding: 14, background: "var(--surface)",
          border: "1px solid var(--border-strong)", borderRadius: 10, boxShadow: "var(--shadow)" }}>
          <div style={{ display: "flex", alignItems: "center", marginBottom: 8 }}><b>🔔 Alerts · {symbol}</b>
            <button className="ghost icon" style={{ marginLeft: "auto" }} onClick={() => setShowAlerts(false)}>✕</button></div>
          <AlertsPanel symbol={symbol} price={q?.ltp} />
        </div>
      )}
      <nav className="tabs">
        {TABS.map((t) => <button key={t} className={t === tab ? "on" : ""} onClick={() => setTab(t)}>{t}</button>)}
      </nav>
      <div className="popup-body">
        {tab === "Overview" && (
          <div className="overview">
            <div className="chart-col">
              <div className="chart-tools">
                <div className="segmented">
                  {["15m", "1h", "1d", "1w"].map((t) => <button key={t} className={t === tf ? "on" : ""} onClick={() => setTf(t)}>{t}</button>)}
                </div>
                <select value={tf} onChange={(e) => setTf(e.target.value)} title="All timeframes (keys 1–8)">{TIMEFRAMES.map((t) => <option key={t}>{t}</option>)}</select>
                <div style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
                  <button className="ghost" onClick={() => setStyle(style === "candles" ? "line" : "candles")}>{style === "candles" ? "Line" : "Candles"}</button>
                  <button className={showSmc ? "on" : ""} onClick={() => setShowSmc(!showSmc)} title="Smart-money zones and structure">Zones</button>
                </div>
              </div>
              <Chart symbol={symbol} tf={tf} style={style} drawMode={false} zones={showSmc ? smc.zones : []} markers={showSmc ? smc.markers : []} />
            </div>
            <aside className="glance"><Glance symbol={symbol} kind={kind} /></aside>
          </div>
        )}
        {tab === "Business Analysis" && <div className="tab-body"><BusinessAnalysis symbol={symbol} kind={kind} /></div>}
        {tab === "Technicals" && <div className="tab-body"><Technicals smc={smc.data} tf={tf} /></div>}
        {tab === "News" && <div className="tab-body"><News symbol={symbol} /></div>}
      </div>
    </div>
  );
}
