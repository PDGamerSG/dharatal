#!/usr/bin/env bash
# Run every check CI runs, from a clean checkout, in one command:
#
#   scripts/verify.sh
#   SKIP_DOCKER=1 scripts/verify.sh
#
# Needs Python 3.11 or later with uv, Node.js 20 or later, and Docker unless SKIP_DOCKER=1.
# No API key is needed.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

step() { printf '\n==> %s\n' "$*"; }
pass() { printf 'PASS  %s\n' "$*"; }

step "Engine: install"
(cd engine && uv venv --python 3.11 --allow-existing -q && uv pip install -q -e ".[dev]")
pass "engine install"

step "Engine: tests"
(cd engine && .venv/bin/python -m pytest -q)
pass "engine tests"

step "Engine: seeded-error benchmark"
(cd engine && .venv/bin/dharatal benchmark --seeds 7 11)
pass "benchmark"

step "Workbench: lint and build"
(cd web && npm ci --no-audit --no-fund && npm run lint && npm run build)
pass "workbench"

if [ "${SKIP_DOCKER:-0}" != "1" ]; then
  step "Docker image builds and serves /api/health"
  docker build -q -t dharatal:verify .
  docker rm -f dharatal-verify >/dev/null 2>&1 || true
  docker run -d --name dharatal-verify --env-file .env.example -p 8765:10000 dharatal:verify >/dev/null
  trap 'docker rm -f dharatal-verify >/dev/null 2>&1 || true' EXIT
  ok=0
  for _ in $(seq 1 60); do
    if curl -sf "http://localhost:8765/api/health"; then ok=1; break; fi
    sleep 2
  done
  [ "$ok" = 1 ] || { docker logs dharatal-verify; exit 1; }
  echo
  pass "docker /api/health"
fi

printf '\nAll checks passed.\n'
