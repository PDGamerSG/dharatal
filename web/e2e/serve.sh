#!/usr/bin/env bash
# Starts the review server for the end-to-end run: a fresh store, the Sarvam stand-in,
# and a synthetic submission to upload. Neo4j is used when NEO4J_URI is set.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PY="${DHARATAL_PY:-$ROOT/engine/.venv/bin}"
WORK="$HERE/.work"
PORT="${E2E_PORT:-8020}"
STUB_PORT="${E2E_STUB_PORT:-8766}"

mkdir -p "$WORK"
find "$WORK" -mindepth 1 -maxdepth 1 -exec rm -r {} +
"$PY/dharatal" synth "$WORK/upload" >/dev/null
# A scanned annexure (an image, no text layer) for the OCR path.
"$PY/python" -c "import sys; sys.path.insert(0, '$ROOT/engine'); from tests.test_ocr import _scanned_pdf; _scanned_pdf(sys.argv[1])" "$WORK/upload/Annexure 7 scanned.pdf"

"$PY/python" "$ROOT/engine/tests/sarvam_stub.py" "$STUB_PORT" &
STUB=$!
trap 'kill $STUB 2>/dev/null || true' EXIT

export SARVAM_API_KEY=e2e DHARATAL_SARVAM_URL="http://127.0.0.1:$STUB_PORT" DHARATAL_OCR=sarvam
export DHARATAL_DATA_DIR="$WORK/data" DHARATAL_WEB_DIR="$ROOT/web/dist"
"$PY/dharatal" serve --port "$PORT"
