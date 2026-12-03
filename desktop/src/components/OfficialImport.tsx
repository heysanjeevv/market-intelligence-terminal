import { useEffect, useState } from "react";
import { api, apiUpload, fmt } from "../lib/api";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Official = { filings: { id: string; filename: string; consolidated: boolean | null; period_ends: string[]; imported_at: string }[];
  periods: string[]; shareholding: string[]; description: { text: string; source: string; date: string } | null };

function upload(symbol: string, file: File): Promise<any> {
  return file.arrayBuffer().then((buf) => apiUpload<any>(`/api/fundamentals/${encodeURIComponent(symbol)}/xbrl`, buf,
    { "Content-Type": "application/xml", "X-Filename": file.name }));
}

/** Import official exchange filings (XBRL) and an annual-report description for one company. */
export default function OfficialImport({ symbol, onChange }: { symbol: string; onChange: () => void }) {
  const [info, setInfo] = useState<Official | null>(null);
  const [log, setLog] = useState<{ ok: boolean; text: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [desc, setDesc] = useState("");
  const [descSrc, setDescSrc] = useState("Annual report");

  const [feed, setFeed] = useState<any>(null);
  const [scr, setScr] = useState<any>(null);
  const load = () => {
    api<Official>(`/api/fundamentals/${encodeURIComponent(symbol)}/official`).then(setInfo).catch(() => setInfo(null));
    api<any>("/api/official/feed").then(setFeed).catch(() => setFeed(null));
    api<any>("/api/screener/watch").then(setScr).catch(() => setScr(null));
  };
  useEffect(() => { load(); setLog([]); }, [symbol]); // eslint-disable-line react-hooks/exhaustive-deps

  const importFiles = async (files: FileList) => {
    setBusy(true);
    const out: { ok: boolean; text: string }[] = [];
    for (const f of Array.from(files)) {
      try {
        const r = await upload(symbol, f);
        const yrs = r.extracted.filter((p: any) => p.months === 12).map((p: any) => p.period_end);
        const qs = r.extracted.filter((p: any) => p.months === 3).map((p: any) => p.period_end);
        const first = r.extracted.find((p: any) => p.months === 12) ?? r.extracted[0];
        const sample = first ? Object.entries(first).filter(([k]) => !["period_end", "months"].includes(k)).slice(0, 6)
          .map(([k, v]) => `${k} ${typeof v === "number" ? fmt(v, 2) : v}`).join(", ") : "";
        out.push({ ok: true, text: `${f.name}: ${r.company_in_file?.consolidated === true ? "consolidated" : r.company_in_file?.consolidated === false ? "standalone" : "type not stated"} · ` +
          `${yrs.length ? `years ${yrs.join(", ")}` : ""}${qs.length ? ` quarters ${qs.join(", ")}` : ""}` +
          `${r.shareholding.length ? ` · shareholding ${r.shareholding.map((s: any) => `${s.period}: promoter ${s.promoter_pct ?? "?"}%, pledged ${s.pledged_pct ?? "?"}%`).join("; ")}` : ""}` +
          `${sample ? ` · e.g. ${sample}` : ""} · ${r.matched_elements.length} tags read, ${r.unmatched_numeric_elements} not used` });
      } catch (e) { out.push({ ok: false, text: `${f.name}: ${(e as Error).message}` }); }
    }
    setLog(out); setBusy(false); load(); onChange();
  };

  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: 6, padding: 10, marginTop: 10 }}>
      <b>Official data (exchange filings)</b>
      {feed && (
        <div style={{ fontSize: 12, margin: "4px 0" }}>
          {feed.enabled
            ? <span className="up">● Auto-update ON: </span>
            : <span className="muted">● Auto-update off. </span>}
          <span className="note">checks NSE's official results feed every {feed.interval_minutes} min and imports new filings of your companies automatically
            {feed.last_poll ? ` · last checked ${new Date(feed.last_poll * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}` : " · first check shortly"}
            {feed.last_error ? ` · last error: ${feed.last_error}` : ""}</span>{" "}
          <button disabled={busy} onClick={async () => { setBusy(true); try { await api("/api/official/feed/check", { method: "POST" }); } finally { setBusy(false); load(); onChange(); } }}>Check now</button>
          {(feed.events ?? []).filter((e: any) => e.symbol === symbol).slice(0, 3).map((e: any, i: number) => (
            <div key={i} className={e.result === "imported" ? "up" : "note"}>
              {e.result === "imported" ? "✓ auto-imported" : e.result} · {e.published} · {e.kind}{e.detail ? ` · ${e.detail}` : ""}
            </div>))}
        </div>
      )}
      <p className="note" style={{ margin: "4px 0" }}>Older filings (history): download this company's <b>Financial Results</b> and <b>Shareholding Pattern</b> XBRL files from the NSE or BSE
        website (corporate filings), then pick them here. Several files at once are fine. Prefer consolidated results; add older years to build 10-year history.
        Official figures override auto-fetched ones. Check the extracted numbers below against the filing PDF.</p>
      <input type="file" multiple accept=".xml,.xbrl,application/xml,text/xml" disabled={busy}
        onChange={(e) => { if (e.target.files?.length) importFiles(e.target.files); e.target.value = ""; }} />
      {busy && <span className="note"> Reading filings…</span>}
      {log.map((l, i) => <div key={i} className={l.ok ? "up" : "down"} style={{ fontSize: 12, marginTop: 4 }}>{l.ok ? "✓ " : "✗ "}{l.text}</div>)}
      {info && info.filings.length > 0 && (
        <div className="note" style={{ marginTop: 6 }}>
          Imported: {info.filings.map((f) => `${f.filename} (${f.consolidated ? "consolidated" : f.consolidated === false ? "standalone" : "?"})`).join(" · ")}
          {" "}<button onClick={async () => { await api(`/api/fundamentals/${encodeURIComponent(symbol)}/official`, { method: "DELETE" }); load(); onChange(); }}>Remove official data</button>
        </div>
      )}
      <div style={{ marginTop: 10 }}>
        <b style={{ fontSize: 12 }}>10+ years of history (Screener.in export)</b>
        <div className="note">On this company's Screener.in page click <b>Export to Excel</b> (needs a free Screener login).
          {scr?.enabled ? <> The app watches <code>{scr.folder}</code> and imports new exports automatically within ~10 seconds.</> : null} Or pick the file here:</div>
        <input type="file" accept=".xlsx" disabled={busy} onChange={async (e) => {
          const file = e.target.files?.[0]; e.target.value = "";
          if (!file) return;
          setBusy(true);
          try {
            const r = await apiUpload<any>(`/api/fundamentals/${encodeURIComponent(symbol)}/screener`, await file.arrayBuffer(),
              { "Content-Type": "application/octet-stream", "X-Filename": file.name });
            setLog([{ ok: true, text: `${file.name}: ${r.years.length} years (${r.years[0]} → ${r.years[r.years.length - 1]}), ${r.quarters} quarters imported for ${r.symbol}` }]);
          } catch (err) { setLog([{ ok: false, text: `${file.name}: ${(err as Error).message}` }]); }
          setBusy(false); load(); onChange();
        }} />
        {(scr?.events ?? []).filter((e: any) => e.symbol === symbol || !e.symbol).slice(0, 2).map((e: any, i: number) => (
          <div key={i} className={e.result === "imported" ? "up" : "note"} style={{ fontSize: 12 }}>
            {e.result === "imported" ? `✓ auto-imported ${e.file} (${e.years} years)` : `${e.file}: ${e.result}${e.detail ? " — " + e.detail : ""}`}</div>))}
      </div>
      <div style={{ marginTop: 8 }}>
        <b style={{ fontSize: 12 }}>Business description</b> {info?.description && <span className="up">✓ saved ({info.description.source}, {info.description.date})</span>}
        <textarea value={desc} onChange={(e) => setDesc(e.target.value)} rows={2} placeholder="Paste 'what the company does' from its annual report"
          style={{ width: "100%", marginTop: 4, background: "var(--surface-2)", color: "var(--text)", border: "1px solid var(--border)", borderRadius: 4, font: "inherit" }} />
        <input value={descSrc} onChange={(e) => setDescSrc(e.target.value)} placeholder="Source, e.g. Annual report FY2025" style={{ width: 260 }} />{" "}
        <button disabled={!desc.trim()} onClick={async () => {
          await api(`/api/fundamentals/${encodeURIComponent(symbol)}/description`, { method: "PUT", body: JSON.stringify({ text: desc, source: descSrc }) });
          setDesc(""); load(); onChange();
        }}>Save description</button>
      </div>
    </div>
  );
}
