<div align="center">

# 📈 Market Intelligence Terminal

**A live Indian stock-market ticker that lives on your Mac desktop.**
Click any stock to see its chart, business health, trend and news, all explained in plain Hinglish or English.

[![CI](https://github.com/heysanjeevv/market-intelligence-terminal/actions/workflows/ci.yml/badge.svg)](https://github.com/heysanjeevv/market-intelligence-terminal/actions/workflows/ci.yml)
![macOS](https://img.shields.io/badge/macOS-13%2B-black?logo=apple)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green)
![Data: Angel One · NSE](https://img.shields.io/badge/data-Angel%20One%20%C2%B7%20NSE-orange)

<img src="docs/images/hero.png" alt="Ticker docked on the desktop with a stock popup open" width="900">

</div>

> **Not investment advice.** This is an educational tool. Read the [disclaimer](DISCLAIMER.md).

---

## Contents
- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [Install (5 minutes, no coding)](#install-5-minutes-no-coding)
- [Connect your own Angel One account (real-time prices)](#connect-your-own-angel-one-account)
- [Everyday use](#everyday-use)
- [Hinglish quick guide](#hinglish-quick-guide)
- [FAQ & troubleshooting](#faq--troubleshooting)
- [For developers](#for-developers)

## What it does

| | |
|---|---|
| 🟢 **Always-on ticker** | A thin strip at the top or bottom of your screen with Nifty 50, indices or your own list. It stays above all windows and on every desktop/Space, fits any monitor, and flashes red/green on every price change. |
| 🖱️ **One-click popup** | Click a stock to get its chart, trend, business rating and news in one window. Click outside or press Esc to close. |
| 📊 **Charts with Smart Money zones** | Candles plus order blocks, fair-value gaps, BOS/CHoCH and liquidity sweeps. The rules are documented and never repaint ([SMC rules](docs/SMC_RULES.md)). |
| 🧭 **Trend on 4 timeframes** | 15 min / 1 hour / day / week, up or down at a glance. |
| 🏢 **Business Analysis for non-finance people** | Growth, profit, return on money, debt safety, cash quality and dividends, each rated /10 with one plain sentence and no jargon. |
| 📰 **News with impact** | Exchange announcements and news for every stock, each tagged *strong positive / positive / neutral / negative / strong negative*, with how the price reacted. |
| 🔔 **Alerts** | Price above/below, big daily move, strong news or new results. You get a Mac notification. |
| 🌗 **Light & dark themes**, collapse to a tiny pill, drag anywhere, adjust height/width/speed. | |

**Data sources (you choose):** Angel One SmartAPI (real-time, with your own free API key) · NSE public filings and
announcements · free delayed prices (Yahoo, unofficial) with no key needed · Demo mode for offline testing.
Nothing is invented: if a number isn't available, the app says so.

## Screenshots

*Real Angel One data, taken after market hours (last traded prices).*

| Overview: chart, trend, business, news | Business Analysis in plain language |
|---|---|
| <img src="docs/images/overview.png" width="440"> | <img src="docs/images/business-analysis.png" width="440"> |
| **Technicals: Smart Money zones & trend** | **News with impact rating** |
| <img src="docs/images/technicals.png" width="440"> | <img src="docs/images/news.png" width="440"> |
| **Light theme + alerts** | **Settings: enter your own API details** |
| <img src="docs/images/alerts.png" width="440"> | <img src="docs/images/settings-angel.png" width="440"> |

**The ticker** (full width, and collapsed to a pill with **–**):

<img src="docs/images/ticker.png" alt="Ticker strip" width="900">
<img src="docs/images/ticker-collapsed.png" alt="Collapsed ticker pill" width="180">

---

## Install (5 minutes, no coding)

> Works on **macOS 13 or newer** (tested on macOS 26), on Apple Silicon (M1–M4, tested) and Intel Macs (supported, less tested).
> Full illustrated guide: **[docs/INSTALL_MAC.md](docs/INSTALL_MAC.md)**

**1. Install two free tools** (one time only):
   - **Python 3.12** from [python.org/downloads/macos](https://www.python.org/downloads/macos/): download the
     "macOS 64-bit universal2 installer" and double-click it.
   - **Node.js LTS** from [nodejs.org](https://nodejs.org): download and double-click the macOS installer.

**2. Download this project:** click the green **Code** button at the top of this page → **Download ZIP** →
   double-click the ZIP in Downloads to unzip it. (Or `git clone` it if you know git.)

**3. Run the installer:** open the **Terminal** app (press ⌘ Space, type *Terminal*, press Enter). Type `cd `
   (with a space), **drag the unzipped folder into the Terminal window**, and press Enter. Then run:

```bash
bash install.sh
```

   It takes 2–4 minutes and puts a **Market Terminal** icon on your Desktop.

**4. Start it:** double-click **Market Terminal** on your Desktop. The ticker appears at the bottom of the screen.
   The first launch shows a short welcome guide.

> **“Market Terminal can't be opened”?** Right-click the icon → **Open** → **Open**. This is needed only once,
> because the app is not from the App Store.

It starts with **free delayed prices** right away. For **real-time** prices, connect Angel One (below).

## Connect your own Angel One account

Every user enters **their own** API details. They are saved only in **your Mac's Keychain**, never in any
file and never uploaded anywhere except Angel One's own servers.

**You need 4 things.** Step-by-step with links: **[docs/ANGEL_ONE_SETUP.md](docs/ANGEL_ONE_SETUP.md)**

| Field in the app | What it is | Where to get it |
|---|---|---|
| **SmartAPI key** | Your app's key | [smartapi.angelbroking.com](https://smartapi.angelbroking.com) → *Create an App* |
| **Client code** | Your Angel One login ID (like `A123456`) | Angel One app → Profile |
| **PIN / MPIN** | The 4-digit PIN you use to log in to Angel One | You already know it |
| **TOTP secret** | A long code shown under the QR when you enable TOTP | [smartapi.angelbroking.com/enable-totp](https://smartapi.angelbroking.com/enable-totp) |

Then in the app: **right-click the ticker → Settings → Data source → Angel One SmartAPI** → fill the 4 boxes →
**Save** → **Use this source**. The app fetches a test price first; if anything is wrong it tells you and keeps
the old source.

## Everyday use

| To… | Do this |
|---|---|
| See everything about a stock | Click its name on the ticker |
| Open Settings | Right-click the ticker, or ⚙ in a popup, or 📈 in the menu bar |
| Move the ticker | Drag the **⋮⋮** handle on its left. It stays where you drop it, or snaps to the top/bottom edge |
| Hide it (clear desktop) | Press **–** at the right end. Click the small pill to bring it back |
| Jump forward/back | **‹ ›** arrows |
| Make it thinner/thicker | Drag its top/bottom edge, or Settings → Ticker → Height |
| Choose which stocks scroll | Settings → Ticker → Everything / Nifty 50 / Indices / **My list** (add any NSE stock) |
| Set an alert | Open a stock → **🔔** |
| Light / dark | Toggle in any popup header |
| Start automatically | Settings → Appearance → *Start at login* |
| Quit | 📈 in the menu bar → Quit Market Terminal |

More detail on the Business Analysis, news ratings and official filings: **[docs/USER_GUIDE.md](docs/USER_GUIDE.md)**.

## Hinglish quick guide

1. **Python** ([python.org](https://www.python.org/downloads/macos/)) aur **Node.js** ([nodejs.org](https://nodejs.org)) install karo, bas double-click karke.
2. Is page pe green **Code** button → **Download ZIP** → unzip karo.
3. **Terminal** kholo, `cd ` likho, folder ko Terminal me drag karo, Enter dabao, phir `bash install.sh` chalao.
4. Desktop pe **Market Terminal** pe double-click karo, ticker neeche aa jayega.
5. Real-time price chahiye? Ticker pe **right-click → Settings → Angel One** me apni 4 details daalo
   ([kahan se milengi](docs/ANGEL_ONE_SETUP.md)). Aapki details sirf aapke Mac ke Keychain me rehti hain.
6. Kisi bhi stock pe click karo: chart, business rating, trend aur news sab ek popup me. **–** dabake ticker chhota karo.

## FAQ & troubleshooting

<details><summary><b>The ticker doesn't appear</b></summary>

Check the 📈 icon in the menu bar. If it's missing, start the app again. Still nothing? Open Terminal and run
`tail -30 ~/.market-terminal/desktop.log`, then [open an issue](https://github.com/heysanjeevv/market-intelligence-terminal/issues) with that output (remove anything personal).
</details>

<details><summary><b>“Python 3.11 or newer not found” / “Node.js not found”</b></summary>

Install them from the links in step 1, **close and reopen Terminal**, and run `bash install.sh` again.
</details>

<details><summary><b>A box asks to install “command line developer tools”</b></summary>

You don't need them. Click **Cancel**. The installer avoids Apple's built-in `python3` for this reason.
</details>

<details><summary><b>Angel One says “Invalid TOTP” or login failed</b></summary>

Make sure you pasted the **secret text** shown under the QR code (not the 6-digit number), that your Mac's clock
is set automatically (System Settings → General → Date & Time), and that the client code is in capitals.
See [docs/ANGEL_ONE_SETUP.md](docs/ANGEL_ONE_SETUP.md#troubleshooting).
</details>

<details><summary><b>Prices aren't moving</b></summary>

Outside market hours (9:15–15:30 IST, Mon–Fri) prices don't change; the ticker shows the last traded price. With
free delayed data, prices update every ~10 seconds and can lag.
</details>

<details><summary><b>Where is my data stored? How do I uninstall?</b></summary>

App settings and the local cache are in `~/.market-terminal/`. API keys are in Keychain (search “market-intelligence-terminal” in
Keychain Access). To uninstall: Settings → Data source → *Remove saved*, turn off *Start at login*, quit the app,
then delete the project folder, the Desktop shortcut and `~/.market-terminal`.
</details>

<details><summary><b>Windows / Linux?</b></summary>

The desktop ticker is macOS-only for now. Developers can run the browser version on any OS. See
[docs/DEVELOPER.md](docs/DEVELOPER.md). A cross-platform Tauri shell is in `desktop/src-tauri/` (not finished yet).
</details>

## For developers

```bash
bash install.sh --no-desktop                       # venv + UI build
cd backend && .venv/bin/python -m pytest -q     # 92 tests
```

Architecture, browser dev mode, API, providers, building a standalone app: **[docs/DEVELOPER.md](docs/DEVELOPER.md)** ·
[Architecture](docs/ARCHITECTURE.md) · [SMC rules](docs/SMC_RULES.md) ·
[Fundamentals schema](docs/FUNDAMENTALS_SCHEMA.md) · [Known limitations](docs/LIMITATIONS.md) ·
[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## License

[MIT](LICENSE). Free to use, modify and share. Market data belongs to its providers; follow their terms.
*Educational analysis tool, not investment advice. Ratings are rule matches, not forecasts.*
