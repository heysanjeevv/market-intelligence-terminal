#!/usr/bin/env bash
# Builds a self-contained "Market Terminal.app" (Python + libraries inside) into ./dist using py2app.
# No Xcode needed. Unsigned: on another Mac, right-click → Open the first time.
set -euo pipefail
cd "$(dirname "$0")/../desktop" && npm run build
cd ../backend
.venv/bin/pip install -q py2app
rm -rf ../build ../dist
/usr/bin/arch -arm64 .venv/bin/python setup_py2app.py py2app --dist-dir ../dist --bdist-base ../build
echo "Built: dist/Market Terminal.app"
