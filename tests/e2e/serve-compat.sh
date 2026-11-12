#!/usr/bin/env bash
# Modo compat: o mesmo front e os mesmos specs, servidos pelo app compat do obm-auditor
# (backend/compat_confia) em vez do backend deste repositório.
#
#   CONFIA_E2E_BACKEND=compat npx playwright test
#
# A cada execução: banco Postgres descartável recriado, migrations, seed de demonstração
# (as mesmas contas e escolas do seed.py) e o compat na porta do teste. O front servido é
# o static/ deste checkout.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OBM="${CONFIA_E2E_OBM_ROOT:-$ROOT/../obm-auditor}"
PORT="${CONFIA_E2E_PORT:-8765}"
RUNTIME="${CONFIA_E2E_RUNTIME:-${TMPDIR:-/tmp}/confia-e2e-compat-runtime}"
DB_URL="${CONFIA_E2E_DATABASE_URL:-postgresql+psycopg://obm:obm@localhost:5435/obm_compat_e2e}"

case "$RUNTIME" in *confia-e2e*) rm -rf "$RUNTIME" ;; *) echo "refusing to wipe $RUNTIME" >&2; exit 1 ;; esac
mkdir -p "$RUNTIME"

export DATABASE_URL="$DB_URL"
# O front servido: este checkout, ou outro (ex.: a branch da prova completa) por CONFIA_E2E_FRONT_DIR.
export CONFIA_FRONT_DIR="${CONFIA_E2E_FRONT_DIR:-$ROOT/app/confia_lean_auditor/static}"
export CONFIA_BLOB_DIR="$RUNTIME/blobs" CONFIA_TME_ARTIFACTS_DIR="$RUNTIME/tme_artifacts"
export CONFIA_DEMO_PASSWORD="${CONFIA_E2E_PASSWORD:-confia-e2e}"
# OCR: o "mathpix" do front é apelido do OCR do obm. Padrão: sem chave, a prévia dá 503
# como no backend do confia sem Mathpix. CONFIA_E2E_OCR_PROVIDER=fake liga o OCR falso do
# obm (texto fixo, sem rede), que a suíte TME usa. O `fake_test` fica ligado só em teste.
if [ "${CONFIA_E2E_OCR_PROVIDER:-none}" = "fake" ]; then
  export OCR_PROVIDER=fake
else
  export OCR_PROVIDER=mistral MISTRAL_API_KEY=
fi
export CONFIA_FAKE_RECOGNIZER=true
# Prova em PDF (F6d): o worker roda dentro do app; o leitor de teste usa o texto embutido no
# PDF (não é OCR) para a separação das questões ser determinística e sem chamada paga.
export CONFIA_EXAM_WORKER="${CONFIA_E2E_EXAM_WORKER:-true}"
export CONFIA_EXAM_PAGE_READER="${CONFIA_E2E_EXAM_PAGE_READER:-pdf_text_test}"
export LOG_TO_DB=false LOG_TO_FILE=false COOKIE_SECURE=false
# Análise ConfIA: motor real do obm (sanitizer, formalizer, Lean) com a LLM simulada do
# próprio obm (loadtest/mock_llm.py): sem custo e sem chave. Padrão "vazia": a LLM não
# credita nada e só as regras determinísticas do obm decidem sobre o texto de verdade
# (uma solução errada perde ponto). "canonica" lê qualquer texto como a solução correta.
MOCK_PORT="${CONFIA_E2E_MOCK_LLM_PORT:-8766}"
export LLM_PROVIDER=openai OPENAI_BASE_URL="http://127.0.0.1:$MOCK_PORT/v1" OPENAI_API_KEY=sk-mock
export CACHE_ENABLED=false MOCK_LLM_EXTRACTION="${CONFIA_E2E_MOCK_EXTRACTION:-vazia}"
unset VIRTUAL_ENV

cd "$OBM"
# TME² 2026: as cinco questões são corrigidas pelo obm (PLANO_TME_OBM.md, fase T9);
# o motor de pauta do confia não é mais extraído.
uv run python -m scripts.compat.reset_db "$DATABASE_URL"
uv run alembic upgrade head >/dev/null
uv run python -m backend.compat_confia.cli seed-demo --password-env CONFIA_DEMO_PASSWORD
uv run uvicorn loadtest.mock_llm:app --host 127.0.0.1 --port "$MOCK_PORT" >"$RUNTIME/mock_llm.log" 2>&1 &
MOCK_PID=$!
trap 'kill "$MOCK_PID" 2>/dev/null || true' EXIT INT TERM
uv run uvicorn backend.compat_confia.app:app --host 127.0.0.1 --port "$PORT"
