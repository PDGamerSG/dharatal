#!/bin/bash
# The Neo4j entrypoint turns every NEO4J_* variable into a setting, so the
# password arrives as GRAPH_PASSWORD and becomes NEO4J_AUTH here.
set -euo pipefail
if [ -z "${GRAPH_PASSWORD:-}" ]; then
  echo "GRAPH_PASSWORD must be set" >&2
  exit 1
fi
export NEO4J_AUTH="neo4j/${GRAPH_PASSWORD}"
exec /startup/docker-entrypoint.sh "$@"
