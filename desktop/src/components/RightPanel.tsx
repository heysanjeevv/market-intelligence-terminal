import { useEffect, useState } from "react";
import { api, fmt } from "../lib/api";
import { Verdicts } from "./ReportCard";

/* eslint-disable @typescript-eslint/no-explicit-any */
function useApi<T>(path: string | null, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!path) return;
    let off = false;
    setData(null); setErr(null);
    api<T>(path).then((d) => !off && setData(d)).catch((e) => !off && setErr(String(e.message ?? e)));
    return () => { off = true; };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, err };
}
export { useApi };

const dirClass = (s: string) => (s.includes("bull") ? "up" : s.includes("bear") ? "down" : "muted");

export default function RightPanel({ symbol, kind, onSymbol }: { symbol: string; kind: string; onSymbol: (s: string) => void }) {
  const mtf = useApi<any>(`/api/mtf/${encodeURIComponent(symbol)}`, [symbol]);
  const idx = useApi<any>(kind === "index" ? `/api/index/${encodeURIComponent(symbol)}` : null, [symbol, kind]);
  const br = useApi<any>(kind === "index" && symbol === "NIFTY 50" ? `/api/breadth?universe=NIFTY%2050` : null, [symbol, kind]);
  const score = useApi<any>(kind === "equity" ? `/api/fundamentals/${encodeURIComponent(symbol)}` : null, [symbol, kind]);
  const news = useApi<any>(`/api/news?symbol=${encodeURIComponent(symbol)}`, [symbol]);
  const summary = useApi<any>(`/api/summary/${encodeURIComponent(symbol)}?lang=${localStorage.getItem("mit.lang") ?? "hinglish"}`, [symbol]);

  return (
    <aside className="right">
      <div className="card">
        <h3>Summary {summary.data && <span className="note">· {summary.data.language}</span>}</h3>
        {summary.err && <div className="note">{summary.err}</div>}
        {summary.data?.lines.slice(0, 6).map((l: any, i: number) => (
          <div key={i} className={"summary-line kind-" + l.kind} title={`${l.kind}${l.sources?.length ? " · sources: " + l.sources.map((s: any) => s.title + " (" + s.date + ")").join(", ") : ""}`}>
            <b>{l.q}</b> {l.text}
          </div>
        ))}
        {summary.data && <div className="note">Blue = fact · purple = calculated · amber = interpretation. Full summary in the Summary tab.</div>}
      </div>

      <div className="card">
        <h3>Multi-timeframe trend</h3>
        {mtf.err && <div className="note">{mtf.err}</div>}
        {!mtf.data && !mtf.err && <div className="note">Computing…</div>}
        {mtf.data && (
          <>
            <div style={{ fontSize: 15, fontWeight: 700 }} className={dirClass(mtf.data.combined.status)}>{mtf.data.combined.status.toUpperCase()}
              <span className="note num"> score {mtf.data.combined.score?.toFixed(2)}</span></div>
            <div className="note" style={{ margin: "4px 0 6px" }}>{mtf.data.combined.explanation}</div>
            <table className="grid">
              <thead><tr><th>TF</th><th>Trend</th><th className="r">Conf</th><th className="r">RSI</th><th className="r">ATR%</th><th>OB</th></tr></thead>
              <tbody>
                {mtf.data.timeframes.map((v: any) => v.available ? (
                  <tr key={v.tf} title={`structure ${v.components.structure}, EMA ${v.components.ema_alignment}, momentum ${v.components.momentum}; swings ${v.structure.last_swings.join(" ")}`}>
                    <td>{v.tf}</td><td className={dirClass(v.direction)}>{v.direction}</td>
                    <td className="r num">{v.confidence}</td><td className="r num">{v.momentum.rsi14}</td>
                    <td className="r num">{v.volatility.atr_pct}</td>
                    <td className="num">{v.nearest_fresh_ob ? `${v.nearest_fresh_ob.direction[0].toUpperCase()} ${v.nearest_fresh_ob.distance_pct}%` : "—"}</td>
                  </tr>
                ) : <tr key={v.tf}><td>{v.tf}</td><td colSpan={5} className="muted">{v.reason}</td></tr>)}
              </tbody>
            </table>
          </>
        )}
      </div>

      {kind === "index" && (
        <div className="card">
          <h3>Index constituents</h3>
          {idx.data && !idx.data.available && <div className="note">{idx.data.reason}</div>}
          {idx.data?.available && (
            <>
              <div className="note">{idx.data.contribution.method}. Est. {fmt(idx.data.contribution.estimated_change_points)} pts vs actual {fmt(idx.data.contribution.actual_change_points)} pts.</div>
              <table className="grid"><thead><tr><th>Drivers</th><th className="r">%</th><th className="r">pts</th></tr></thead><tbody>
                {idx.data.contribution.drivers.map((r: any) => <tr key={r.symbol} onClick={() => onSymbol(r.symbol)} style={{ cursor: "pointer" }}><td>{r.symbol}</td><td className="r num up">{r.change_pct}</td><td className="r num">{r.points}</td></tr>)}
                <tr><th>Draggers</th><th /><th /></tr>
                {idx.data.contribution.draggers.map((r: any) => <tr key={r.symbol} onClick={() => onSymbol(r.symbol)} style={{ cursor: "pointer" }}><td>{r.symbol}</td><td className="r num down">{r.change_pct}</td><td className="r num">{r.points}</td></tr>)}
              </tbody></table>
              <div className="note" style={{ marginTop: 6 }}>Sectors (by count): {Object.entries(idx.data.sector_counts).map(([k, v]) => `${k} ${v}`).join(" · ")}</div>
            </>
          )}
        </div>
      )}

      {br.data && (
        <div className="card">
          <h3>Breadth · {br.data.universe}</h3>
          <div className="num"><span className="up">▲ {br.data.advances}</span> · <span className="down">▼ {br.data.declines}</span> · = {br.data.unchanged} · A/D {br.data.ad_ratio ?? "—"}</div>
          <div className="note" style={{ marginTop: 4 }}>Gainers: {br.data.top_gainers.map((r: any) => `${r.symbol} ${r.change_pct}%`).join(", ")}</div>
          <div className="note">Losers: {br.data.top_losers.map((r: any) => `${r.symbol} ${r.change_pct}%`).join(", ")}</div>
          <div className="note">Volume leaders: {br.data.volume_leaders.map((r: any) => r.symbol).join(", ")}</div>
          <div className="note">Near 52W high: {br.data.near_52w_high.map((r: any) => r.symbol).join(", ") || "none"} · low: {br.data.near_52w_low.map((r: any) => r.symbol).join(", ") || "none"}</div>
        </div>
      )}

      {kind === "equity" && (
        <div className="card">
          <h3>{(localStorage.getItem("mit.lang") ?? "hinglish") === "hinglish" ? "Company ki sehat" : "Company health"}</h3>
          {score.err && <div className="note">{score.err}</div>}
          {score.data && !score.data.available && <div className="note">{score.data.reason}</div>}
          {score.data?.simple && (() => {
            const hi = (localStorage.getItem("mit.lang") ?? "hinglish") === "hinglish";
            const sm = score.data.simple;
            const DOT: Record<string, string> = { good: "#22c55e", ok: "#f59e0b", bad: "#ef4444", unknown: "#6b7280" };
            return (
              <>
                <Verdicts simple={sm} hi={hi} />
                <div style={{ marginTop: 6, display: "grid", gap: 3 }}>
                  {sm.cards.map((c: any) => (
                    <div key={c.key} style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 12 }}>
                      <span style={{ width: 8, height: 8, borderRadius: 4, background: DOT[c.light], flex: "none" }} />{hi ? c.title_hi : c.title_en}
                    </div>))}
                </div>
                {(hi ? sm.warnings_hi : sm.warnings_en).length > 0 && <div className="down" style={{ marginTop: 6, fontSize: 12 }}>⚠ {(hi ? sm.warnings_hi : sm.warnings_en)[0]}</div>}
                <div className="note" style={{ marginTop: 4 }}>{hi ? "Poori report: Fundamentals tab" : "Full report: Fundamentals tab"}</div>
              </>);
          })()}
        </div>
      )}

      <div className="card">
        <h3>News</h3>
        {news.err && <div className="note">{news.err}</div>}
        {news.data && news.data.items.length === 0 && <div className="note">{news.data.message}</div>}
        {news.data?.items.slice(0, 8).map((n: any) => (
          <div key={n.id} style={{ marginBottom: 8 }}>
            <a href={n.url} target="_blank" rel="noreferrer" style={{ color: "var(--text-2)" }}>{n.title}</a>
            <div className="note">{n.source} · {n.published_at ? new Date(n.published_at).toLocaleString("en-IN") : "time unknown"} · {n.scope} · {n.category} ·
              <span className={n.tone === "positive" ? "up" : n.tone === "negative" ? "down" : ""}> {n.tone}</span>{n.repeated ? " · repeated" : ""}</div>
          </div>
        ))}
      </div>
    </aside>
  );
}
