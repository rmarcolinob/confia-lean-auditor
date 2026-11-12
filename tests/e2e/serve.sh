#!/usr/bin/env bash
# Fresh runtime on every launch: seed demo data, then serve the real app (auth on, Lean on).
set -euo pipefail

# CONFIA_E2E_BACKEND=compat: os mesmos specs contra o app compat do obm-auditor.
if [ "${CONFIA_E2E_BACKEND:-confia}" = "compat" ]; then exec bash "$(dirname "$0")/serve-compat.sh"; fi

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
RUNTIME="${CONFIA_E2E_RUNTIME:-${TMPDIR:-/tmp}/confia-e2e-runtime}"
PORT="${CONFIA_E2E_PORT:-8765}"
PY="${CONFIA_E2E_PYTHON:-$ROOT/.venv/bin/python}"

case "$RUNTIME" in *confia-e2e*) rm -rf "$RUNTIME" ;; *) echo "refusing to wipe $RUNTIME" >&2; exit 1 ;; esac
mkdir -p "$RUNTIME"

export CONFIA_ENV=test
export CONFIA_COOKIE_SECURE=0
export CONFIA_AUTH_DIR="$RUNTIME/auth"
export CONFIA_INSTITUTIONAL_DIR="$RUNTIME/institutional"
export CONFIA_ASSESSMENTS_DIR="$RUNTIME/assessments"
export CONFIA_SUBMISSIONS_DIR="$RUNTIME/submissions"
export CONFIA_SUBMISSION_AUDITS_DIR="$RUNTIME/submission_audits"
export CONFIA_TEACHER_DECISIONS_DIR="$RUNTIME/teacher_decisions"
export CONFIA_TME_CASES_DIR="$RUNTIME/tme_cases"
unset CONFIA_MATHPIX_APP_ID CONFIA_MATHPIX_APP_KEY

cd "$ROOT"
"$PY" tests/e2e/seed.py
exec "$PY" -m uvicorn confia_lean_auditor.main:app --host 127.0.0.1 --port "$PORT"
