# Security policy

- The local API listens on `127.0.0.1` only and requires a random bearer token generated on every launch.
- Broker credentials (Angel One API key, client code, PIN, TOTP secret) are stored in the **macOS Keychain**,
  never in files in this repository and never sent anywhere except Angel One's own servers.
- Never paste API keys into GitHub issues, screenshots or chats. If you did, regenerate them in the
  Angel One SmartAPI portal right away.

## Reporting a vulnerability
Please **do not open a public issue**. Use GitHub's private “Report a vulnerability” button
(Security tab → Advisories) on this repository. We'll respond as soon as we can.
