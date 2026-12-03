#!/usr/bin/env bash
# Called from a consumer checkout or the standalone Core checkout.
NEON_ROOT=${NEON_ROOT:-$(pwd)}
cd "$NEON_ROOT"
if [[ -f product.env ]]; then source ./product.env; fi
: "${NEON_SLUG:=neon-core}" "${NEON_TITLE:=NEON // Core}" "${NEON_TIMEZONE:=UTC}" "${NEON_RUNTIME_MODULE:=neon_core}"
NEON_RUNTIME_MODULE=${NEON_RUNTIME_OVERRIDE:-$NEON_RUNTIME_MODULE}
export NEON_SLUG NEON_TITLE NEON_TIMEZONE NEON_RUNTIME_MODULE
# Retain the original Operations port variable for installed deployments.
export NEON_PORT=${NEON_PORT:-${NEON_OPERATIONS_PORT:-8080}}
