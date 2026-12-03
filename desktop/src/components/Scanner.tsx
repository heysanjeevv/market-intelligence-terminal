import { Fragment, useEffect, useState } from "react";
import { api, fmt, Watchlist } from "../lib/api";

/* eslint-disable @typescript-eslint/no-explicit-any */
const SECTORS = ["", "Automobile", "Capital Goods", "Construction", "Construction Materials", "Consumer Durables", "Consumer Services",
  "FMCG", "Financial Services", "Healthcare", "Information Technology", "Metals & Mining", "Oil Gas & Fuels", "Power", "Services", "Telecommunication"];

export default function Scanner({ lists, onClose, onPick }: { lists: Watchlist[]; onClose: () => void; onPick: (s: string, tf: string) => void }) {
  const [tf, setTf] = useState("1d");
  const [sector, setSector] = useState("");
  const [wl, setWl] = useState("");
  const [minScore, setMinScore] = useState(0);
  const [minVol, setMinVol] = useState(0);
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    setData(null); setErr(null);
    const p = new URLSearchParams({ tf, min_score: String(minScore), min_volume: String(minVol) });
    if (sector) p.set("sector", sector);
    if (wl) p.set("watchlist", wl);
    api<any>(`/api/scanner?${p}`).then(setData).catch((e) => setErr(String(e.message ?? e)));
  }, [tf, sector, wl, minScore, minVol]);

  return (
    <div className="modal" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <h3 style={{ margin: 0 }}>Smart scanner</h3>
          <select value={tf} onChange={(e) => setTf(e.target.value)}>{["15m", "1h", "1d", "1w"].map((x) => <option key={x}>{x}</option>)}</select>
          <select value={sector} onChange={(e) => setSector(e.target.value)}>{SECTORS.map((s) => <option key={s} value={s}>{s || "All sectors"}</option>)}</select>
          <select value={wl} onChange={(e) => setWl(e.target.value)}><option value="">All (Nifty 50)</option>{lists.filter((l) => l.kind === "custom").map((l) => <option key={l.id}>{l.name}</option>)}</select>
          <label className="note">min score <input type="number" value={minScore} min={0} max={100} style={{ width: 56 }} onChange={(e) => setMinScore(+e.target.value)} /></label>
          <label className="note">min volume <input type="number" value={minVol} min={0} style={{ width: 90 }} onChange={(e) => setMinVol(+e.target.value)} /></label>
          <span className="note" title="Market cap requires licensed fundamentals">market-cap filter: unavailable</span>
          <button style={{ marginLeft: "auto" }} onClick={onClose}>Close</button>
        </div>
        <p className="note">{data?.disclaimer} Score = matched condition weights ÷ evaluable condition weights. Weights: {data && Object.entries(data.weights).map(([k, v]) => `${k} ${v}`).join(", ")}</p>
        {err && <div className="down">{err}</div>}
        {!data && !err && <div className="note">Scanning universe across 4 timeframes… (first run takes a few seconds, then cached 60s)</div>}
        {data && (
          <table className="grid">
            <thead><tr><th>Symbol</th><th>Sector</th><th className="r">Score</th><th className="r">Close</th><th className="r">Chg%</th><th>Matched conditions</th></tr></thead>
            <tbody>
              {data.results.map((r: any) => (
                <Fragment key={r.symbol}>
                  <tr style={{ cursor: "pointer" }} onClick={() => setOpen(open === r.symbol ? null : r.symbol)}>
                    <td><b>{r.symbol}</b></td><td className="note">{r.sector}</td><td className="r num">{r.score}</td>
                    <td className="r num">{fmt(r.last_close)}</td><td className={"r num " + (r.change_pct >= 0 ? "up" : "down")}>{r.change_pct}</td>
                    <td>{r.matched.map((m: string) => <span key={m} className="pill pass" style={{ marginRight: 3 }}>{m.replace(/_/g, " ")}</span>)}</td>
                  </tr>
                  {open === r.symbol && (
                    <tr><td colSpan={6} style={{ background: "var(--surface-2)" }}>
                      <b>Why it matched</b>
                      {r.reasons.length === 0 && <div className="note">No conditions matched.</div>}
                      {r.reasons.map((x: any) => <div key={x.condition}>✓ <b>{x.condition}</b>: {x.detail}</div>)}
                      {r.not_evaluated.map((x: any) => <div key={x.condition} className="note">– {x.condition} not evaluated: {x.reason}</div>)}
                      <button style={{ marginTop: 6 }} onClick={() => onPick(r.symbol, data.tf)}>Open chart →</button>
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
