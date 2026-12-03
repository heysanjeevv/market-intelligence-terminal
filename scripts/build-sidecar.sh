#!/usr/bin/env bash
# Builds the analytics service into a single binary and places it where Tauri expects sidecars:
#   desktop/src-tauri/binaries/mit-analytics-<rust-target-triple>
set -euo pipefail
cd "$(dirname "$0")/../backend"
.venv/bin/pip install -q pyinstaller
TRIPLE=$(rustc -vV | sed -n 's/^host: //p')
.venv/bin/pyinstaller --onefile --name mit-analytics --add-data "app/migrations:app/migrations" --add-data "app/data:app/data" \
  --collect-submodules uvicorn app/__main__.py
mkdir -p ../desktop/src-tauri/binaries
cp dist/mit-analytics "../desktop/src-tauri/binaries/mit-analytics-$TRIPLE"
echo "sidecar → desktop/src-tauri/binaries/mit-analytics-$TRIPLE"
