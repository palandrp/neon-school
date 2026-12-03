#!/usr/bin/env bash
# Export a consistent SQLite snapshot from the volume to a private host directory.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
umask 077
mkdir -p private/backups
path=$(docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.cli backup | tr -d '\r')
name=${path##*/}
docker compose cp "app:$path" "private/backups/$name"
chmod 600 "private/backups/$name"
printf 'Saved private/backups/%s\n' "$name"
