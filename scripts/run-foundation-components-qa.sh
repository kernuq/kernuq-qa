#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/local/go/bin:$PATH"

QA_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KERNUQ_ROOT="$(cd "$QA_ROOT/../kernuq" && pwd)"

PY_BIN="/Users/payhon/.venv/3.12/bin/python"
if [[ ! -x "$PY_BIN" ]]; then
  PY_BIN="python3"
fi

BIN_TMP="$(mktemp -d -t kernuq-qa-bin-XXXXXX)"
trap 'rm -rf "$BIN_TMP"' EXIT

echo "[1/3] Building fresh single-file kernuq binary from $KERNUQ_ROOT ..."
(cd "$KERNUQ_ROOT" && go build -o "$BIN_TMP/kernuq" ./cmd/kernuq)

echo "[2/3] Running Browser + JSON-RPC Foundation Components & Multilingual E2E Suite ..."
"$PY_BIN" "$QA_ROOT/suites/foundation_components_e2e.py" \
  --binary "$BIN_TMP/kernuq" \
  --qa-dir "$QA_ROOT" "$@"

echo "[3/3] Verifying zero secret leakage across kernuq-qa artifacts ..."
node "$QA_ROOT/scripts/verify-qa-redaction.mjs"
