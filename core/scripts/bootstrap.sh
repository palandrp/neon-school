#!/usr/bin/env bash
# Initialize missing private paths; never replace existing settings.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
umask 077
mkdir -p private/import private/backups private/tailscale-config
chmod 700 private private/import private/backups private/tailscale-config
if [[ ! -f private/tailscale.env ]]; then
  printf 'TS_HOSTNAME=%s\n# TS_AUTHKEY=\n' "$NEON_SLUG" > private/tailscale.env
fi
chmod 600 private/tailscale.env
if [[ ! -f private/settings.env ]]; then
cat > private/settings.env <<SETTINGS
ORG_NAME=$NEON_TITLE
APP_TIMEZONE=$NEON_TIMEZONE
LOCAL_URL=http://localhost:$NEON_PORT
# PUBLIC_URL=https://your-node.your-tailnet.ts.net
# GOOGLE_CLIENT_ID=
# GOOGLE_CLIENT_SECRET=
SETTINGS
fi
chmod 600 private/settings.env
