import { useEffect, useState } from "react";
import { api, fmt, money } from "../lib/api";
import OfficialImport from "./OfficialImport";

/* eslint-disable @typescript-eslint/no-explicit-any */
// One section for everything about the business: overall rating, a rating per area in plain words,
// a sales/profit trend, warnings, who it suits — and the full numbers behind a "details" toggle.

const COLOR: Record<string, string> = { good: "var(--good)", ok: "var(--ok)", bad: "var(--bad)", unknown: "var(--none)" };

function useLang(): [boolean, (hi: boolean) => void] {
  const [hi, setHi] = useState((localStorage.getItem("mit.lang") ?? "hinglish") === "hinglish");
  return [hi, (v) => { setHi(v); localStorage.setItem("mit.lang", v ? "hinglish" : "en"); }];
}

function Ring({ value, light }: { value: number | null; light: string }) {
  const r = 40, c = 2 * Math.PI * r, pct = value == null ? 0 : value / 10;
  return (
    <div className="ring">
      <svg width="92" height="92" viewBox="0 0 92 92">
        <circle cx="46" cy="46" r={r} fill="none" stroke="var(--surface-3)" strokeWidth="8" />
        <circle cx="46" cy="46" r={r} fill="none" stroke={COLOR[light]} strokeWidth="8" strokeLinecap="round"
          strokeDasharray={`${c * pct} ${c}`} />
      </svg>
      <div className="val"><div><b>{value == null ? "—" : value.toFixed(1)}</b><small>out of 10</small></div></div>
    </div>
  );
}

function TrendChart({ trend, unit, hi }: { trend: any[]; unit: string; hi: boolean }) {
  const rows = trend.filter((t) => t.revenue != null);
  if (rows.length < 2) return null;
  const max = Math.max(...rows.map((t) => Math.max(t.revenue ?? 0, t.profit ?? 0)), 1);
  const W = 640, H = 170, pad = 22, bw = (W - pad * 2) / rows.length;
  return (
    <div className="panel" style={{ padding: "14px 16px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <div className="label">{hi ? "Saal dar saal bikri aur munafa" : "Sales and profit, year by year"}</div>
        <div className="note">
          <span style={{ display: "inline-block", width: 9, height: 9, borderRadius: 2, background: "var(--accent)", marginRight: 4 }} />{hi ? "Bikri" : "Sales"}
          <span style={{ display: "inline-block", width: 9, height: 9, borderRadius: 2, background: "var(--good)", margin: "0 4px 0 12px" }} />{hi ? "Munafa" : "Profit"}
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H + 20}`} width="100%" style={{ marginTop: 8, display: "block", maxWidth: 720, maxHeight: 210, marginInline: "auto" }} role="img" aria-label="Sales and profit by year">
        <line x1={pad} x2={W - pad} y1={H} y2={H} stroke="var(--border)" />
        {rows.map((t, i) => {
          const x = pad + i * bw, rh = (t.revenue / max) * (H - 10), ph = Math.max(0, ((t.profit ?? 0) / max) * (H - 10));
          return (
            <g key={t.period}>
              <rect x={x + bw * 0.14} y={H - rh} width={bw * 0.36} height={rh} rx="3" fill="var(--accent)" opacity=".85">
                <title>{`${t.period}: ${hi ? "bikri" : "sales"} ${money(t.revenue, unit)}`}</title></rect>
              <rect x={x + bw * 0.52} y={H - ph} width={bw * 0.36} height={ph} rx="3" fill={(t.profit ?? 0) < 0 ? "var(--bad)" : "var(--good)"} opacity=".9">
                <title>{`${t.period}: ${hi ? "munafa" : "profit"} ${money(t.profit, unit)}`}</title></rect>
              <text x={x + bw / 2} y={H + 15} textAnchor="middle" fontSize="10.5" fill="var(--text-3)">{t.period.replace("FY", "’").replace(/^’20/, "’")}</text>
            </g>);
        })}
      </svg>
    </div>
  );
}

export default function BusinessAnalysis({ symbol, kind }: { symbol: string; kind: string }) {
  const [hi, setHi] = useLang();
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const [details, setDetails] = useState(false);

  useEffect(() => {
    if (kind !== "equity") return;
    let off = false;
    setData(null); setErr(null);
    api<any>(`/api/fundamentals/${encodeURIComponent(symbol)}`).then((d) => !off && setData(d)).catch((e) => !off && setErr(String(e.message ?? e)));
    return () => { off = true; };
  }, [symbol, kind, rev]);

  if (kind !== "equity") return <div className="empty">{hi ? "Business analysis companies ke liye hai, index ke liye nahi." : "Business analysis applies to companies, not indices."}</div>;
  if (err) return <div className="empty">{err}</div>;
  if (!data) return <div className="empty">{hi ? "Company ki report taiyaar ho rahi hai…" : "Preparing the company report…"}</div>;
  if (!data.available) return (
    <div className="ba">
      <div className="panel" style={{ padding: 18 }}><b>{hi ? "Is company ka data nahi mila." : "No data found for this company."}</b><div className="note">{data.reason}</div></div>
      <OfficialImport symbol={symbol} onChange={() => setRev((r) => r + 1)} />
    </div>);

  const s = data.simple;
  const kn = s.key_numbers;
  const src = data.import_source === "screener-export" ? "Screener export" : data.import_source === "yahoo" ? "Yahoo (auto)" : data.import_source || "imported";
  const t = (en: string, h: string) => (hi ? h : en);

  return (
    <div className="ba">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div className="label">{t("Business analysis", "Business analysis")}</div>
        <div className="segmented">
          <button className={hi ? "on" : ""} onClick={() => setHi(true)}>Hinglish</button>
          <button className={!hi ? "on" : ""} onClick={() => setHi(false)}>English</button>
        </div>
      </div>

      <div className="panel ba-hero">
        <Ring value={s.overall} light={s.business} />
        <div>
          <div style={{ fontSize: 17, fontWeight: 600 }}>{data.company.name}</div>
          <div className="ba-verdicts">
            <span className={`chip ${s.business}`}>● {hi ? s.business_hi : s.business_en}</span>
            <span className={`chip ${s.price}`}>● {hi ? s.price_hi : s.price_en}</span>
          </div>
          <div style={{ color: "var(--text-2)" }}>{hi ? s.one_line_hi : s.one_line_en}</div>
          {data.company.business?.description && <div style={{ color: "var(--text-2)", marginTop: 6, fontSize: 12.5 }}>{data.company.business.description}</div>}
        </div>
      </div>

      <div className="stats">
        <div className="panel stat"><div className="label">{t("Sales", "Bikri")} {kn.period ? `· ${kn.period}` : ""}</div><div className="v">{money(kn.revenue, kn.unit)}</div></div>
        <div className="panel stat"><div className="label">{t("Profit", "Munafa")} {kn.period ? `· ${kn.period}` : ""}</div><div className={"v " + ((kn.profit ?? 0) < 0 ? "down" : "")}>{money(kn.profit, kn.unit)}</div></div>
        <div className="panel stat"><div className="label">{t("Company value", "Company ki keemat")}</div><div className="v">{money(kn.market_cap_cr, "INR crore")}</div></div>
        <div className="panel stat"><div className="label">{t("Data", "Data")}</div><div className="v">{kn.years} {t("years", "saal")}</div><div className="note">{src}{data.official?.filings ? " + NSE" : ""}</div></div>
      </div>

      <div className="areas">
        {s.areas.map((a: any) => (
          <div key={a.key} className="panel area">
            <div className="area-top">
              <div>
                <div className="area-title">{hi ? a.title_hi : a.title_en}</div>
                <div className="area-q">{hi ? a.question_hi : a.question_en}</div>
              </div>
              <div className={`area-score c-${a.light}`}>{a.rating == null ? "—" : `${a.rating.toFixed(1)}`}<span className="note">/10</span></div>
            </div>
            <div className="bar"><i className={`bg-${a.light}`} style={{ width: `${(a.rating ?? 0) * 10}%` }} /></div>
            <p>{hi ? a.text_hi : a.text_en}</p>
          </div>
        ))}
      </div>

      <TrendChart trend={s.trend} unit={kn.unit} hi={hi} />

      <div className="two-col">
        <div className="panel list-box">
          <div className="label">⚠ {t("Things to watch", "Dhyaan dene wali baatein")}</div>
          {(hi ? s.warnings_hi : s.warnings_en).length
            ? <ul>{(hi ? s.warnings_hi : s.warnings_en).map((w: string, i: number) => <li key={i}>{w}</li>)}</ul>
            : <div className="note" style={{ marginTop: 8 }}>{t("No warning signs in the available data.", "Available data mein koi khatre ka sanket nahi.")}</div>}
        </div>
        <div className="panel list-box">
          <div className="label">{t("Suits investors looking for", "Kis tarah ke investor ke liye")}</div>
          {(hi ? s.suits_hi : s.suits_en).length
            ? <ul>{(hi ? s.suits_hi : s.suits_en).map((w: string, i: number) => <li key={i}>{w}</li>)}</ul>
            : <div className="note" style={{ marginTop: 8 }}>{t("No investing style is a clear fit.", "Koi khaas style fit nahi hui.")}</div>}
        </div>
      </div>

      <div className="note">{t("Ratings: 7–10 good, 4–7 okay, below 4 weak. Price is rated separately from business quality. For learning, not investment advice.",
        "Rating: 7–10 accha, 4–7 theek, 4 se neeche kamzor. Daam ko business quality se alag rate kiya gaya hai. Ye seekhne ke liye hai, salah nahi.")}</div>
      <button className="details-toggle" onClick={() => setDetails(!details)}>{details ? t("Hide details", "Details chhupayein") : t("Show all numbers & sources", "Saare numbers aur sources dekhein")}</button>
      {details && <Details d={data} symbol={symbol} onChange={() => setRev((r) => r + 1)} />}
    </div>
  );
}

function Details({ d, symbol, onChange }: { d: any; symbol: string; onChange: () => void }) {
  const v = d.valuation ?? {};
  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div className="panel" style={{ padding: 14, overflowX: "auto" }}>
        <div className="label" style={{ marginBottom: 6 }}>Financials · {d.company.unit}</div>
        <table className="grid"><thead><tr><th>Metric</th>{d.metric_table.periods.map((p: string) => <th key={p} className="r">{p}</th>)}</tr></thead><tbody>
          {d.metric_table.rows.map((r: any) => (
            <tr key={r.key}><td title={r.formula}>{r.label} <span className="note">{r.unit}</span></td>
              {r.values.map((x: any, i: number) => <td key={i} className="r num">{x == null ? <span className="muted">—</span> : fmt(x, r.unit === "x" ? 2 : 1)}</td>)}</tr>))}
        </tbody></table>
        <div className="note" style={{ marginTop: 8 }}>
          Valuation (as of {v.as_of ?? "—"}{v.rolled_from ? `, rolled forward from ${v.rolled_from}` : ""}): P/E {fmt(v.pe, 1)} · usual P/E {fmt(v.pe_5y_median, 1)} ·
          P/B {fmt(v.pb, 2)} · EV/EBITDA {fmt(v.ev_ebitda, 1)} · sector P/E {fmt(v.sector_pe_median, 1)} · dividend yield {v.dividend_yield_pct == null ? "—" : fmt(v.dividend_yield_pct, 2) + "%"}
        </div>
      </div>
      <div className="panel" style={{ padding: 14 }}>
        <div className="label" style={{ marginBottom: 6 }}>Investing-style checks</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 10 }}>
          {d.strategies.map((st: any) => (
            <div key={st.name} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 10 }}>
              <b>{st.name}</b> <span className="note">· {st.fit == null ? "not enough data" : `${st.fit}/100 · ${st.verdict}`}</span>
              {st.passed.map((r: any, i: number) => <div key={"p" + i} style={{ fontSize: 12 }}><span className="pill pass">✓</span> {r.rule}</div>)}
              {st.failed.map((r: any, i: number) => <div key={"f" + i} style={{ fontSize: 12 }}><span className="pill fail">✗</span> {r.rule}</div>)}
              {st.missing.map((r: any, i: number) => <div key={"m" + i} style={{ fontSize: 12 }}><span className="pill missing">?</span> {r.rule}</div>)}
            </div>))}
        </div>
      </div>
      {d.red_flags.length > 0 && (
        <div className="panel" style={{ padding: 14 }}>
          <div className="label" style={{ marginBottom: 6 }}>Red-flag evidence</div>
          <table className="grid"><tbody>{d.red_flags.map((r: any, i: number) => <tr key={i}><td><span className={"pill " + (r.severity === "high" ? "fail" : "missing")}>{r.severity}</span></td><td>{r.title}</td><td className="note">{r.detail}</td></tr>)}</tbody></table>
        </div>)}
      <div className="note">Sources: {d.sources.map((s: any) => s.url ? <a key={s.id} href={s.url} target="_blank" rel="noreferrer" style={{ marginRight: 10 }}>{s.title} ({s.date})</a> : <span key={s.id} style={{ marginRight: 10 }}>{s.title} ({s.date})</span>)}
        {d.company.data_gaps?.length ? <> · Not available: {d.company.data_gaps.join("; ")}</> : null}</div>
      <OfficialImport symbol={symbol} onChange={onChange} />
    </div>
  );
}
