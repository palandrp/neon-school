#!/usr/bin/env bash
# Rebuild the application in place, preserving the Compose project, volumes and private settings.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
compose=(docker compose --profile publication)
# Resolve the existing deployment before building or touching publication.
app=$(docker compose ps --status running -q app)
[[ -n "$app" ]] || { echo 'Start the existing deployment before updating.' >&2; exit 1; }
[[ -f private/settings.env ]] || { echo 'Missing existing private/settings.env.' >&2; exit 1; }
binding=$(docker compose port app 8080)
[[ "$binding" =~ ^127\.0\.0\.1:([0-9]+)$ ]] || { echo 'Unexpected host binding; inspect Compose.' >&2; exit 1; }
port=${BASH_REMATCH[1]}
[[ ${NEON_REQUESTED_PORT:-$port} == "$port" ]] || { echo 'Host port differs from running deployment.' >&2; exit 1; }
export NEON_PORT="$port" NEON_OPERATIONS_PORT="$port"
./scripts/bootstrap.sh
# Capture whether the old sidecar actually has the expected public route.
mode=local
if [[ -n $("${compose[@]}" ps --status running -q tailscale) ]]; then
  origin=$(./scripts/publish.sh origin)
  route=$("${compose[@]}" exec -T tailscale tailscale serve status --json)
  mode=$(printf '%s' "$route" | docker compose exec -T app python -c 'import json,sys; from importlib import import_module; funnel_config=import_module(sys.argv[2]+".publication").funnel_config; d=json.load(sys.stdin) or {}; expected=funnel_config(sys.argv[1]); print("public" if all(d.get(k)==v for k,v in expected.items()) and all(not v for k,v in d.items() if k not in expected) else "enrolled" if not any(d.values()) else "unexpected")' "$origin" "$NEON_RUNTIME_MODULE")
  [[ "$mode" != unexpected ]] || { echo 'Unexpected Tailscale routes; inspect before updating.' >&2; exit 1; }
fi
# Build while the old service remains available. Back up using the old running image.
docker compose build app
./scripts/publish.sh off
./scripts/backup.sh
# The previous container is replaced, never the named volumes.
docker compose up -d --no-deps --force-recreate --wait app
docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.cli check
case "$mode" in
  public) ./scripts/publish.sh on;;
  enrolled) ./scripts/publish.sh init;;
esac
printf 'Update complete. Existing data and node identity retained.\n'
