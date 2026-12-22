#!/usr/bin/env bash
# Ad Library Insights - 1-click launcher and self-healing installer (macOS / Linux).
# Double-click on macOS (or run `bash start.command` on Linux).
set -euo pipefail

cd "$(dirname "$0")"

VENV_PY=".venv/bin/python"

if [ ! -x "$VENV_PY" ]; then
  echo "First installation: this takes a few minutes and requires an internet connection."
  echo ""
  SYS_PY=""
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
        SYS_PY="$candidate"
        break
      fi
    fi
  done

  if [ -z "$SYS_PY" ]; then
    echo "Python 3.10 or newer was not found."
    echo "Install Python 3.13 from https://www.python.org/downloads/release/python-31317/ and run start.command again."
    exit 1
  fi

  echo "Creating local virtual environment..."
  "$SYS_PY" -m venv .venv
fi

if ! "$VENV_PY" -c "import ad_library_insights" >/dev/null 2>&1; then
  echo "Installing or repairing Ad Library Insights packages..."
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install -e .
fi

if ! "$VENV_PY" -c "import os, sys; from playwright.sync_api import sync_playwright; p = sync_playwright().start(); exe = p.chromium.executable_path; p.stop(); sys.exit(0 if exe and os.path.exists(exe) else 1)" >/dev/null 2>&1; then
  echo "Installing Playwright Chromium browser (one-time download)..."
  "$VENV_PY" -m playwright install chromium
fi

echo ""
echo "Ad Library Studio is starting and will open in your browser."
echo "Press Ctrl+C or close this terminal window to stop it."
echo ""
exec "$VENV_PY" -m ad_library_insights app
