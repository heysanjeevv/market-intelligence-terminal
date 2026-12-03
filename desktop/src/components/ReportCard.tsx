/* eslint-disable @typescript-eslint/no-explicit-any */
// Plain-language company report card for non-finance users: traffic lights + one sentence each.

const DOT: Record<string, string> = { good: "#22c55e", ok: "#f59e0b", bad: "#ef4444", unknown: "#6b7280" };

export function Verdicts({ simple, hi }: { simple: any; hi: boolean }) {
  return (
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      <span className="pill" style={{ background: DOT[simple.business] + "33", color: DOT[simple.business], fontSize: 13, padding: "2px 10px" }}>
        {hi ? simple.business_hi : simple.business_en}</span>
      <span className="pill" style={{ background: DOT[simple.price] + "33", color: DOT[simple.price], fontSize: 13, padding: "2px 10px" }}>
        {hi ? simple.price_hi : simple.price_en}</span>
    </div>
  );
}

export default function ReportCard({ simple, hi, onDetails }: { simple: any; hi: boolean; onDetails?: () => void }) {
  if (!simple) return null;
  return (
    <div>
      <Verdicts simple={simple} hi={hi} />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 8, marginTop: 10 }}>
        {simple.cards.map((c: any) => (
          <div key={c.key} style={{ border: "1px solid var(--border)", borderLeft: `4px solid ${DOT[c.light]}`, borderRadius: 6, padding: "8px 10px", background: "var(--surface-2)" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 600 }}>
              <span style={{ width: 10, height: 10, borderRadius: 5, background: DOT[c.light], display: "inline-block" }} />
              {hi ? c.title_hi : c.title_en}
            </div>
            <div style={{ marginTop: 4, lineHeight: 1.45 }}>{hi ? c.text_hi : c.text_en}</div>
          </div>
        ))}
      </div>
      {(hi ? simple.warnings_hi : simple.warnings_en).length > 0 && (
        <div style={{ marginTop: 10 }}>
          <b>{hi ? "⚠ Dhyaan dene wali baatein" : "⚠ Things to watch"}</b>
          <ul style={{ margin: "4px 0 0 18px", padding: 0 }}>
            {(hi ? simple.warnings_hi : simple.warnings_en).map((w: string, i: number) => <li key={i}>{w}</li>)}
          </ul>
        </div>
      )}
      {(hi ? simple.suits_hi : simple.suits_en).length > 0 && (
        <div style={{ marginTop: 8 }}>
          <b>{hi ? "Kis tarah ke investor ke liye theek:" : "Suits investors who want:"}</b> {(hi ? simple.suits_hi : simple.suits_en).join(" · ")}
        </div>
      )}
      <div className="note" style={{ marginTop: 8 }}>
        {hi ? "Green = accha, peela = theek, laal = kamzor, grey = data nahi. Ye seekhne ke liye hai, salah nahi."
            : "Green = good, yellow = okay, red = weak, grey = no data. For learning, not advice."}
        {onDetails && <> {" "}<button onClick={onDetails}>{hi ? "Poori details dekhein" : "Show details"}</button></>}
      </div>
    </div>
  );
}
