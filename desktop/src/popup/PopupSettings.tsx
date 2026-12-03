import { useEffect, useState } from "react";
import DataSource from "../components/DataSource";
import AlertsPanel from "../components/AlertsPanel";
import TickerStocks from "../components/TickerStocks";
import { isNative } from "../lib/api";
import { getTheme, setTheme, Theme } from "../lib/theme";
import { loadTapePrefs, TAPE_PREFS_KEY } from "../ticker/feed";

type Section = "data" | "ticker" | "alerts" | "look";
const post = (m: Record<string, unknown>) =>
  (window as unknown as { webkit?: { messageHandlers?: { mit?: { postMessage(m: unknown): void } } } }).webkit?.messageHandlers?.mit?.postMessage(m);

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "150px 1fr", gap: 14, alignItems: "center", padding: "11px 0", borderBottom: "1px solid var(--border)" }}>
      <div><div style={{ fontWeight: 500 }}>{label}</div>{hint && <div className="note" style={{ fontSize: 11.5 }}>{hint}</div>}</div>
      <div>{children}</div>
    </div>
  );
}

function Slider({ value, min, max, step = 1, onChange, suffix = "" }: { value: number; min: number; max: number; step?: number; onChange: (v: number) => void; suffix?: string }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 48px", gap: 10, alignItems: "center" }}>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} style={{ padding: 0, accentColor: "var(--accent)" }} />
      <span className="num" style={{ textAlign: "right", color: "var(--text-2)" }}>{value}{suffix}</span>
    </div>
  );
}

/** Compact settings dialog: data source & API, ticker, appearance. */
export default function PopupSettings({ onClose }: { onClose: () => void }) {
  const [sec, setSec] = useState<Section>("data");
  const [tape, setTape] = useState(loadTapePrefs());
  const [height, setHeight] = useState(40);
  const [width, setWidth] = useState(100);
  const [login, setLogin] = useState(false);
  const [firstRun, setFirstRun] = useState(false);
  const [theme, setT] = useState<Theme>(getTheme());
  const [lang, setLang] = useState(localStorage.getItem("mit.lang") ?? "hinglish");
  const native = isNative();

  useEffect(() => {
    const h = () => {
      const l = (window as unknown as { __mitLayout?: { height?: number; width_frac?: number } }).__mitLayout;
      if (l?.height) setHeight(Math.round(l.height));
      if (l?.width_frac) setWidth(Math.round(l.width_frac * 100));
      const ll = l as { login?: boolean; first_run?: boolean } | undefined;
      if (ll?.login !== undefined) setLogin(!!ll.login);
      if (ll?.first_run) { setFirstRun(true); setSec("data"); }
    };
    h();
    window.addEventListener("mit-layout", h);
    return () => window.removeEventListener("mit-layout", h);
  }, []);

  const setPref = (k: keyof typeof tape, v: number) => {
    const n = { ...tape, [k]: v };
    setTape(n);
    localStorage.setItem(TAPE_PREFS_KEY, JSON.stringify(n)); // the ticker window listens for this
  };

  return (
    <div className="popup settings-pop">
      <header className="popup-head" data-tauri-drag-region style={{ flexDirection: "column", alignItems: "stretch", gap: 12, paddingBottom: 0 }}>
        <div style={{ display: "flex", alignItems: "center" }}>
          <div>
            <div style={{ fontSize: 16, fontWeight: 700 }}>Settings</div>
            <div className="note">Market Terminal</div>
          </div>
          <button className="ghost icon" style={{ marginLeft: "auto" }} onClick={onClose} title="Close (Esc)">✕</button>
        </div>
        <nav className="tabs" style={{ padding: 0, borderBottom: "none", background: "transparent" }}>
          {([["data", "Data source"], ["ticker", "Ticker"], ["alerts", "Alerts"], ["look", "Appearance"]] as [Section, string][]).map(([k, l]) =>
            <button key={k} className={sec === k ? "on" : ""} onClick={() => setSec(k)}>{l}</button>)}
        </nav>
      </header>

      <div style={{ overflow: "auto", padding: "16px 20px 20px" }}>
        {sec === "data" && firstRun && (
          <div className="panel" style={{ padding: "14px 16px", marginBottom: 12, borderColor: "var(--accent)" }}>
            <div style={{ fontWeight: 700, fontSize: 15 }}>👋 Welcome to Market Terminal</div>
            <div style={{ color: "var(--text-2)", margin: "6px 0 8px" }}>The ticker is already running with <b>free Yahoo prices</b> (they can lag). For <b>live prices</b>, connect your broker:</div>
            <ol style={{ margin: 0, paddingLeft: 18, color: "var(--text-2)", display: "grid", gap: 3 }}>
              <li>On smartapi.angelone.in create an app (type: Market Feeds) and copy its <b>API key</b>.</li>
              <li>On the same site choose <b>Enable TOTP</b> and copy the text key shown under the QR code.</li>
              <li>Open <b>Angel One SmartAPI</b> below, fill the four fields, then <b>Save → Use this source</b>.</li>
            </ol>
            <div className="note" style={{ marginTop: 8 }}>Tip: right-click the ticker any time to come back here. Click a stock on the ticker for its full report.</div>
          </div>
        )}
        {sec === "data" && <DataSource />}

        {sec === "ticker" && (
          <div>
            <div className="label" style={{ marginBottom: 8 }}>Stocks on the ticker</div>
            <TickerStocks />
            <div className="label" style={{ margin: "18px 0 0" }}>Look & position</div>
            <Row label="Scroll speed"><Slider value={tape.speed} min={10} max={300} onChange={(v) => setPref("speed", v)} /></Row>
            <Row label="Text size" hint="Also follows the height"><Slider value={tape.fontSize} min={10} max={24} onChange={(v) => setPref("fontSize", v)} suffix="px" /></Row>
            <Row label="Spacing"><Slider value={tape.gap} min={10} max={80} onChange={(v) => setPref("gap", v)} suffix="px" /></Row>
            <Row label="Height" hint={native ? "Thin or thick line · or drag the ticker's top edge" : "Desktop app only"}>
              <Slider value={height} min={24} max={72} suffix="px" onChange={(v) => { setHeight(v); if (native) post({ cmd: "set_height", px: v }); }} />
            </Row>
            <Row label="Width" hint={native ? "Share of the monitor it's on — fits any screen" : "Desktop app only"}>
              <Slider value={width} min={25} max={100} step={5} suffix="%" onChange={(v) => { setWidth(v); if (native) post({ cmd: "set_width", frac: v / 100 }); }} />
            </Row>
            <Row label="Position" hint="Drag ⋮⋮ to place it anywhere — it re-fits on any monitor">
              <div className="segmented">
                <button onClick={() => post({ cmd: "dock", edge: "bottom" })} disabled={!native}>Dock bottom</button>
                <button onClick={() => post({ cmd: "dock", edge: "top" })} disabled={!native}>Dock top</button>
              </div>
            </Row>
            <div className="note" style={{ marginTop: 12 }}>Hover pauses the ticker · click a stock for details · right-click for settings.</div>
          </div>
        )}

        {sec === "alerts" && <AlertsPanel />}

        {sec === "look" && (
          <div>
            <Row label="Theme">
              <div className="segmented">
                <button className={theme === "light" ? "on" : ""} onClick={() => { setTheme("light"); setT("light"); }}>☀ Light</button>
                <button className={theme === "dark" ? "on" : ""} onClick={() => { setTheme("dark"); setT("dark"); }}>☾ Dark</button>
              </div>
            </Row>
            <Row label="Start at login" hint={native ? "Open Market Terminal automatically after you log in" : "Desktop app only"}>
              <div className="segmented">
                <button className={login ? "on" : ""} disabled={!native} onClick={() => { setLogin(true); post({ cmd: "set_login", on: true }); }}>On</button>
                <button className={!login ? "on" : ""} disabled={!native} onClick={() => { setLogin(false); post({ cmd: "set_login", on: false }); }}>Off</button>
              </div>
            </Row>
            <Row label="Language" hint="For explanations">
              <div className="segmented">
                <button className={lang === "hinglish" ? "on" : ""} onClick={() => { setLang("hinglish"); localStorage.setItem("mit.lang", "hinglish"); }}>Hinglish</button>
                <button className={lang === "en" ? "on" : ""} onClick={() => { setLang("en"); localStorage.setItem("mit.lang", "en"); }}>English</button>
              </div>
            </Row>
          </div>
        )}
      </div>
    </div>
  );
}
