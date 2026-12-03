import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Chart, { TIMEFRAMES } from "./components/Chart";
import Sidebar from "./components/Sidebar";
import TapeStrip from "./components/TapeStrip";
import RightPanel from "./components/RightPanel";
import BottomTabs from "./components/BottomTabs";
import Scanner from "./components/Scanner";
import Settings from "./components/Settings";
import { useSmc } from "./components/useSmc";
import { api, fmt, Instrument, isTauri, Quote, streamQuotes, Watchlist } from "./lib/api";

type Status = { provider: { name: string; mode: string }; session: { state: string; exchange_time: string; holidays_loaded: boolean };
  disclaimer: string; provider_error: string | null; universe_as_of: string };

export default function App() {
  const initial = new URLSearchParams(location.search).get("symbol") ?? "NIFTY 50";
  const [symbol, setSymbol] = useState(initial);
  const [tf, setTf] = useState(localStorage.getItem("mit.tf") ?? "1d");
  const [style, setStyle] = useState<"candles" | "line">("candles");
  const [drawMode, setDrawMode] = useState(false);
  const [showSmc, setShowSmc] = useState(true);
  const [lists, setLists] = useState<Watchlist[]>([]);
  const [universe, setUniverse] = useState<Instrument[]>([]);
  const [quotes, setQuotes] = useState<Record<string, Quote>>({});
  const [conn, setConn] = useState("connecting");
  const [status, setStatus] = useState<Status | null>(null);
  const [lastTick, setLastTick] = useState<number>(0);
  const [modal, setModal] = useState<"" | "scanner" | "settings" | "help">("");
  const [embedTape, setEmbedTape] = useState(!isTauri());
  const searchRef = useRef<HTMLInputElement>(null);

  const loadLists = useCallback(() => api<Watchlist[]>("/api/watchlists").then(setLists), []);
  useEffect(() => { loadLists(); api<Instrument[]>("/api/universe").then(setUniverse); }, [loadLists]);
  useEffect(() => {
    const f = () => api<Status>("/api/status").then(setStatus).catch(() => setStatus(null));
    f(); const id = setInterval(f, 15000); return () => clearInterval(id);
  }, []);
  useEffect(() => localStorage.setItem("mit.tf", tf), [tf]);

  const allSymbols = useMemo(() => Array.from(new Set(lists.flatMap((l) => l.symbols).concat(symbol))), [lists, symbol]);
  useEffect(() => {
    if (!allSymbols.length) return;
    return streamQuotes(allSymbols, (q) => { setQuotes((p) => ({ ...p, ...q })); setLastTick(Date.now()); }, setConn);
  }, [allSymbols.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  // ticker window → main window
  useEffect(() => {
    if (!isTauri()) return;
    let un: (() => void) | undefined;
    import("@tauri-apps/api/event").then(({ listen }) => listen<string>("open-symbol", (e) => setSymbol(e.payload)).then((u) => (un = u)));
    return () => un?.();
  }, []);

  // keyboard shortcuts
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement)?.tagName === "INPUT";
      if (e.key === "/" && !typing) { e.preventDefault(); searchRef.current?.focus(); return; }
      if (typing) return;
      if (e.key === "Escape") setModal("");
      const n = Number(e.key);
      if (n >= 1 && n <= 8) setTf(TIMEFRAMES[n - 1]);
      if (e.key === "s") setModal((m) => (m === "scanner" ? "" : "scanner"));
      if (e.key === "c") setStyle((s) => (s === "candles" ? "line" : "candles"));
      if (e.key === "h") setDrawMode((d) => !d);
      if (e.key === "o") setShowSmc((d) => !d);
      if (e.key === "?") setModal("help");
      if (e.key === "t") setEmbedTape((t) => !t);
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  const inst = universe.find((i) => i.symbol === symbol);
  const q = quotes[symbol];
  const smc = useSmc(symbol, tf);
  const fresh = q?.status ?? (conn === "open" ? "demo" : "offline");
  const ageSec = lastTick ? Math.round((Date.now() - lastTick) / 1000) : null;

  return (
    <div className={"app" + (embedTape ? "" : " no-tape")}>
      <div className="statusbar">
        <span className={"badge " + (conn !== "open" ? "offline" : fresh)}>{conn !== "open" ? "OFFLINE" : fresh.toUpperCase()}</span>
        <span>Source: <b>{status?.provider.name ?? "—"}</b></span>
        <span className="muted">Session: {status?.session.state ?? "—"}</span>
        <span className="muted">Exchange time: {status ? new Date(status.session.exchange_time).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) + " IST" : "—"}</span>
        <span className="muted">Last update: {ageSec == null ? "—" : `${ageSec}s ago`}</span>
        {status && !status.session.holidays_loaded && <span className="warn" title="Populate backend/app/data/nse_holidays.json from the NSE circular">holiday calendar not loaded</span>}
        {status?.provider_error && <span className="down">provider error: {status.provider_error}</span>}
        <span style={{ marginLeft: "auto" }} className="warn">{status?.disclaimer}</span>
        <button onClick={() => setModal("scanner")}>Scanner <kbd>S</kbd></button>
        <button onClick={() => setModal("settings")}>Settings</button>
        <button onClick={() => setModal("help")}><kbd>?</kbd></button>
      </div>

      <Sidebar active={symbol} quotes={quotes} lists={lists} onSelect={setSymbol} onListsChange={loadLists} searchRef={searchRef} />

      <section className="chart-area">
        <div className="chart-head">
          <h1>{symbol}</h1>
          <span className="meta">{inst?.name} · {inst?.sector} · {inst?.exchange}</span>
          {q && <span className={"num " + (q.change >= 0 ? "up" : "down")} style={{ fontSize: 15 }}>
            {fmt(q.ltp)} {q.change >= 0 ? "+" : ""}{fmt(q.change)} ({q.change_pct >= 0 ? "+" : ""}{q.change_pct.toFixed(2)}%)</span>}
          {q && <span className="meta num">Vol {q.volume ? q.volume.toLocaleString("en-IN") : "n/a (index)"}</span>}
          <span className="meta">{smc.data?.range52 ? `52W ${fmt(smc.data.range52.low)} – ${fmt(smc.data.range52.high)}` : ""}</span>
          <span className="meta">Mkt cap: unavailable (no licensed fundamentals)</span>
          <div className="toolbar" style={{ marginLeft: "auto" }}>
            {TIMEFRAMES.map((t, i) => <button key={t} className={t === tf ? "on" : ""} title={`key ${i + 1}`} onClick={() => setTf(t)}>{t}</button>)}
            <button onClick={() => setStyle(style === "candles" ? "line" : "candles")} title="key C">{style === "candles" ? "Line" : "Candles"}</button>
            <button className={showSmc ? "on" : ""} onClick={() => setShowSmc(!showSmc)} title="key O">SMC</button>
            <button className={drawMode ? "on" : ""} onClick={() => setDrawMode(!drawMode)} title="key H — click chart to place a horizontal line">H-line</button>
          </div>
        </div>
        <Chart symbol={symbol} tf={tf} style={style} drawMode={drawMode}
          zones={showSmc ? smc.zones : []} markers={showSmc ? smc.markers : []} />
      </section>

      <RightPanel symbol={symbol} kind={inst?.kind ?? "equity"} onSymbol={setSymbol} />
      <BottomTabs symbol={symbol} tf={tf} smc={smc.data} kind={inst?.kind ?? "equity"} />
      {embedTape && <TapeStrip onSymbol={setSymbol} />}

      {modal === "scanner" && <Scanner lists={lists} onClose={() => setModal("")} onPick={(s, t) => { setSymbol(s); setTf(t); setModal(""); }} />}
      {modal === "settings" && <Settings onClose={() => setModal("")} lists={lists} />}
      {modal === "help" && (
        <div className="modal" onClick={() => setModal("")}><div>
          <h3>Keyboard shortcuts</h3>
          <p><kbd>/</kbd> search · <kbd>1</kbd>–<kbd>8</kbd> timeframes · <kbd>C</kbd> candles/line · <kbd>O</kbd> SMC overlays · <kbd>H</kbd> horizontal-line tool · <kbd>S</kbd> scanner · <kbd>T</kbd> toggle embedded ticker · <kbd>Esc</kbd> close</p>
          <p className="note">Ticker: hover pauses, click opens that symbol. Right-click a watchlist row to remove it from a custom list.</p>
        </div></div>
      )}
    </div>
  );
}
