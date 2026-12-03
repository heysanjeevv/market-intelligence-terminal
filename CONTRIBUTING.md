# Contributing

Thanks for helping! Bug reports, docs fixes and pull requests are all welcome.

## Set up
```bash
bash install.sh --no-desktop          # Python venv + UI build
cd backend && .venv/bin/python -m pytest -q   # run tests from backend/
```
Browser development (any OS): see “Developer mode” in the [README](README.md#developer-mode).

## Ground rules
- **Never invent data.** If a source doesn't provide a number, show “not available” — don't estimate silently.
- **No scraping of sites whose terms forbid it** (e.g. Screener.in — use its official Excel export instead).
- **No secrets in code or commits.** Provider keys belong in the macOS Keychain via the app's Settings.
- Keep rating rules documented: if you change how a score/label is computed, update the matching file in `docs/`
  and add a test.
- Keep the UI plain-language — the app is meant for people without a finance background.

## Pull requests
1. Fork, create a branch (`fix/ticker-flicker`, `feat/new-provider`).
2. Run `pytest` and `npm run build` (in `desktop/`) — both must pass.
3. Describe what changed and how you tested it; add a screenshot for UI changes.
