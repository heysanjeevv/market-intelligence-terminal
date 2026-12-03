# Known limitations (MVP v0.1)

## Verified vs. not verified
| Area | Status |
|---|---|
| Analytics service (FastAPI), SMC, MTF, scanner, breadth, fundamentals, news, summary | Implemented; 92 automated tests pass |
| Native desktop ticker + popup (PyObjC) | Implemented and used daily on a real Mac with live Angel One data |
| Tauri shell (`src-tauri`) | **Written, not compiled.** The build machine had no Rust toolchain. Run `cargo check` first and expect small API fixes |
| Yahoo Finance (unofficial) provider | Works; verified against live responses on 2026-12-01. Unofficial endpoint with no SLA; may lag, change or rate-limit; personal use only |
| Angel One SmartAPI adapter | **Working on a live account** (2026-12-01): login (TOTP), quotes, candles and the **WebSocket tick stream** (~40 ticks/s across 64 symbols; screen updates capped at 5/s). Polling fallback every 2 s stays within Angel's hourly quote limits |
| Kite Connect adapter | **Experimental.** Tested only against a mocked HTTP transport |
| Alerts (price, daily move, strong news, new results) | Implemented and unit-tested; delivered as macOS notifications and on the ticker. Price alerts are checked on every tick |
| Standalone app (py2app) | Builds and runs without the project folder. Unsigned; ~25 s first start; needs broker details re-entered (Keychain is per app) |
| Bank NPA / capital adequacy from official filings | Parser looks for the SEBI tag names, but **unverified on a real bank filing** (none in NSE's feed between results seasons) |
| Backtesting, PostgreSQL, notarised installer, encrypted settings | **Not implemented** |

## Desktop ticker: how it behaves (and honest constraints)
- **Only the ticker runs**, plus a 📈 menu-bar icon. Clicking a stock opens a popup; it closes on Esc or a click
  elsewhere. The ticker can be collapsed to a small pill.
- **Above every window:** non-activating panels at window level 25 with *canJoinAllSpaces | stationary |
  fullScreenAuxiliary*. **Verified on a real Mac** (macOS 26, Apple Silicon): stays visible on every Space and over
  full-screen apps. Mission Control and the login screen still hide it, as they hide all apps.
- **Monitors:** it re-fits automatically when a monitor is connected or removed, or the resolution changes.
  Verified with a second display.
- **macOS can't reserve screen space.** There's no public AppBar-style API, so maximised windows slide under the
  ticker. Use the height/width settings, or dock it to the top edge.
- **macOS only.** The cross-platform Tauri shell in `desktop/src-tauri` is written but not compiled or tested.
- **Intel Macs** are supported by the installer and launcher, but haven't been tested on real hardware.
- **Unsigned app:** the first launch needs right-click → Open.

## Data
- **Without Angel One, prices come from Yahoo's unofficial endpoint**: delayed and refreshed every ~10 s. With Angel One they stream tick-by-tick (Angel sends roughly one update per second per stock). Volume for indices is not provided.
- **Fundamentals are auto-fetched from Yahoo's open timeseries endpoint (unofficial)** when nothing is imported, and cached for 24 h. That covers ~4 fiscal years of statements, recent quarters, and P/E, P/B and EV/EBITDA history since ~2022. Values stay in the company's reporting currency (e.g. Infosys in USD). P/E and P/B are rolled forward to today's price. **Missing:** business descriptions, promoter pledge and shareholding, 10-year history (so Coffee Can shows "insufficient evidence"), and bank GNPA, NNPA, CAR and NIM. Those lower the confidence score and are listed in the UI; nothing is estimated. Imported licensed data always overrides auto data.
- **Official exchange filings (XBRL)** can be imported per company from the popup's Fundamentals tab: financial results (P&L, balance sheet, cash flow, EPS, bank NPA/CAR ratios) and the shareholding pattern (promoter holding and pledge). Official figures override licensed imports and Yahoo data. Consolidated beats standalone, and statements reported in another currency are never mixed with INR filings. **You download the files yourself from NSE/BSE**, because the exchanges' terms don't allow automated fetching. The tag mapping follows SEBI/Ind-AS naming but has only been tested on synthetic files. Every import lists exactly what it read, so check the first imports against the filing PDF. Percentages such as NPA are taken as reported.
- **Automatic official results:** the app polls NSE's published RSS feed *Integrated Filing – Financials* every 15 minutes. That feed links each filing's XBRL file, and the app imports new filings for companies in the universe (the file's own symbol is checked before import). It catches **new filings from the time the app is running onward**. The feed shows only the latest ~20 filings, so filings published while the app was off for long stretches can be missed. Older history still comes from Yahoo (~4 years) or manual XBRL imports. Shareholding-pattern filings aren't in this feed yet, so pledge data still needs a manual import. NSE's general site terms restrict automated access; this uses only the subscriber RSS feed and the filing links inside it, at low volume.
- **News per stock:** NSE's official *Online announcements* RSS feed is polled every 5 minutes and saved per company. Google News RSS search headlines are fetched for the stock being viewed (last 14 days, cached for 10 minutes). Only headlines and links are shown; article text isn't copied.
- **Impact labels** (strong positive … strong negative) come from transparent keyword rules in `app/news/impact.py`: event words such as results, orders, raids and resignations, counted movement wording with the lead clause weighted double, round-ups read only next to the company's name, and wording alone never rated "strong". They interpret the headline; they don't predict the price. The measured market reaction (next hour) is shown separately. Expect occasional misreads of unusual phrasing; the "why" line shows exactly what triggered each label.
- **DEMO mode is synthetic.** Seeded random walks. They don't represent any real security, and
  every price is labelled DEMO. Scanner hits, SMC zones and momentum fits computed on demo data
  mean nothing for real stocks.
- The bundled **Nifty 50 list is an unverified snapshot**. Import the official NSE Indices CSV
  (`python -m app.cli import-constituents ind_nifty50list.csv`).
- **SENSEX** constituents aren't bundled, so SENSEX shows no constituent view.
- **Index contribution uses equal weights** unless licensed free-float weights are supplied. The
  estimate won't sum to the actual index change, and the UI says so.
- **Holiday calendar** (`app/data/nse_holidays.json`) ships empty and must be filled from the NSE
  circular. Until then, weekdays are treated as sessions, and the status bar warns about it.
- **Market cap** and sector weights need licensed fundamentals or index data; they show as unavailable.
- **Corporate-action adjustment** relies on the provider (Kite's historical API returns adjusted
  daily data). The SQLite cache doesn't yet re-adjust after a new split or bonus. Clear the cache
  for that symbol after a corporate action.
- **News** works only with feeds you mark `authorized: true`. Classification is keyword-based. The
  tone label is an interpretation, not a prediction. Post-news price reactions need intraday data
  around the publication time.

## Analytics
- The scanner recomputes on request (cached for 60 s). It isn't a continuously running background scan.
- The score history excludes valuation, because historical valuation snapshots aren't imported.
- Summaries are deterministic templates (no LLM). They are robust and auditable, but less fluent.
- The frontend has no automated tests yet; the backend has 92.

## Estimated operating costs (personal use)
Broker data (Kite Connect) ≈ ₹500/month. A fundamentals vendor costs ≈ ₹2,000–8,000/month. News
can be ₹0 using permitted RSS feeds. Local infrastructure costs ₹0. Apple Developer ID costs
≈ $99/year for signed builds. A multi-user or commercial product needs exchange redistribution
licences and legal review (SEBI Research Analyst rules), and costs rise by orders of magnitude.
