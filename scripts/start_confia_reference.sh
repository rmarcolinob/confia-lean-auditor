#!/bin/sh
# One origin, one existing teacher, one persistent store. No installation or migration.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
PYTHON="$ROOT/../confia-lean-auditor/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then PYTHON=python3; fi
if [ "${1:-}" = "--offline" ]; then
    shift
    exec "$PYTHON" scripts/run_teacher_direct_live.py --offline --serve "$@"
fi
if [ "${1:-}" = "--live" ]; then shift; fi
exec "$PYTHON" scripts/run_teacher_direct_live.py --serve "$@"
