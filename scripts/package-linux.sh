#!/usr/bin/env bash
# Build on Linux (including WSL). Frontend and documentation must be generated.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
engine=$(realpath "${1:?usage: package-linux.sh ENGINE [PREVIOUS]}")
previous=${2:-}
test -x "$(dirname "$engine")/cyinstall-ui"
test -f frontend/dist/index.html
test -f Documentation/Documentation.html
uv sync --project backend --locked --group build
verify=(scripts/verify_cyinstaller.py --engine "$engine" --platform linux-x64)
if [ -n "$previous" ]; then verify+=(--previous "$previous"); fi
backend/.venv/bin/python "${verify[@]}"
"$engine" --json manifest validate .cyinstaller/cyinstaller.json
if [ "${COLABCONNECT_SKIP_TESTS:-0}" != 1 ]; then
    backend/.venv/bin/python -m pytest backend/tests -q -p no:cacheprovider
fi
version=$(backend/.venv/bin/python -c 'from colabconnect import __version__; print(__version__)')
output="$root/out/v$version-linux-x64"
export PYINSTALLER_CONFIG_DIR="$root/.cache/pyinstaller"
test ! -e "$output"
backend/.venv/bin/python -m PyInstaller --noconfirm --clean --distpath dist/linux-x64 --workpath build/pyinstaller-linux scripts/ColabConnect.spec
payload="$root/dist/linux-x64/CyColabConnect"
cp README.md README.fr.md LICENSE NOTICE CHANGELOG.md "$payload/"
cp -R docs Documentation integrations "$payload/"
backend/.venv/bin/python scripts/verify_standalone.py "$payload/CyColabConnect"
args=(release --manifest .cyinstaller/cyinstaller.json --changelog CHANGELOG.md --app-dir "$payload" --version "$version" --out "$output" --platform linux-x64 --notes-file "$root/out/v$version-linux-notes.md")
if [ -n "$previous" ]; then args+=(--previous "$(realpath "$previous")"); fi
"$engine" "${args[@]}"
printf 'Linux release: %s\n' "$output"
