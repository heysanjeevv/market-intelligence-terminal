import { useEffect, useRef, useState } from "react";
import { api, Instrument, Quote, Watchlist } from "../lib/api";

type Props = {
  active: string; quotes: Record<string, Quote>; lists: Watchlist[];
  onSelect: (s: string) => void; onListsChange: () => void; searchRef: React.RefObject<HTMLInputElement | null>;
};

export default function Sidebar({ active, quotes, lists, onSelect, onListsChange, searchRef }: Props) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Instrument[]>([]);
  const [sel, setSel] = useState(0);
  const [listName, setListName] = useState("Nifty 50");
  const timer = useRef<number>(undefined);

  useEffect(() => {
    clearTimeout(timer.current);
    if (!q.trim()) { setHits([]); return; }
    timer.current = window.setTimeout(() => {
      api<Instrument[]>(`/api/search?q=${encodeURIComponent(q.trim())}`).then((h) => { setHits(h); setSel(0); }).catch(() => setHits([]));
    }, 120);
  }, [q]);

  const list = lists.find((l) => l.name === listName) ?? lists[0];

  const pick = (s: string) => { onSelect(s); setQ(""); setHits([]); searchRef.current?.blur(); };

  const addToList = async (symbol: string) => {
    const name = listName === "Nifty 50" || listName === "Indices" ? "My Watchlist" : listName;
    const cur = lists.find((l) => l.name === name)?.symbols ?? [];
    if (cur.includes(symbol)) return;
    await api("/api/watchlists", { method: "PUT", body: JSON.stringify({ name, symbols: [...cur, symbol] }) });
    setListName(name);
    onListsChange();
  };

  const removeFromList = async (symbol: string) => {
    if (!list || list.kind !== "custom" || list.name === "Nifty 50") return;
    await api("/api/watchlists", { method: "PUT", body: JSON.stringify({ name: list.name, symbols: list.symbols.filter((s) => s !== symbol) }) });
    onListsChange();
  };

  return (
    <aside className="side">
      <div className="search">
        <input ref={searchRef} placeholder="Search symbol or company  ( / )" value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setSel((s) => Math.min(s + 1, hits.length - 1));
            if (e.key === "ArrowUp") setSel((s) => Math.max(s - 1, 0));
            if (e.key === "Enter" && hits[sel]) pick(hits[sel].symbol);
            if (e.key === "Escape") { setQ(""); searchRef.current?.blur(); }
          }} />
        {hits.length > 0 && (
          <div className="results">
            {hits.map((h, i) => (
              <div key={h.symbol} className={i === sel ? "sel" : ""} onMouseDown={() => pick(h.symbol)}>
                <span><b>{h.symbol}</b> <span className="muted">{h.name}</span></span>
                <span className="muted" title="Add to watchlist" onMouseDown={(e) => { e.stopPropagation(); addToList(h.symbol); }}>＋</span>
              </div>
            ))}
          </div>
        )}
      </div>
      <div className="wl-tabs">
        {lists.map((l) => (
          <button key={l.id} className={l.name === list?.name ? "on" : ""} onClick={() => setListName(l.name)}>{l.name}</button>
        ))}
      </div>
      <div className="wl">
        {list?.symbols.length === 0 && <div className="empty">Empty. Search and press ＋ to add.</div>}
        {list?.symbols.map((s) => {
          const qt = quotes[s];
          const cls = !qt ? "muted" : qt.change > 0 ? "up" : qt.change < 0 ? "down" : "muted";
          return (
            <div key={s} className={"wl-row" + (s === active ? " active" : "")} onClick={() => onSelect(s)}
              onContextMenu={(e) => { e.preventDefault(); removeFromList(s); }} title="Right-click to remove (custom lists)">
              <span className="sym">{s}</span>
              <span className={"pct num " + cls}>{qt ? `${qt.ltp.toLocaleString("en-IN", { maximumFractionDigits: 2 })}  ${qt.change_pct > 0 ? "+" : ""}${qt.change_pct.toFixed(2)}%` : "—"}</span>
            </div>
          );
        })}
      </div>
    </aside>
  );
}
