import { useEffect, useState } from "react";
import { api, fmt } from "../lib/api";

/* eslint-disable @typescript-eslint/no-explicit-any */
const ts = (t: number) => new Date(t * 1000).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" });
const hiLang = () => (localStorage.getItem("mit.lang") ?? "hinglish") === "hinglish";
const dirCls = (s: string) => (s.includes("bull") ? "up" : s.includes("bear") ? "down" : "muted");

export function useFetch<T>(path: string | null, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!path) { setData(null); return; }
    let off = false;
    setData(null); setErr(null);
    api<T>(path).then((d) => !off && setData(d)).catch((e) => !off && setErr(String(e.message ?? e)));
    return () => { off = true; };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, err };
}

const TREND_HI: Record<string, string> = { "strong bullish": "Tezi se upar", bullish: "Upar ki taraf", neutral: "Ek range mein", bearish: "Neeche ki taraf", "strong bearish": "Tezi se neeche" };
const TREND_EN: Record<string, string> = { "strong bullish": "Strongly up", bullish: "Up", neutral: "Sideways", bearish: "Down", "strong bearish": "Strongly down" };

/** Right-hand "at a glance" panel next to the chart. */
export function Glance({ symbol, kind }: { symbol: string; kind: string }) {
  const hi = hiLang();
  const mtf = useFetch<any>(`/api/mtf/${encodeURIComponent(symbol)}`, [symbol]);
  const fund = useFetch<any>(kind === "equity" ? `/api/fundamentals/${encodeURIComponent(symbol)}` : null, [symbol, kind]);
  const idx = useFetch<any>(kind === "index" ? `/api/index/${encodeURIComponent(symbol)}` : null, [symbol, kind]);
  const c = mtf.data?.combined;
  const base = c?.status?.replace(" (conflicted)", "");
  const s = fund.data?.simple;
  return (
    <div>
      <div className="card">
        <h3>{hi ? "Daam ka trend" : "Price trend"}</h3>
        {!mtf.data && <div className="note">{mtf.err ?? "…"}</div>}
        {c && <>
          <div style={{ fontSize: 16, fontWeight: 600 }} className={dirCls(base)}>{(hi ? TREND_HI : TREND_EN)[base] ?? base}</div>
          {c.conflicted && <div className="note">{hi ? "Chhote aur lambe samay ke charts alag baat keh rahe hain." : "Short- and long-term charts disagree."}</div>}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 6, marginTop: 10 }}>
            {mtf.data.timeframes.map((v: any) => (
              <div key={v.tf} style={{ textAlign: "center", padding: "6px 0", borderRadius: 8, background: "var(--surface-2)" }}>
                <div className="note" style={{ fontSize: 11 }}>{({ "15m": "15 min", "1h": "1 hour", "1d": hi ? "Din" : "Day", "1w": hi ? "Hafta" : "Week" } as any)[v.tf]}</div>
                <div className={dirCls(v.direction ?? "")} style={{ fontSize: 15 }}>{!v.available ? "—" : v.score >= 0.2 ? "▲" : v.score <= -0.2 ? "▼" : "■"}</div>
              </div>))}
          </div>
        </>}
      </div>
      {kind === "equity" && (
        <div className="card">
          <h3>Business</h3>
          {!fund.data && <div className="note">{fund.err ?? "…"}</div>}
          {fund.data && !fund.data.available && <div className="note">{fund.data.reason}</div>}
          {s && <>
            <div style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
              <span style={{ fontSize: 26, fontWeight: 700 }} className={`c-${s.business}`}>{s.overall == null ? "—" : s.overall.toFixed(1)}</span>
              <span className="note">/ 10</span>
            </div>
            <div className="ba-verdicts">
              <span className={`chip ${s.business}`}>{hi ? s.business_hi : s.business_en}</span>
              <span className={`chip ${s.price}`}>{hi ? s.price_hi : s.price_en}</span>
            </div>
            <div style={{ display: "grid", gap: 6, marginTop: 6 }}>
              {s.areas.filter((a: any) => a.rating != null).map((a: any) => (
                <div key={a.key} style={{ display: "grid", gridTemplateColumns: "1fr 70px 26px", gap: 8, alignItems: "center", fontSize: 12 }}>
                  <span>{hi ? a.title_hi : a.title_en}</span>
                  <div className="bar"><i className={`bg-${a.light}`} style={{ width: `${a.rating * 10}%` }} /></div>
                  <span className="num" style={{ textAlign: "right" }}>{a.rating.toFixed(0)}</span>
                </div>))}
            </div>
            {(hi ? s.warnings_hi : s.warnings_en)[0] && <div style={{ marginTop: 10, fontSize: 12 }} className="warn">⚠ {(hi ? s.warnings_hi : s.warnings_en)[0]}</div>}
          </>}
        </div>
      )}
      <NewsMood symbol={symbol} hi={hi} />
      {kind === "index" && idx.data?.available && (
        <div className="card">
          <h3>{hi ? "Index ko kaun chala raha hai" : "What's moving the index"}</h3>
          {idx.data.contribution.drivers.slice(0, 4).map((r: any) => <div key={r.symbol} style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}><span>{r.symbol}</span><span className="up num">+{r.change_pct}%</span></div>)}
          {idx.data.contribution.draggers.slice(0, 4).map((r: any) => <div key={r.symbol} style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}><span>{r.symbol}</span><span className="down num">{r.change_pct}%</span></div>)}
          <div className="note" style={{ marginTop: 6 }}>{hi ? "Barabar weight maan kar (official weights licensed hain)." : "Equal-weight approximation (official weights are licensed)."}</div>
        </div>
      )}
    </div>
  );
}

/** Smart-money technical details for traders. */
export function Technicals({ smc, tf }: { smc: any; tf: string }) {
  if (!smc) return <div className="empty">Computing signals for {tf}…</div>;
  return (
    <div style={{ display: "grid", gap: 14, maxWidth: 1100, margin: "0 auto" }}>
      <div className="note">Timeframe <b>{smc.tf}</b> · {smc.bars} bars · structure <b className={dirCls(smc.trend)}>{smc.trend}</b> · ATR {fmt(smc.atr14)}
        {smc.premium_discount && <> · price is in the <b>{smc.premium_discount.zone}</b> part of its recent range</>}</div>
      <div className="two-col">
        <div className="panel" style={{ padding: 14 }}>
          <div className="label" style={{ marginBottom: 6 }}>Order blocks</div>
          <table className="grid"><thead><tr><th>Side</th><th className="r">Zone</th><th>Formed</th><th>Status</th><th className="r">Away</th></tr></thead><tbody>
            {smc.order_blocks.slice(-8).reverse().map((z: any, i: number) => (
              <tr key={i} title={`${z.confirmation}. Invalidation: ${z.invalidation}`}>
                <td className={z.direction === "bullish" ? "up" : "down"}>{z.direction === "bullish" ? "Buy zone" : "Sell zone"}</td>
                <td className="r num">{fmt(z.bottom)}–{fmt(z.top)}</td><td className="note">{ts(z.formation_time)}</td>
                <td><span className={"pill " + (z.status === "fresh" ? "pass" : z.status === "invalidated" ? "fail" : "missing")}>{z.status}</span></td>
                <td className="r num">{z.distance_pct}%</td></tr>))}
          </tbody></table>
        </div>
        <div className="panel" style={{ padding: 14 }}>
          <div className="label" style={{ marginBottom: 6 }}>Structure breaks</div>
          <table className="grid"><thead><tr><th>When</th><th>Type</th><th>Side</th><th className="r">Level</th></tr></thead><tbody>
            {smc.structure_events.slice(-8).reverse().map((e: any, i: number) => (
              <tr key={i}><td className="note">{ts(e.time)}</td><td>{e.type}</td><td className={e.direction === "bullish" ? "up" : "down"}>{e.direction}</td><td className="r num">{fmt(e.level)}</td></tr>))}
          </tbody></table>
        </div>
      </div>
      <div className="two-col">
        <div className="panel" style={{ padding: 14 }}>
          <div className="label" style={{ marginBottom: 6 }}>Unfilled gaps (FVG)</div>
          <table className="grid"><tbody>{smc.fvgs.slice(-6).reverse().map((z: any, i: number) => (
            <tr key={i}><td className={z.direction === "bullish" ? "up" : "down"}>{z.direction}</td><td className="r num">{fmt(z.bottom)}–{fmt(z.top)}</td><td className="note">{ts(z.formation_time)}</td><td className="r num">{z.distance_pct}%</td></tr>))}</tbody></table>
        </div>
        <div className="panel" style={{ padding: 14, display: "grid", gap: 6 }}>
          <div className="label">Liquidity & levels</div>
          <div className="note">Pools: {smc.liquidity_pools.slice(-4).map((p: any) => `${p.type.replace("_", " ")} ${fmt(p.level)} (${p.status})`).join(" · ") || "none"}</div>
          <div className="note">Sweeps: {smc.sweeps.slice(-3).map((s: any) => `${s.side} ${fmt(s.level)}`).join(" · ") || "none"}</div>
          <div className="note">Support / resistance: {smc.levels.map((l: any) => `${l.type === "support" ? "S" : "R"} ${fmt(l.price)}`).join(" · ")}</div>
          <div className="note">Still forming (may change): {smc.developing_swings.map((s: any) => `${s.kind} ${fmt(s.price)}`).join(" · ") || "none"}</div>
        </div>
      </div>
    </div>
  );
}

const IMPACT: Record<string, { cls: string; en: string; hi: string; icon: string }> = {
  "strong positive": { cls: "good", en: "Strong positive", hi: "Bahut positive", icon: "▲▲" },
  positive: { cls: "good", en: "Positive", hi: "Positive", icon: "▲" },
  neutral: { cls: "unknown", en: "Neutral", hi: "Neutral", icon: "■" },
  negative: { cls: "bad", en: "Negative", hi: "Negative", icon: "▼" },
  "strong negative": { cls: "bad", en: "Strong negative", hi: "Bahut negative", icon: "▼▼" },
};

function ago(ts?: number | null): string {
  if (!ts) return "";
  const m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  if (m < 60) return `${m} min ago`;
  if (m < 60 * 24) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} d ago`;
}

export function ImpactChip({ impact, hi, strong }: { impact: string; hi: boolean; strong?: boolean }) {
  const i = IMPACT[impact] ?? IMPACT.neutral;
  const isStrong = impact.startsWith("strong");
  return (
    <span className={`chip ${i.cls}`} style={{ fontSize: 11.5, padding: "2px 9px", ...(isStrong || strong ? { background: `var(--${i.cls === "good" ? "good" : i.cls === "bad" ? "bad" : "none"})`, color: "#fff" } : {}) }}>
      {i.icon} {hi ? i.hi : i.en}
    </span>
  );
}

export function News({ symbol }: { symbol: string }) {
  const hi = hiLang();
  const [filter, setFilter] = useState<"all" | "important" | "filings">("important");
  const n = useFetch<any>(`/api/news?symbol=${encodeURIComponent(symbol)}`, [symbol]);
  if (!n.data) return <div className="empty">{n.err ?? (hi ? "News laa rahe hain…" : "Loading news…")}</div>;
  const items: any[] = n.data.items;
  if (!items.length) return <div className="empty">{n.data.message}</div>;
  const m = n.data.mood;
  const shown = items.filter((it) => filter === "all" ? true : filter === "filings" ? it.source_kind === "exchange_filing" : !it.routine && it.impact !== "neutral");
  return (
    <div style={{ display: "grid", gap: 12, maxWidth: 940, margin: "0 auto" }}>
      <div className="panel" style={{ padding: "14px 16px", display: "grid", gridTemplateColumns: "auto 1fr auto", gap: 16, alignItems: "center" }}>
        <div>
          <div className="label">{hi ? "News ka mood (14 din)" : "News mood (14 days)"}</div>
          <div style={{ marginTop: 6 }}><ImpactChip impact={m.mood} hi={hi} strong /></div>
        </div>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 12.5 }}>
          {(["strong positive", "positive", "neutral", "negative", "strong negative"] as const).map((k) => (
            <span key={k}><span className={`c-${IMPACT[k].cls}`} style={{ fontWeight: 700 }}>{m.counts[k]}</span> <span className="muted">{hi ? IMPACT[k].hi : IMPACT[k].en}</span></span>))}
        </div>
        <div className="segmented">
          <button className={filter === "important" ? "on" : ""} onClick={() => setFilter("important")}>{hi ? "Zaroori" : "Important"}</button>
          <button className={filter === "filings" ? "on" : ""} onClick={() => setFilter("filings")}>NSE</button>
          <button className={filter === "all" ? "on" : ""} onClick={() => setFilter("all")}>{hi ? "Sab" : "All"}</button>
        </div>
      </div>
      {shown.length === 0 && <div className="empty">{hi ? "Is filter mein koi news nahi." : "Nothing in this filter."}</div>}
      {shown.map((it: any) => (
        <div key={it.id} className="panel" style={{ padding: "12px 14px", display: "grid", gridTemplateColumns: "130px 1fr", gap: 14, alignItems: "start" }}>
          <div style={{ display: "grid", gap: 6, justifyItems: "start" }}>
            <ImpactChip impact={it.impact} hi={hi} />
            <span className="note" style={{ fontSize: 11 }}>{ago(it.published_ts)}</span>
          </div>
          <div>
            <a href={it.url} target="_blank" rel="noreferrer" style={{ color: "var(--text)", fontWeight: 600, lineHeight: 1.4 }}>{it.title}</a>
            <div className="note" style={{ marginTop: 4, display: "flex", gap: 8, flexWrap: "wrap" }}>
              <span style={it.source_kind === "exchange_filing" ? { color: "var(--accent)", fontWeight: 600 } : undefined}>{it.source_kind === "exchange_filing" ? "NSE · official" : it.source}</span>
              <span>· {it.category}</span>
              <span>· {hi ? "kyun" : "why"}: {it.reasons.join(", ")}</span>
            </div>
            {it.reaction && it.reaction.return_pct != null && (
              <div style={{ marginTop: 6, fontSize: 12 }}>
                <span className="muted">{hi ? "Market ka reaction (1 ghanta):" : "Market reaction (next hour):"} </span>
                <b className={it.reaction.return_pct >= 0 ? "up" : "down"}>{it.reaction.return_pct >= 0 ? "+" : ""}{it.reaction.return_pct}%</b>
                {it.reaction.volume_ratio ? <span className="muted"> · {hi ? "volume" : "volume"} {it.reaction.volume_ratio}×</span> : null}
              </div>)}
          </div>
        </div>))}
      <div className="note">{hi
        ? "Impact label headline ke shabdon par based ek andaaza hai (price ki guarantee nahi). Sources: NSE official announcements + Google News (link original publisher par khulta hai)."
        : "Impact labels are an interpretation of the headline's wording, not a price prediction. Sources: NSE official announcements + Google News (links open the original publisher)."}</div>
    </div>
  );
}

function NewsMood({ symbol, hi }: { symbol: string; hi: boolean }) {
  const n = useFetch<any>(`/api/news?symbol=${encodeURIComponent(symbol)}`, [symbol]);
  const top = n.data?.items?.find((i: any) => !i.routine && i.impact !== "neutral");
  return (
    <div className="card">
      <h3>{hi ? "News ka mood" : "News mood"}</h3>
      {!n.data && <div className="note">{n.err ?? "…"}</div>}
      {n.data && <>
        <ImpactChip impact={n.data.mood.mood} hi={hi} strong />
        <div className="note" style={{ marginTop: 6 }}>{n.data.mood.considered} {hi ? "khabrein, pichle 14 din" : "stories, last 14 days"}</div>
        {top && <div style={{ marginTop: 8, fontSize: 12, lineHeight: 1.4 }}><ImpactChip impact={top.impact} hi={hi} /> <span style={{ color: "var(--text-2)" }}>{top.title}</span></div>}
      </>}
    </div>
  );
}
