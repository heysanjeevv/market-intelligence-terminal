# Developer guide

## How it fits together

```
┌──────────── Market Terminal.app (shell launcher) ────────────┐
│ backend/desktop_app.py   (Python, PyObjC)                    │
│  ├─ FastAPI analytics service on 127.0.0.1:8766              │
│  │    random bearer token per launch                         │
│  ├─ NSPanel + WKWebView "ticker"  → desktop/dist/ticker.html │
│  ├─ NSPanel + WKWebView "popup"   → desktop/dist/popup.html  │
│  └─ menu-bar item, screen watcher, notifications             │
└──────────────────────────────────────────────────────────────┘
            │ WebSocket /ws/quotes (one shared QuoteHub)
            ▼
 providers: angel (SmartAPI REST + WebSocket 2.0) · yahoo · kite · demo
```

- The panels are non-activating, level 25, `canJoinAllSpaces | stationary | fullScreenAuxiliary`, so the ticker
  floats over every Space and full-screen app without stealing focus.
- JS ↔ native messages go through `window.webkit.messageHandlers.mit` (drag, height, width, collapse, popup…).
- **QuoteHub** (`app/quote_hub.py`) keeps one upstream feed for the union of all symbols the windows ask for. It
  streams when the provider has `ticks()`, polls otherwise, and fans updates out to each client.

## Repository layout
```
backend/
  desktop_app.py          native macOS runner (panels, bridge, menu bar)
  app/
    main.py               core routes, auth, WebSocket quotes, provider activation
    routes_analytics.py   SMC, MTF, scanner, breadth, fundamentals, news, alerts
    routes_provider.py    data-source settings (secrets → Keychain)
    quote_hub.py          shared quote feed
    alerts.py             alert rules + delivery sinks
    providers/            angel · yahoo · kite · demo · registry
    analytics/            indicators · resample · smc · mtf · scanner · breadth
    fundamentals/         metrics · scoring · simple (plain ratings) · xbrl · nse_feed · screener_export · yahoo_fund
    news/                 sources (NSE RSS, news RSS) · impact rules · engine
    db.py, migrations/    SQLite cache (~/.market-terminal/cache.sqlite3)
    security.py           bearer auth, Keychain access
  tests/                  pytest suite
desktop/                  React + TypeScript + Vite
  ticker.html, popup.html, index.html
  src/ticker/             canvas ticker renderer (TickerTape.ts) + feed
  src/popup/              stock popup + settings
  src/components/         chart, business analysis, news, alerts, data source …
  src-tauri/              experimental cross-platform shell (not finished; needs Rust + Xcode CLT)
scripts/                  build-standalone.sh (py2app), build-sidecar.sh (Tauri)
```

## Browser dev mode (any OS)

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                       # set MIT_API_TOKEN to any random string
MIT_PROVIDER=demo .venv/bin/uvicorn app.main:app --port 8765 --reload
```
```bash
cd desktop
cp .env.example .env.development           # VITE_MIT_TOKEN must equal MIT_API_TOKEN
npm install
npm run dev                                # http://localhost:5173/ticker.html  · /popup.html?symbol=RELIANCE
```
`MIT_PROVIDER` = `demo | yahoo | angel | kite` overrides the provider chosen in the app.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q
cd desktop && npm run build               # runs tsc --noEmit + vite build
```
CI (GitHub Actions) runs both on every push and pull request.

## Adding a data provider

1. Implement `MarketDataProvider` from `app/providers/base.py`: `quotes()`, `candles()`, `describe()`; add
   `ticks()` (an async generator of `{symbol: Quote}` batches) if the source can stream; the QuoteHub uses it
   automatically, and polls otherwise.
2. Register it in `app/providers/registry.py` with its `fields` (the Settings UI renders them automatically;
   values marked `secret` go to Keychain).
3. Only add sources you're licensed to use. Label delayed or unofficial data honestly (`Quote.mode`).

## Standalone app (optional)

`scripts/build-standalone.sh` builds a self-contained `dist/Market Terminal.app` (about 140 MB, Python included)
with py2app. It's unsigned (right-click → Open the first time) and starts in about 25 s. Keychain access is
per-app, so broker details must be entered again in it.

## Security model

- API bound to `127.0.0.1`, random bearer token per launch, constant-time comparison, WebSocket auth via
  subprotocol, CORS restricted.
- Provider secrets live only in the macOS Keychain (`market-intelligence-terminal` service), read only by the Python
  process, never returned by the API (`is_set` flags only).
- Logs are structured JSON in `~/.market-terminal/desktop.log`.

## Logs & diagnostics
`~/.market-terminal/desktop.log` · `~/.market-terminal/diag.json` (window frames, feed mode, ticks per symbol).
