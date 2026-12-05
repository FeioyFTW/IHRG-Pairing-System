#!/bin/sh
# Builds "desktop/dist/IHRG Swiss Manager.app". Run on a Mac (Apple silicon or Intel builds
# for that kind of Mac only):
#   sh desktop/build-mac.sh
# Needs Python 3.10-3.12 from python.org or Homebrew (python3 on PATH).
set -e
here="$(cd "$(dirname "$0")" && pwd)"
venv="$here/.venv-mac"
py="$venv/bin/python"

if [ ! -x "$py" ]; then
    echo "Creating the build environment in $venv"
    python3 -m venv "$venv"
fi
"$py" -m pip install --disable-pip-version-check -q -r "$here/requirements-desktop.txt"

"$py" -m PyInstaller --noconfirm --clean \
    --workpath "$here/build" \
    --distpath "$here/dist" \
    "$here/ihrg-swiss-manager.spec"

# The app isn't signed: remove the "downloaded" flag on this Mac so it opens without a warning.
xattr -dr com.apple.quarantine "$here/dist/IHRG Swiss Manager.app" 2>/dev/null || true

echo
echo "Built: $here/dist/IHRG Swiss Manager.app"
