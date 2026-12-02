#!/usr/bin/env bash
# Create private host directories/config only if absent; launch the Compose service and wait for health.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p private/import private/backups
if [[ ! -f private/settings.env ]]; then
cat > private/settings.env <<SETTINGS
ORG_NAME=NEON // Operations
APP_TIMEZONE=Asia/Yerevan
LOCAL_URL=http://localhost:${NEON_OPERATIONS_PORT:-8080}
# PUBLIC_URL=https://your-node.your-tailnet.ts.net
# GOOGLE_CLIENT_ID=
# GOOGLE_CLIENT_SECRET=
SETTINGS
fi
# Recreating app invalidates a shared network namespace. Leave publication off
# until the operator explicitly reapplies the verified OAuth/Funnel configuration.
./scripts/publish.sh off
docker compose up -d --build --wait app
printf '\nReady. Open the configured LOCAL_URL (or PUBLIC_URL in OAuth mode). Create the first account using:\n  docker compose exec app python -m neon_operations.cli user you@example.com admin --local\n'
