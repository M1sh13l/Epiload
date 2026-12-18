#!/usr/bin/env bash
# EpiLoad Platform - one-command local start on macOS (or Linux). Zero database setup: uses SQLite.
# For PostgreSQL set DATABASE_URL=postgresql://user:pass@localhost/epiload before running.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3.13}
command -v "$PY" >/dev/null || { echo "Python 3.13 is required (python3.13 not found). Install it from python.org."; exit 1; }
if [ "$(uname)" = "Darwin" ] && ! [ -e /opt/homebrew/opt/libomp/lib/libomp.dylib ] && ! [ -e /usr/local/opt/libomp/lib/libomp.dylib ]; then
  echo "LightGBM needs libomp on macOS. Install it once with:  brew install libomp"; exit 1
fi
cd backend
[ -d .venv ] || "$PY" -m venv .venv
source .venv/bin/activate
python -m pip install -q -r requirements.txt
python -c "import lightgbm" || { echo "LightGBM failed to load (see message above)."; exit 1; }
if [ ! -f ../frontend/dist/index.html ]; then
  command -v npm >/dev/null || { echo "Frontend build missing and npm not found. Install Node.js 20+ or use the packaged ZIP (it includes frontend/dist)."; exit 1; }
  (cd ../frontend && npm ci --no-audit --no-fund && npm run build)
fi
echo
echo "EpiLoad starting at http://127.0.0.1:8000  (Ctrl+C to stop)"
[ -f runtime/initial_credentials.txt ] && echo "Credentials: backend/runtime/initial_credentials.txt" || echo "First run: credentials will be written to backend/runtime/initial_credentials.txt"
exec python -m uvicorn epiload.main:app --host 127.0.0.1 --port 8000
