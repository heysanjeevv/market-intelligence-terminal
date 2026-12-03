# Market Intelligence Terminal — Architecture (Phase 1)

## 1. System overview

```
┌──────────────────────────── Desktop (Tauri 2) ────────────────────────────┐
│  Rust shell (src-tauri)                                                   │
│   • ticker window: undecorated, always-on-top, full monitor width,        │
│     bottom-anchored, visible on all Spaces, skip taskbar                  │
│   • main window: terminal dashboard                                       │
│   • tray menu (show/hide ticker, move monitor, open terminal, quit)       │
│   • autostart plugin, single instance                                     │
│   • spawns the analytics sidecar with a random per-launch bearer token    │
│   • reads/writes provider secrets in macOS Keychain / Windows Cred. Mgr.  │
│                                                                           │
│  WebView (React + TypeScript)                                             │
│   • ticker.html  → <canvas> renderer, pre-rendered strip, rAF blit loop   │
│   • index.html   → dashboard: watchlists | chart | trend/news/score       │
│                    + bottom tabs (fundamentals, strategy, signals, risks) │
└───────────────┬───────────────────────────────────────────────────────────┘
                │ HTTP + WebSocket on 127.0.0.1, Bearer token
┌───────────────▼──────────────── Analytics (Python FastAPI) ───────────────┐
│ providers/   MarketDataProvider ABC → demo | kite (experimental) | …      │
│ cache        SQLite: candles (incremental), quotes, watchlists,           │
│              fundamentals, news, score history                            │
│ analytics/   indicators, resample, SMC engine, MTF engine, scanner,       │
│              breadth, index contribution                                  │
│ fundamentals/ importer (JSON schema), metrics, scoring, strategy fit,     │
│              red flags                                                    │
│ news/        authorized RSS/feed adapters, dedupe, classify, reaction     │
│ summary      deterministic explainable summary (EN / Hinglish)            │
└───────────────────────────────────────────────────────────────────────────┘
```

Why a Python sidecar rather than doing analytics in Rust/TS: the quant code (SMC rules, scoring,
backtests) is easiest to test, audit and extend in Python/numpy, and it keeps provider secrets out
of the WebView entirely. The WebView only ever sees a short-lived localhost token.

## 2. Data providers (India)

| Need | Options | Licensing notes | Indicative cost (verify — prices change) |
|---|---|---|---|
| Live/historical prices, personal use | **Zerodha Kite Connect**, Upstox API, Dhan Data API, Angel One SmartAPI, Fyers API | Broker APIs are licensed for the *account holder's personal use*. Redistributing to other users is **not** allowed. | Kite Connect ≈ ₹500/month (data add-on); Upstox/Angel/Fyers: free with account; Dhan data ≈ ₹499/month |
| Live data for a multi-user product | NSE-authorised vendors: **TrueData**, **Global Datafeeds**, Accelpix; or direct NSE data licence | Requires vendor/NSE redistribution agreement and exchange fees per user/display | ₹2,000–₹10,000+/month per user tier; direct NSE licence is lakhs/year |
| Index constituents & weights | NSE Indices Ltd (niftyindices.com) | Constituent CSVs are public downloads; **free-float weights** are a licensed product | Constituent list free; weights paid |
| Fundamentals | Trendlyne API, CMOTS, Ace Equity, Capitaline, Tijori, Screener (no public API — scraping violates ToS) | Contractual; most forbid redistribution | ₹20k–₹3L+/year depending on vendor and scope |
| Exchange announcements | NSE/BSE corporate filings via a licensed vendor feed | Automated scraping of nseindia.com / bseindia.com is prohibited by their terms | Usually bundled with fundamentals vendors |
| News | Licensed newswire (PTI, Reuters, Bloomberg), or publisher RSS feeds whose terms permit your use | RSS ≠ permission; check each publisher's terms | Free (permitted RSS) to very expensive (wire services) |
| Global indices, gold, crude, USDINR | Broker API (MCX/CDS segments) or global vendor | Same personal-use constraints | Usually included with broker API |

**MVP decision:** ship a clearly labelled **DEMO provider** (synthetic data, every price stamped
`DEMO`) plus an **experimental Kite Connect adapter** for a user's own account. Fundamentals come
from a user-imported JSON file sourced from whatever licensed vendor the user has. News comes from
feeds the user configures and confirms they are authorised to use. Nothing is scraped.

## 3. Estimated operating costs (single user, personal use)

| Item | Monthly |
|---|---|
| Broker data API (Kite Connect) | ≈ ₹500 |
| Fundamentals vendor (entry tier) | ≈ ₹2,000–₹8,000 |
| News | ₹0 (permitted RSS) → much more for wire services |
| Infrastructure | ₹0 (runs locally; SQLite) |
| Apple Developer ID (signing/notarisation) | ≈ $99/year |

A multi-user/commercial version changes this completely: exchange redistribution licences, vendor
per-user fees, PostgreSQL hosting and legal review will dominate costs. Also note SEBI's Research
Analyst regulations: publishing buy/sell recommendations to others may require registration. The
app deliberately reports *condition matches and scores*, not recommendations.

## 4. Data model (SQLite, see `backend/app/migrations/`)

- `candles(provider, symbol, tf, ts, o, h, l, c, v, adjusted)` — PK (provider, symbol, tf, ts); incremental fetch from `max(ts)`.
- `quotes(provider, symbol, ltp, prev_close, volume, exchange_ts, received_ts, mode)`
- `watchlists(id, name, kind)`, `watchlist_items(watchlist_id, symbol, position)`
- `fundamentals(symbol, payload_json, imported_at, source_note)`
- `score_history(symbol, as_of, score, confidence, breakdown_json)`
- `news(id, url, title, published_at, source, symbols, scope, category, tone, dedupe_key, first_seen)`
- `settings(key, value)` — non-secret preferences only. Secrets go to the OS keychain.

PostgreSQL is the production target for a hosted/multi-user deployment; the same schema ports
directly (types are portable). It is **not** wired in the MVP.

## 5. MVP scope (what this build actually contains)

Implemented and tested:
- Ticker renderer (canvas, seamless loop, hover pause, click-through, speed/font/height config)
- Watchlists, symbol search, Nifty 50 + index universe (bundled snapshot, importable from the official CSV)
- Market-data provider abstraction, DEMO provider, SQLite candle cache, freshness/status labels
- Candlestick/line charts with volume, crosshair, zoom/pan, 8 timeframes, horizontal-line tool
- SMC engine (swings, HH/HL/LH/LL, BOS, CHoCH, order blocks with displacement, FVG, equal
  highs/lows, sweeps, premium/discount, S/R, volume confirmation) — non-repaint test included
- Multi-timeframe trend engine with conflict explanation
- Scanner with transparent condition scores and per-match reasons
- Breadth, gainers/losers, volume leaders, 52-week proximity, index contribution (equal-weight approximation)
- Fundamentals importer, metrics, sector-adjusted score, strategy fit (7 strategies), red flags
- News adapter for configured RSS feeds with dedupe, scope/category/tone classification (rule-based)
- Deterministic explainable summary (English / Hinglish) with fact / calculated / interpretation tags

Written but **not compiled/verified in this environment** (no Rust toolchain on the build machine):
- Tauri shell: ticker window placement, tray, autostart, multi-monitor, keychain commands, sidecar.

Experimental (code present, not verified against a live account):
- Kite Connect adapter (REST historical + polled quotes).

Not implemented yet (Phase 5): alerts, backtesting, PostgreSQL, installers/notarisation,
encrypted local settings, news price-reaction alerts, LLM-written summaries.
