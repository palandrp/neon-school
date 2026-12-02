#!/usr/bin/env bash
# Initialize missing private paths; never replace existing settings.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p private/import private/backups private/tailscale-config
chmod 700 private private/import private/backups private/tailscale-config
if [[ ! -f private/tailscale.env ]]; then
  printf 'TS_HOSTNAME=neon-operations\n# TS_AUTHKEY=\n' > private/tailscale.env
fi
chmod 600 private/tailscale.env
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
chmod 600 private/settings.env
