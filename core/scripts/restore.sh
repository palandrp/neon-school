#!/usr/bin/env bash
# Offline restore: stop the service before replacing its database; requires a verified supported-schema snapshot.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ $# == 1 && -f "$1" ]] || { echo 'Usage: scripts/restore.sh /path/to/backup.sqlite3' >&2; exit 2; }
file=$(realpath "$1")
echo 'Restoring replaces the live database and revokes sessions. Stop Funnel first.' >&2
printf 'Type RESTORE to continue: '
read -r answer
[[ "$answer" == RESTORE ]] || exit 1
./scripts/publish.sh off
docker compose stop app
docker compose run --rm --no-deps -T app sh -c 'set -eu; umask 077; d=$(mktemp -d /data/.restore-XXXXXX); trap '\''rm -rf "$d"'\'' EXIT; cat > "$d/backup.sqlite3"; python -m "$1" restore "$d/backup.sqlite3"' sh "$NEON_RUNTIME_MODULE" < "$file"
docker compose up -d --wait app
