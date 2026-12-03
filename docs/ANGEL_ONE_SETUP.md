# Connect your Angel One account (real-time prices)

Takes about **10 minutes, one time only.** It's free; you just need an Angel One trading/demat account.

> 🔒 **Your details stay on your Mac.** The app saves them in the macOS **Keychain** (the same secure store Safari
> uses for passwords). They are never written to any file in this project, never shown again, and only sent to
> Angel One's own servers to log in. **Never paste them into GitHub issues, chats or screenshots.**
>
> The app only **reads** market data. It never places orders.

You will collect **4 things**:

| # | Field in the app | Example (not real) |
|---|---|---|
| 1 | **SmartAPI key** | `aB3dE6gH` |
| 2 | **Client code** | `A1234567` |
| 3 | **PIN / MPIN** | `1234` |
| 4 | **TOTP secret** | `JBSWY3DPEHPK3PXPJBSWY3DPEH` (long, letters A–Z and digits 2–7) |

---

## Step 1: Client code and PIN (you already have these)

- **Client code** = your Angel One login ID. Find it in the Angel One app → tap your **profile** (top-left).
  It looks like a letter followed by digits.
- **PIN / MPIN** = the 4-digit PIN you type to log in to the Angel One app.

## Step 2: Get your SmartAPI key

1. Open **https://smartapi.angelbroking.com/signup** and sign up with your **client code**, name, email and phone.
   (If you already have a SmartAPI account, go to **https://smartapi.angelbroking.com/signin**.)
2. After logging in, click **Create an App**.
3. Fill the form:
   - **App type:** *Trading APIs* (this includes live prices, the live stream and chart history).
   - **App name:** anything, e.g. `Market Terminal`.
   - **Redirect URL** and **Postback URL:** any web address works, e.g. `https://127.0.0.1`. They aren't used.
   - **Angel client ID:** your client code.
4. Click **Create App**. You'll see an **API Key** (and a Secret Key).
   **Copy the API Key**. That's field #1. The Secret Key is not needed.

## Step 3: Turn on TOTP and copy the secret

TOTP is the 6-digit code that changes every 30 seconds (like Google Authenticator). The app makes these codes
itself, so it needs the **secret** they're made from.

1. Open **https://smartapi.angelbroking.com/enable-totp**.
2. Enter your **client code** and **PIN** (or password), then the **OTP** sent to your phone/email.
3. A **QR code** appears with a **text code below it**. That text code is your **TOTP secret** (field #4).
   **Copy it exactly** (no spaces are needed; capitals are fine).
4. *(Recommended)* Also scan the QR with Google Authenticator / Microsoft Authenticator on your phone, so you
   still have the codes yourself.

> If you enabled TOTP earlier and didn't save the secret, open the same page again and set it up again. That
> shows a new QR and secret, and the old authenticator entry stops working.

> The page sometimes shows “Something went wrong”. Wait a few minutes and try again, or try another browser.

## Step 4: Enter everything in the app

1. **Right-click the ticker** (or click 📈 in the menu bar → Settings, or ⚙ in any popup).
2. Go to **Data source** → click **Angel One SmartAPI** to open it.
3. Fill the 4 boxes → **Save**. You'll see “Saved to your Mac's Keychain.”
4. Click **Use this source**. The app logs in and fetches a test price. If it works, the ticker switches to
   **LIVE**; if not, it shows the error and keeps your previous source.

<img src="images/settings-angel.png" alt="Settings → Data source → Angel One SmartAPI with four empty fields" width="720">

That's it. From now on the app logs in by itself every day.

## Change or remove your details

- **Change:** type the new value in the box (it says “Saved, type to replace”) → **Save**.
- **Remove:** **Remove saved** in the same panel deletes them from the Keychain.
- **Switch back to free data:** open **Yahoo Finance** → *Use this source*.

## Troubleshooting

| Message / problem | Fix |
|---|---|
| **Invalid TOTP** | You pasted the 6-digit number instead of the **secret text**, or your Mac's clock is off. Turn on System Settings → General → Date & Time → *Set time automatically*. |
| **Invalid client code / password** | Client code must be in **capitals** (`A1234567`). The PIN is your **login MPIN**, not your trading password. |
| **Invalid API key** | Copy the **API Key**, not the Secret Key. Make sure the app is active in the SmartAPI portal. |
| **Rate limit / Access denied** | Angel limits how many requests you can make. Wait a minute; the app slows itself down and uses its cache. |
| **Prices don't move** | Outside 9:15–15:30 IST (Mon–Fri) there are no new trades. The ticker shows the last price. |
| **It worked yesterday, not today** | Angel sometimes asks you to re-accept terms or reset your PIN. Log in once to the Angel One app or the SmartAPI portal, then click *Use this source* again. |

Still stuck? [Open an issue](https://github.com/heysanjeevv/market-intelligence-terminal/issues). Describe what you see and attach the last lines of
`~/.market-terminal/desktop.log`. **Remove anything personal and never include your keys.**

---
*Angel One and SmartAPI are trademarks of Angel One Ltd. This project is not affiliated with or endorsed by
Angel One. Use of SmartAPI is subject to Angel One's terms.*
