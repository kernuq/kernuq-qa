#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/local/go/bin:$PATH"

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
QA_ROOT="$(cd "$DEMO_DIR/.." && pwd)"
KERNUQ_ROOT="$(cd "$QA_ROOT/../kernuq" && pwd)"

if [[ "${1:-}" == "--native-ui" ]]; then
  shift
  echo "[demo] Mounting $DEMO_DIR directly via single-binary 'kernuq serve --ui $DEMO_DIR' ..."
  cd "$KERNUQ_ROOT"
  exec go run ./cmd/kernuq serve --ui "$DEMO_DIR" "$@"
fi

PY_BIN="/Users/payhon/.venv/3.12/bin/python"
if [[ ! -x "$PY_BIN" ]]; then
  PY_BIN="python3"
fi

exec "$PY_BIN" "$DEMO_DIR/serve.py" "$@"
