#!/usr/bin/env bash
# Create private host directories/config only if absent; launch the Compose service and wait for health.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
./scripts/bootstrap.sh
# Recreating app invalidates a shared network namespace. Leave publication off
# until the operator explicitly reapplies the verified OAuth/Funnel configuration.
./scripts/publish.sh off
docker compose up -d --build --wait app
printf '\nReady. Open the configured LOCAL_URL (or PUBLIC_URL in OAuth mode). Create the first account using:\n  docker compose exec app python -m %s.cli user you@example.com admin --local\n' "$NEON_RUNTIME_MODULE"
