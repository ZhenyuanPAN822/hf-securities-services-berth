#!/usr/bin/env bash
# One-step start: Python environment, interface build, and the service on http://127.0.0.1:8771
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then uv venv --python 3.12 .venv; else python3.12 -m venv .venv; fi
fi
if command -v uv >/dev/null 2>&1; then uv pip install -q --python .venv/bin/python -r requirements.txt; else .venv/bin/pip install -q -r requirements.txt; fi
if [ ! -d node_modules ]; then npm install --no-audit --no-fund; fi
npm run build --silent
export BERTH_SERVE_UI=1
exec .venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port "${BERTH_PORT:-8771}"
