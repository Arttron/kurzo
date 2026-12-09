#!/bin/bash
# Build a release archive: dist/local-ai-kit-<version>.tar.gz plus its .sha256.
# The archive holds the committed sources, the built UI and the installer.
# Usage: scripts/make_release.sh [profile]   (default: the current src/kit/build.json)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ "${1:-}" != "" ]; then
  uv run python scripts/build_kit.py "$1" --skip-ui
fi

if [ -n "$(git status --porcelain -- src pyproject.toml uv.lock ':!src/kit/build.json')" ]; then
  echo "Commit the changes in src/, pyproject.toml and uv.lock first." >&2
  exit 1
fi

(cd ui && npm run build >/dev/null)

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"
NAME="local-ai-kit-$VERSION"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

git archive --format=tar --prefix="$NAME/" HEAD | tar -x -C "$STAGE"
mkdir -p "$STAGE/$NAME/src/kit/static"
cp -R src/kit/static/. "$STAGE/$NAME/src/kit/static/"
# the build.json in the working tree may come from a profile just built above
cp src/kit/build.json "$STAGE/$NAME/src/kit/build.json"
# extras for `uv sync`, so the installer does not need Python to read build.json
uv run python -c "from kit.build_config import load_build_config as l; print(' '.join(l('$STAGE/$NAME/src/kit/build.json').extras()))" > "$STAGE/$NAME/extras.txt"
cp scripts/kit-install.sh "$STAGE/$NAME/Install Local AI Kit.command"
chmod +x "$STAGE/$NAME/Install Local AI Kit.command"
cp scripts/kit-uninstall.sh "$STAGE/$NAME/Uninstall Local AI Kit.command"
cp scripts/kit-install-linux.sh "$STAGE/$NAME/install-linux.sh"
cp scripts/kit-uninstall-linux.sh "$STAGE/$NAME/uninstall-linux.sh"
chmod +x "$STAGE/$NAME/install-linux.sh" "$STAGE/$NAME/uninstall-linux.sh"
rm -rf "$STAGE/$NAME/tests" "$STAGE/$NAME/ui" "$STAGE/$NAME/Local-AI-Kit-Implementation-Plan-v2-EN.md"

mkdir -p dist
tar -czf "dist/$NAME.tar.gz" -C "$STAGE" "$NAME"
(cd dist && shasum -a 256 "$NAME.tar.gz" > "$NAME.tar.gz.sha256")
echo "dist/$NAME.tar.gz"
cat "dist/$NAME.tar.gz.sha256"
