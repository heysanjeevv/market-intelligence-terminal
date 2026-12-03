import { api, streamQuotes, Quote, Watchlist } from "../lib/api";
import { DEFAULT_TAPE, TapeOptions, TickerTape } from "./TickerTape";

export const TAPE_PREFS_KEY = "mit.tape.prefs";
export const TAPE_MODE_KEY = "mit.tape.mode"; // watchlist name, or "All"

export function loadTapePrefs(): TapeOptions {
  try { return { ...DEFAULT_TAPE, ...JSON.parse(localStorage.getItem(TAPE_PREFS_KEY) ?? "{}") }; }
  catch { return DEFAULT_TAPE; }
}

function badgeFor(qs: Quote[], conn: string): string {
  if (conn !== "open") return conn === "connecting" ? "CONNECTING" : "OFFLINE · reconnecting";
  const mode = qs[0]?.status ?? "demo";
  const t = new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false });
  const lastTrade = Math.max(0, ...qs.map((q) => q.exchange_ts ?? 0));
  const lt = lastTrade ? new Date(lastTrade * 1000).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false, hour: "2-digit", minute: "2-digit" }) : "—";
  if (mode === "demo") return "DEMO · synthetic data";
  if (qs[0]?.source.includes("unofficial")) return `YAHOO · unofficial · last trade ${lt} IST`;
  if (mode === "delayed") return `DELAYED ${Math.round((qs[0].delay_seconds ?? 0) / 60)}m · ${t} IST`;
  if (qs.some((q) => q.status === "stale")) return `STALE · ${t} IST`;
  return `LIVE · ${t} IST`;
}

/** Connects a TickerTape to the quote stream for the chosen ticker mode. Returns a stop function. */
export async function attachFeed(tape: TickerTape): Promise<() => void> {
  const lists = await api<Watchlist[]>("/api/watchlists");
  const mode = localStorage.getItem(TAPE_MODE_KEY) ?? "All";
  const idx = lists.find((l) => l.name === "Indices")?.symbols ?? [];
  const n50 = lists.find((l) => l.name === "Nifty 50")?.symbols ?? [];
  const chosen = lists.find((l) => l.name === mode)?.symbols;
  const symbols = chosen && chosen.length ? chosen : [...idx, ...n50];
  let conn = "connecting";
  let alertUntil = 0;
  const latest: Record<string, Quote> = {};
  tape.setBadge("CONNECTING");
  return streamQuotes(
    symbols,
    (qs) => {
      Object.assign(latest, qs);
      const ordered = symbols.map((s) => latest[s]).filter(Boolean);
      tape.setItems(ordered.map((q) => ({ symbol: q.symbol, ltp: q.ltp, change: q.change, changePct: q.change_pct, status: q.status })));
      if (Date.now() > alertUntil) tape.setBadge(badgeFor(ordered, conn));
    },
    (s) => { conn = s; if (s !== "open") tape.setBadge(badgeFor([], s)); },
    (err) => tape.setBadge(`DATA ERROR · ${err.slice(0, 60)} · showing last prices`),
    (a) => { alertUntil = Date.now() + 10_000; tape.setBadge(`🔔 ${a.title}`); },
  );
}
