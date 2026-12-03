# User guide

## The ticker

<img src="images/ticker.png" alt="Ticker" width="900">

- **Left badge:** data status. `LIVE · time` = real-time (Angel One). `YAHOO · unofficial · last trade …` = free
  delayed data. `DEMO` = fake prices for testing.
- **Colours:** green = up today, red = down today. A price **flashes** green/red each time it changes.
- **‹ ›** step to the previous/next stock. **–** collapses the ticker to a small pill:
  <img src="images/ticker-collapsed.png" alt="Collapsed pill" width="160"> Click the pill to open it again.
- **Hover** pauses scrolling; it resumes about 1 second after you move away.
- **Move:** drag the **⋮⋮** grip. **Resize height:** drag the top/bottom edge. Width, speed, text size and spacing
  are in Settings → Ticker.
- It stays above all windows, on every desktop/Space and over full-screen apps, and re-fits itself when you plug
  in or change a monitor.

## The stock popup

Click any stock on the ticker. The header shows price, change and data status, with a light/dark toggle,
🔔 alerts, ⚙ settings and ✕ close. Esc or clicking elsewhere also closes it.

### Overview
Chart on the left, a summary on the right: **trend** on 15 min / 1 hour / day / week, the **business rating**
and **news mood**.

### Business Analysis

<img src="images/business-analysis.png" alt="Business Analysis" width="720">

An overall score out of 10, then each area rated /10 with one plain sentence:

| Area | The question it answers |
|---|---|
| Growth | Is the business getting bigger? (sales growth over 3 years) |
| Profit (Munafa) | Out of every ₹100 of sales, how much is kept as profit? |
| Return on money (Paise par kamai) | For every ₹100 the owners put in, how much does it earn per year? |
| Financial safety | Could it survive bad times? (debt vs owners' money; bad loans for banks) |
| Cash quality | Is the profit actually arriving as cash? |
| Consistency | Has it grown steadily year after year? (needs 5+ years of data) |
| Dividend | Does it share profits with shareholders? |
| Price (Daam) | Is the share cheap or expensive compared to its own history? |

Toggle **Hinglish / English** at the top. Open **Details** for the actual numbers and their source.

**Where the numbers come from** (best first):
1. **Official exchange filings (NSE XBRL).** New results are picked up automatically from NSE's filings feed.
   You can also add files by hand in *Details → Official data*.
2. **Screener.in Excel export.** On screener.in click *Export to Excel* on a company page. The app picks up the
   file from your Downloads folder automatically (or upload it in *Details*).
3. **Yahoo fundamentals (automatic, 4 years).** Used when nothing better is available.

If data is missing, the area shows “—” with a note on what's needed. Nothing is guessed.

### Technicals

<img src="images/technicals.png" alt="Technicals" width="720">

- **Smart Money Concepts:** order blocks (fresh/mitigated), fair-value gaps, break of structure (BOS), change of
  character (CHoCH) and liquidity sweeps, drawn only after they're confirmed (no repainting). Exact rules:
  [SMC_RULES.md](SMC_RULES.md).
- **Multi-timeframe trend** with the reason for each reading.
- Timeframes 15m / 1h / 1d / 1w; *Line* / *Zones* toggles.

### News

<img src="images/news.png" alt="News" width="720">

Sources: **NSE corporate announcements** (official) plus news headlines for that company. Each item gets an impact
label:

| Label | Meaning |
|---|---|
| Strong positive | Clear, big good news for the company (e.g. record profit and beats estimates) |
| Positive | Good news (order win, expansion, upgrade) |
| Neutral | Routine (meetings, compliance filings) |
| Negative | Bad news (weak results, price falling) |
| Strong negative | Serious (raids, fraud, resignation with downgrade) |

The labels come from simple word rules. Price-movement words alone never make an item “strong”, and market
round-ups only count words next to the company's name. *Market reaction (next hour)* shows how the price actually
moved after the news. **Mood** sums up the last 14 days, giving recent news more weight. Filter by
*Important / NSE / All*.

## Alerts

<img src="images/alerts.png" alt="Alerts" width="720">

Open a stock → **🔔**:
- **Price goes above / below** a level (fires once)
- **Moves more than ±X% today** (at most once a day)
- **Strong positive / negative news**
- **New official results filed**

You get a macOS notification and a notice on the ticker. Manage all alerts in Settings → Alerts.
Price alerts need the app running (and prices only move during market hours).

## Settings

| Tab | What's there |
|---|---|
| Data source | Angel One / Zerodha Kite (experimental) / Yahoo / Demo. Enter API details ([guide](ANGEL_ONE_SETUP.md)) |
| Ticker | Which stocks (Everything / Nifty 50 / Indices / My list), speed, text size, spacing, height, width, top/bottom dock |
| Alerts | All alerts and recent triggers |
| Appearance | Light/dark, start at login, language |

## Keyboard (in the popup)
`Esc` close.

## Files the app keeps
`~/.market-terminal/`: settings (`desktop.json`), local cache database, log (`desktop.log`). API keys are only in
the macOS Keychain under *market-intelligence-terminal*.
