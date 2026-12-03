#!/usr/bin/env bash
# Manage only the dedicated Compose node. The app stays usable without Tailscale.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
umask 077
config_dir=private/tailscale-config
config="$config_dir/serve.json"
compose=(docker compose --profile publication)
mkdir -p "$config_dir"
chmod 700 private "$config_dir"
# Atomic replacement in the mounted directory triggers containerboot's config watcher.
write_config() {
  local temp
  temp=$(mktemp "$config_dir/.serve-XXXXXX") || return 1
  if cat > "$temp" && mv -f "$temp" "$config"; then return 0; fi
  rm -f "$temp"; return 1
}
failed_publication() {
  # Preserve stopped container logs for operator diagnosis, but clear the route.
  "${compose[@]}" stop tailscale >/dev/null || echo 'WARNING: could not stop sidecar; verify public access manually.' >&2
  printf '{}\n' | write_config || echo 'WARNING: could not clear private Serve configuration.' >&2
}
node_origin() {
  "${compose[@]}" exec -T tailscale tailscale status --json | docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.publication origin
}
stop_publication() {
  # Remove the sidecar first: no public listener remains even if the reset fails.
  "${compose[@]}" rm -s -f tailscale >/dev/null || return 1
  printf '{}\n' | write_config
}
harden() {
  "${compose[@]}" exec -T tailscale tailscale set --ssh=false --webclient=false --accept-routes=false --advertise-routes= --advertise-exit-node=false --exit-node= --auto-update=false --accept-dns=false >&2 || return 1
  "${compose[@]}" exec -T tailscale tailscale debug prefs | docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.publication prefs
}
initialize() {
  stop_publication || return 1
  if [[ ! -f private/tailscale.env ]]; then
    printf 'TS_HOSTNAME=%s\n# TS_AUTHKEY=\n' "$NEON_SLUG" > private/tailscale.env || return 1
  fi
  chmod 600 private/tailscale.env || return 1
  docker compose up -d --wait app >&2 || return 1
  "${compose[@]}" up -d --no-deps tailscale >&2 || return 1
  local origin
  for ((i=0; i<60; i++)); do
    if origin=$(node_origin 2>/dev/null) &&
       "${compose[@]}" exec -T tailscale tailscale serve status --json 2>/dev/null | docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.publication empty 2>/dev/null; then harden || return 1; printf '%s\n' "$origin"; return; fi
    sleep 2
  done
  echo 'Node not ready. Inspect private/tailscale.env and docker compose --profile publication logs tailscale; check device approval.' >&2
  return 1
}
case "${1:-}" in
  init)
    # Enrollment only: an empty Serve config never enables public access.
    if ! initialize; then failed_publication; exit 1; fi
    ;;
  on)
    # Start from an unpublished state. Any failure after enrollment shuts it down.
    trap failed_publication EXIT
    origin=$(initialize)
    generated=$(docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.publication config "$origin")
    printf '%s\n' "$generated" | write_config
    for ((i=0; i<30; i++)); do
      if "${compose[@]}" exec -T tailscale tailscale serve status --json 2>/dev/null | docker compose exec -T app python -m ${NEON_RUNTIME_MODULE}.publication verify "$origin" 2>/dev/null; then
        trap - EXIT
        printf 'Funnel configured: %s\nVerify HTTPS and Google login from an independent network before sharing.\n' "$origin"
        exit 0
      fi
      sleep 2
    done
    echo 'Funnel configuration was not confirmed. Publication stopped; inspect tailnet HTTPS and Funnel policy.' >&2
    exit 1
    ;;
  off) stop_publication; echo 'Publication stopped. Tailscale identity retained.';;
  origin) node_origin;;
  status)
    running=$("${compose[@]}" ps --status running -q tailscale)
    if [[ -z "$running" ]]; then echo 'Publication sidecar is stopped.'; exit 0; fi
    node_origin
    "${compose[@]}" exec -T tailscale tailscale funnel status
    ;;
  *) echo 'Usage: scripts/publish.sh init|on|off|origin|status' >&2; exit 2;;
esac
