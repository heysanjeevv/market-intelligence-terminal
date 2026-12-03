#!/usr/bin/env bash
# One-time setup for Market Intelligence Terminal (macOS).
# Creates the Python environment, installs libraries, builds the UI and (optionally) puts the app on your Desktop.
# Safe to run again — it just updates everything.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

say()  { printf "\n\033[1;32m==>\033[0m %s\n" "$1"; }
fail() { printf "\n\033[1;31mError:\033[0m %s\n" "$1"; exit 1; }

[ "$(uname)" = "Darwin" ] || fail "The desktop app runs on macOS only (the browser preview works anywhere — see README)."

# ---- Python 3.11+ (python.org installer or Homebrew). /usr/bin/python3 is skipped: on a Mac without
#      developer tools it only opens the Xcode installer.
PY=""
for c in python3.13 python3.12 python3.11 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
         /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  p="$(command -v "$c" 2>/dev/null || true)"
  [ -n "$p" ] && [ "$p" != "/usr/bin/python3" ] || continue
  if "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then PY="$p"; break; fi
done
[ -n "$PY" ] || fail "Python 3.11 or newer not found. Install it from https://www.python.org/downloads/macos/ (3.12 recommended), then run bash install.sh again."
say "Python: $PY ($("$PY" -V 2>&1))"

# ---- Node.js 20+
command -v node >/dev/null 2>&1 || fail "Node.js not found. Install the LTS version from https://nodejs.org, then run bash install.sh again."
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" -ge 20 ] || fail "Node.js 20 or newer is needed (you have $(node -v)). Update from https://nodejs.org."
say "Node.js: $(node -v)"

# On Apple Silicon run everything natively (arm64) so compiled libraries match the app.
RUN=()
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] && RUN=(/usr/bin/arch -arm64)

say "Creating the Python environment (backend/.venv)…"
cd "$ROOT/backend"
[ -x .venv/bin/python ] || ${RUN[@]+"${RUN[@]}"} "$PY" -m venv .venv
${RUN[@]+"${RUN[@]}"} .venv/bin/python -m pip install -q --upgrade pip
${RUN[@]+"${RUN[@]}"} .venv/bin/python -m pip install -q -r requirements.txt

say "Installing UI packages and building the interface…"
cd "$ROOT/desktop"
npm ci --no-audit --no-fund --loglevel=error
npm run build --silent

chmod +x "$ROOT/Market Terminal.app/Contents/MacOS/launch"

if [ "${1:-}" != "--no-desktop" ]; then
  ln -sfn "$ROOT/Market Terminal.app" "$HOME/Desktop/Market Terminal.app"
  say "Shortcut added: ~/Desktop/Market Terminal.app"
fi

say "Done! Start it by double-clicking “Market Terminal” on your Desktop, or run:  open \"$ROOT/Market Terminal.app\""
echo "    It starts with free delayed data (Yahoo). For real-time prices add Angel One in Settings — see docs/ANGEL_ONE_SETUP.md"
