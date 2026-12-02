#!/usr/bin/env bash
# Transfer trusted local CSVs to a temporary container directory and invoke the workbook adapter.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# -lt 1 || $# -gt 2 ]]; then echo 'Usage: scripts/import.sh /absolute/path/to/csv-directory [--apply]' >&2; exit 2; fi
folder=$(realpath "$1")
mode=${2:-}
[[ -d "$folder" && ( -z "$mode" || "$mode" == --apply ) ]] || exit 2
# Only CSV files are transferred. The temporary directory is removed even on failure.
shopt -s nullglob
files=("$folder"/*.csv)
((${#files[@]})) || { echo 'No CSV files found.' >&2; exit 2; }
(cd "$folder"; names=(); for f in "${files[@]}"; do names+=("${f##*/}"); done; tar -cf - -- "${names[@]}") | docker compose exec -T app sh -c 'set -eu; umask 077; d=$(mktemp -d); trap '\''rm -rf "$d"'\'' EXIT; tar -xf - -C "$d"; python -m neon_operations.cli import "$d" "$@"' sh ${mode:+"$mode"}
