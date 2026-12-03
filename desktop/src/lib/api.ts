// API client. The bearer token never lives in source: in dev it comes from .env.development,
// in the packaged app the Rust shell hands over a per-launch token via `invoke("api_config")`.
export type Quote = {
  symbol: string; ltp: number; prev_close: number; change: number; change_pct: number;
  volume: number; exchange_ts: number | null; received_ts: number;
  mode: "live" | "delayed" | "demo"; status: "live" | "delayed" | "demo" | "stale" | "offline";
  delay_seconds: number; source: string;
};
export type Bar = { time: number; open: number; high: number; low: number; close: number; volume: number };
export type Instrument = { symbol: string; name: string; sector: string; kind: "equity" | "index"; exchange: string };
export type Watchlist = { id: number; name: string; kind: string; symbols: string[] };

type Cfg = { base: string; token: string };
let cfgPromise: Promise<Cfg> | null = null;

export const isTauri = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
/** Native macOS runner (backend/desktop_app.py: PyObjC panels hosting WKWebView). */
export const isNative = () => typeof window !== "undefined" && new URLSearchParams(location.search).has("native");

type NativeApi = {
  api_config(): Promise<Cfg>; open_popup(symbol: string, x: number): Promise<void>;
  close_popup(): Promise<void>; drag_start(): Promise<void>;
};
type NativeWindow = { __MIT_CFG__?: Cfg; webkit?: { messageHandlers?: { mit?: { postMessage(m: unknown): void } } } };

/** Bridge to the native runner: config is injected at document start; commands go through
 *  WebKit's message handler (window.webkit.messageHandlers.mit). */
export function nativeApi(): Promise<NativeApi> {
  const w = window as unknown as NativeWindow;
  const post = async (m: Record<string, unknown>) => { w.webkit?.messageHandlers?.mit?.postMessage(m); };
  return Promise.resolve({
    api_config: async () => {
      if (!w.__MIT_CFG__) throw new Error("native config missing");
      return w.__MIT_CFG__;
    },
    open_popup: (symbol, x) => post({ cmd: "open_popup", symbol, x }),
    close_popup: () => post({ cmd: "close_popup" }),
    drag_start: () => post({ cmd: "drag_start" }),
  });
}

async function config(): Promise<Cfg> {
  if (!cfgPromise) {
    cfgPromise = (async () => {
      if (isTauri()) {
        const { invoke } = await import("@tauri-apps/api/core");
        return invoke<Cfg>("api_config");
      }
      if (isNative()) return (await nativeApi()).api_config();
      return { base: import.meta.env.VITE_MIT_API ?? "http://127.0.0.1:8765", token: import.meta.env.VITE_MIT_TOKEN ?? "" };
    })();
  }
  return cfgPromise;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const { base, token } = await config();
  const res = await fetch(base + path, {
    ...init,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
    throw new ApiError(res.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

/** POST raw bytes (e.g. an XBRL file) with the same auth as api(). */
export async function apiUpload<T>(path: string, body: ArrayBuffer, headers: Record<string, string>): Promise<T> {
  const { base, token } = await config();
  const res = await fetch(base + path, { method: "POST", body, headers: { Authorization: `Bearer ${token}`, ...headers } });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? res.statusText));
  return data as T;
}

/** Quote stream with exponential-backoff reconnect. Returns a stop function. */
export function streamQuotes(
  symbols: string[],
  onQuotes: (q: Record<string, Quote>) => void,
  onState: (s: "connecting" | "open" | "closed") => void,
  onError?: (message: string) => void,
  onAlert?: (alert: { title: string; message: string; symbol: string }) => void,
): () => void {
  let ws: WebSocket | null = null;
  let stopped = false;
  let attempt = 0;
  let timer: number | undefined;
  const connect = async () => {
    const { base, token } = await config();
    if (stopped) return;
    onState("connecting");
    const url = base.replace(/^http/, "ws") + `/ws/quotes?symbols=${encodeURIComponent(symbols.join(","))}`;
    ws = new WebSocket(url, ["mit.v1", `token.${token}`]);
    ws.onopen = () => { attempt = 0; onState("open"); };
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "quotes") onQuotes(msg.data);
      else if (msg.type === "error") onError?.(msg.message);
      else if (msg.type === "alert") onAlert?.(msg.alert);
    };
    ws.onclose = () => {
      onState("closed");
      if (stopped) return;
      const delay = Math.min(30_000, 500 * 2 ** attempt++) * (0.75 + Math.random() * 0.5);
      timer = window.setTimeout(connect, delay);
    };
  };
  connect();
  return () => { stopped = true; clearTimeout(timer); ws?.close(); };
}

export const fmt = (n: number | null | undefined, d = 2) =>
  n == null || Number.isNaN(n) ? "—" : n.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });

/** Plain money formatting for non-finance readers: ₹2.1 lakh cr, ₹9,450 cr, $1.4 bn. */
export function money(v: number | null | undefined, unit = "INR crore"): string {
  if (v == null || Number.isNaN(v)) return "—";
  const cur = unit.split(" ")[0];
  if (cur === "INR") {
    if (Math.abs(v) >= 100000) return `₹${(v / 100000).toFixed(1)} lakh cr`;
    return `₹${Math.round(v).toLocaleString("en-IN")} cr`;
  }
  const sym = cur === "USD" ? "$" : cur + " ";
  if (Math.abs(v) >= 1000) return `${sym}${(v / 1000).toFixed(1)} bn`;
  return `${sym}${Math.round(v).toLocaleString("en-US")} mn`;
}
