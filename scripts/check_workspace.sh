#!/usr/bin/env bash
# Run isolated regression checks without installing packages or contacting providers.
set -euo pipefail
cd "$(dirname "$0")/.."
scratch="$(python3 -c 'import tempfile; print(tempfile.mkdtemp(prefix="josie-check-"))')"
trap 'rm -rf -- "$scratch"' EXIT
bash -n scripts/termux_connected_apps.sh
sh -n scripts/build_ish_installer.sh
isolated() {
  env -i HOME="$scratch" TMPDIR="$scratch" PATH="$PATH" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 "$@"
}
isolated python3 -m unittest discover -s tests -v
isolated python3 agi connectors status
isolated python3 bin/agi status
