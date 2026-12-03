#!/usr/bin/env bash
# Run from the consumer repository; stage only a tested submodule update.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
[[ $# == 1 ]] || { echo 'Usage: scripts/sync-core.sh <tag-or-commit>' >&2; exit 2; }
[[ $(git ls-files --stage core | awk '$1==160000 {print $1}') == 160000 ]] || { echo 'Attach Core as a Git submodule first.' >&2; exit 1; }
[[ -z $(git status --porcelain --untracked-files=no) ]] || { echo 'Commit product changes before updating Core.' >&2; exit 1; }
git submodule update --init --recursive core
[[ -z $(git -C core status --porcelain) ]] || { echo 'Core checkout has local changes.' >&2; exit 1; }
old=$(git -C core rev-parse HEAD)
git -C core fetch origin --tags
target=$(git -C core rev-parse --verify "$1^{commit}")
rollback() { git -C core checkout --detach "$old" >/dev/null; }
trap rollback EXIT
git -C core checkout --detach "$target"
(cd core && python3 -m unittest discover -s tests -v)
python3 -m unittest discover -s tests -v
trap - EXIT
git add core
printf 'Core dependency staged: %s -> %s\n' "$old" "$target"
