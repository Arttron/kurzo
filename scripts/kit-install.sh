#!/bin/bash
# Local AI Kit installer for Apple Silicon Macs. Runs as the current user, no admin rights.
# Run it from an extracted release folder (double-click "Install Local AI Kit.command" or run it in Terminal).
# Re-running it is safe: finished downloads are skipped, the server service is replaced.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
APP_HOME="$HOME/Library/Application Support/LocalAIKit"
APP="$APP_HOME/app"
LOGS="$APP_HOME/logs"
HF="$APP_HOME/hf"
LABEL="lt.localaikit.server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UV_VERSION="0.13.10"
OLLAMA_URL="http://127.0.0.1:11434"
KIT_URL="http://127.0.0.1:8710"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

step() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
wait_url() { # url seconds
  for _ in $(seq "$2"); do curl -fsS -o /dev/null "$1" 2>/dev/null && return 0; sleep 1; done
  return 1
}

[ -f "$SRC/pyproject.toml" ] && [ -f "$SRC/uv.lock" ] || fail "Run this script from the extracted Local AI Kit folder."

step "Checking this Mac"
[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || fail "An Apple Silicon Mac is required."
RAM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
[ "$RAM_GB" -ge 16 ] || fail "At least 16 GB of memory is required (this Mac has $RAM_GB GB)."
FREE_GB=$(( $(df -k "$HOME" | awk 'NR==2 {print $4}') / 1048576 ))
[ "$FREE_GB" -ge 25 ] || fail "At least 25 GB of free disk space is required ($FREE_GB GB free)."
echo "Apple Silicon, $RAM_GB GB memory, $FREE_GB GB free"

step "Copying the application"
mkdir -p "$APP" "$LOGS" "$HF"
rsync -a --delete --exclude '.venv' --exclude 'dist' --exclude '__pycache__' "$SRC/" "$APP/"
echo "$APP"

step "Installing uv $UV_VERSION"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" \
    | env UV_INSTALL_DIR="$HOME/.local/bin" INSTALLER_NO_MODIFY_PATH=1 sh
fi
uv --version

step "Installing Python 3.12 and dependencies"
EXTRAS=""
for e in $(cat "$APP/extras.txt" 2>/dev/null); do EXTRAS="$EXTRAS --extra $e"; done
(cd "$APP" && uv sync --frozen --no-dev $EXTRAS)

step "Checking Ollama"
if ! command -v ollama >/dev/null 2>&1 && [ ! -d /Applications/Ollama.app ] && [ ! -d "$HOME/Applications/Ollama.app" ]; then
  echo "Downloading Ollama"
  TMP="$(mktemp -d)"
  curl -fL --retry 3 -o "$TMP/Ollama.zip" "https://ollama.com/download/Ollama-darwin.zip"
  mkdir -p "$HOME/Applications"
  ditto -x -k "$TMP/Ollama.zip" "$HOME/Applications"
  rm -rf "$TMP"
fi
if ! curl -fsS -o /dev/null "$OLLAMA_URL/api/version" 2>/dev/null; then
  open -a Ollama 2>/dev/null || open "$HOME/Applications/Ollama.app"
  wait_url "$OLLAMA_URL/api/version" 60 || fail "Ollama did not start. Open the Ollama app and run this installer again."
fi
echo "Ollama is running"

if grep -qw docling "$APP/extras.txt" 2>/dev/null && ! command -v tesseract >/dev/null 2>&1; then
  step "Installing Tesseract OCR"
  if command -v brew >/dev/null 2>&1; then
    brew install tesseract
  else
    echo "WARNING: Tesseract is not installed and Homebrew is missing."
    echo "Scanned documents and images will not be recognised until Tesseract is installed."
  fi
fi

step "Downloading models (this can take a while; re-run to resume)"
(cd "$APP" && env HF_HOME="$HF" uv run --frozen --no-dev $EXTRAS kit prefetch) \
  || fail "Some downloads failed. Check the internet connection and run the installer again."

step "Starting the Local AI Kit service"
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$APP/.venv/bin/kit</string><string>serve</string></array>
  <key>WorkingDirectory</key><string>$APP</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    <key>HF_HOME</key><string>$HF</string>
    <key>HF_HUB_OFFLINE</key><string>1</string>
    <key>TRANSFORMERS_OFFLINE</key><string>1</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$LOGS/server.log</string>
  <key>StandardErrorPath</key><string>$LOGS/server.log</string>
</dict>
</plist>
PLIST
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
wait_url "$KIT_URL/api/health" 90 || fail "The server did not start. See $LOGS/server.log"

step "Checking the installation"
(cd "$APP" && env HF_HOME="$HF" HF_HUB_OFFLINE=1 "$APP/.venv/bin/kit" doctor) || echo "Some checks failed (see above)."

step "Done"
echo "Local AI Kit is running at $KIT_URL"
open "$KIT_URL"
