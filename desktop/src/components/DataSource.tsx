import { useEffect, useState } from "react";
import { api } from "../lib/api";

type Field = { key: string; label: string; secret: boolean; is_set: boolean };
type Provider = { id: string; label: string; kind: string; status: string; note: string; active: boolean; configured: boolean; fields: Field[] };
type Info = { active: string; mode: string; error: string | null; providers: Provider[] };

const SHORT: Record<string, string> = {
  angel: "Live prices from your Angel One account", kite: "Live prices from your Zerodha account",
  yahoo: "Free, no key needed · may lag", demo: "Fake prices for offline testing",
};

/** Choose the price source and enter your own API details (stored only in the macOS Keychain). */
export default function DataSource() {
  const [info, setInfo] = useState<Info | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const load = () => api<Info>("/api/provider").then((d) => { setInfo(d); setOpen((o) => o ?? d.active); }).catch((e) => setMsg({ ok: false, text: e.message }));
  useEffect(() => { load(); }, []);

  const save = async (p: Provider) => {
    const fields = Object.fromEntries(p.fields.map((f) => [f.key, vals[f.key] ?? ""]).filter(([, v]) => v));
    if (!Object.keys(fields).length) { setMsg({ ok: false, text: "Enter at least one field." }); return; }
    setBusy(p.id + ":save");
    try {
      await api("/api/provider/credentials", { method: "POST", body: JSON.stringify({ fields }) });
      setVals((v) => { const n = { ...v }; p.fields.forEach((f) => delete n[f.key]); return n; });
      setMsg({ ok: true, text: "Saved to your Mac's Keychain." });
      await load();
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(""); }
  };
  const use = async (p: Provider) => {
    setBusy(p.id + ":use"); setMsg(null);
    try {
      await api("/api/provider", { method: "PUT", body: JSON.stringify({ id: p.id }) });
      setMsg({ ok: true, text: `Now using ${p.label}.` });
      await load();
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(""); }
  };
  const clear = async (p: Provider) => {
    await api(`/api/provider/credentials/${p.id}`, { method: "DELETE" });
    setMsg({ ok: true, text: "Saved details removed." });
    load();
  };

  if (!info) return <div className="note">Loading…</div>;
  return (
    <div style={{ display: "grid", gap: 8 }}>
      {info.error && <div className="down note">Startup error: {info.error}</div>}
      {info.providers.map((p) => {
        const expanded = open === p.id;
        return (
          <div key={p.id} className="panel" style={{ borderColor: p.active ? "var(--accent)" : undefined, overflow: "hidden" }}>
            <button onClick={() => setOpen(expanded ? null : p.id)} className="ghost"
              style={{ width: "100%", display: "flex", alignItems: "center", gap: 10, padding: "11px 14px", borderRadius: 0, textAlign: "left" }}>
              <span style={{ width: 10, height: 10, borderRadius: 5, flex: "none", background: p.active ? "var(--good)" : p.configured ? "var(--text-3)" : "var(--surface-3)" }} />
              <span style={{ flex: 1, minWidth: 0 }}>
                <span style={{ color: "var(--text)", fontWeight: 600 }}>{p.label}</span>
                <span className="note" style={{ display: "block" }}>{SHORT[p.id] ?? p.note}</span>
              </span>
              {p.active ? <span className="chip good" style={{ fontSize: 11 }}>In use</span>
                : p.status !== "working" ? <span className="pill">{p.status}</span> : null}
              <span className="note" style={{ fontSize: 11 }}>{expanded ? "▲" : "▼"}</span>
            </button>
            {expanded && (
              <div style={{ padding: "4px 14px 14px", borderTop: "1px solid var(--border)", display: "grid", gap: 10 }}>
                <div className="note" style={{ marginTop: 8 }}>{p.note}</div>
                {p.fields.length > 0 && (
                  <form onSubmit={(e) => { e.preventDefault(); save(p); }} autoComplete="off"
                    style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                    {p.fields.map((f) => (
                      <label key={f.key} style={{ display: "grid", gap: 4 }}>
                        <span className="label" style={{ textTransform: "none", letterSpacing: 0, fontSize: 11.5 }}>{f.label} {f.is_set && <span className="up">✓ saved</span>}</span>
                        <input type={f.secret ? "password" : "text"} autoComplete="off" spellCheck={false}
                          placeholder={f.is_set ? "Saved — type to replace" : "Not set"}
                          value={vals[f.key] ?? ""} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />
                      </label>
                    ))}
                    <div style={{ gridColumn: "1 / -1", display: "flex", gap: 8, justifyContent: "flex-end" }}>
                      {p.fields.some((f) => f.is_set) && <button type="button" className="ghost" onClick={() => clear(p)}>Remove saved</button>}
                      <button type="submit" disabled={!!busy}>{busy === p.id + ":save" ? "Saving…" : "Save"}</button>
                      {!p.active && <button type="button" className="primary" disabled={!p.configured || !!busy} onClick={() => use(p)}>
                        {busy === p.id + ":use" ? "Connecting…" : "Use this source"}</button>}
                    </div>
                  </form>
                )}
                {p.fields.length === 0 && !p.active && (
                  <div style={{ display: "flex", justifyContent: "flex-end" }}>
                    <button className="primary" disabled={!!busy} onClick={() => use(p)}>{busy === p.id + ":use" ? "Connecting…" : "Use this source"}</button>
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
      {msg && <div className={msg.ok ? "up" : "down"} style={{ fontSize: 12.5 }}>{msg.text}</div>}
      <div className="note">API details stay in your Mac's Keychain — never in files, never shown again.</div>
    </div>
  );
}
