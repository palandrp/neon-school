#!/usr/bin/env bash
# Export a consistent SQLite snapshot from the volume to a private host directory.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p private/backups
path=$(docker compose exec -T app python -m neon_operations.cli backup | tr -d '\r')
name=${path##*/}
docker compose cp "app:$path" "private/backups/$name"
chmod 600 "private/backups/$name"
printf 'Saved private/backups/%s\n' "$name"
