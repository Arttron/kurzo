#!/bin/bash
# Local AI Kit installer for Linux (x86_64 or aarch64, systemd). Runs as the current user;
# sudo is asked only to install Ollama and Tesseract from the system package manager.
# Run it from an extracted release folder. Re-running it is safe: finished downloads are skipped,
# the service unit is replaced.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
APP_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/local-ai-kit"
APP="$APP_HOME/app"
LOGS="$APP_HOME/logs"
HF="$APP_HOME/hf"
UNIT_NAME="local-ai-kit.service"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UV_VERSION="0.13.10"
OLLAMA_URL="http://127.0.0.1:11434"
KIT_URL="http://127.0.0.1:8710"
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"

step() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
wait_url() { # url seconds
  for _ in $(seq "$2"); do curl -fsS -o /dev/null "$1" 2>/dev/null && return 0; sleep 1; done
  return 1
}
as_root() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi; }

[ -f "$SRC/pyproject.toml" ] && [ -f "$SRC/uv.lock" ] || fail "Run this script from the extracted Local AI Kit folder."

step "Checking this computer"
[ "$(uname -s)" = "Linux" ] || fail "This installer is for Linux."
case "$(uname -m)" in x86_64|aarch64) ;; *) fail "An x86_64 or aarch64 processor is required.";; esac
command -v systemctl >/dev/null 2>&1 || fail "systemd is required. On other setups use the Docker installation."
command -v curl >/dev/null 2>&1 || fail "curl is required (install it with your package manager)."
command -v rsync >/dev/null 2>&1 || fail "rsync is required (install it with your package manager)."
RAM_GB=$(( $(awk '/MemTotal/ {print $2}' /proc/meminfo) / 1048576 ))
[ "$RAM_GB" -ge 16 ] || fail "At least 16 GB of memory is required (this computer has $RAM_GB GB)."
mkdir -p "$APP_HOME"
FREE_GB=$(( $(df -k "$APP_HOME" | awk 'NR==2 {print $4}') / 1048576 ))
[ "$FREE_GB" -ge 25 ] || fail "At least 25 GB of free disk space is required ($FREE_GB GB free)."
echo "$(uname -m), $RAM_GB GB memory, $FREE_GB GB free"
if command -v nvidia-smi >/dev/null 2>&1; then echo "NVIDIA GPU detected (Ollama will use it)"; else echo "No GPU detected: answers will be slower on the processor"; fi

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
if ! command -v ollama >/dev/null 2>&1; then
  echo "Installing Ollama with its official installer (https://ollama.com/install.sh); it asks for sudo."
  curl -fsSL https://ollama.com/install.sh | sh
fi
if ! curl -fsS -o /dev/null "$OLLAMA_URL/api/version" 2>/dev/null; then
  as_root systemctl enable --now ollama 2>/dev/null || true
  wait_url "$OLLAMA_URL/api/version" 60 || fail "Ollama did not start. Run 'ollama serve' in another terminal and run this installer again."
fi
echo "Ollama is running"

if grep -qw docling "$APP/extras.txt" 2>/dev/null && ! command -v tesseract >/dev/null 2>&1; then
  step "Installing Tesseract OCR"
  if command -v apt-get >/dev/null 2>&1; then as_root apt-get install -y tesseract-ocr
  elif command -v dnf >/dev/null 2>&1; then as_root dnf install -y tesseract
  elif command -v pacman >/dev/null 2>&1; then as_root pacman -S --noconfirm tesseract
  elif command -v zypper >/dev/null 2>&1; then as_root zypper install -y tesseract-ocr
  else
    echo "WARNING: no supported package manager found. Install Tesseract manually."
    echo "Scanned documents and images will not be recognised until then."
  fi
fi

step "Downloading models (this can take a while; re-run to resume)"
(cd "$APP" && env HF_HOME="$HF" KIT_DATA_DIR="$APP_HOME" uv run --frozen --no-dev $EXTRAS kit prefetch) \
  || fail "Some downloads failed. Check the internet connection and run the installer again."

step "Starting the Local AI Kit service"
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/$UNIT_NAME" <<UNIT
[Unit]
Description=Local AI Kit
After=network-online.target

[Service]
WorkingDirectory=$APP
ExecStart=$APP/.venv/bin/kit serve
Environment=HF_HOME=$HF
Environment=HF_HUB_OFFLINE=1
Environment=TRANSFORMERS_OFFLINE=1
Environment=KIT_DATA_DIR=$APP_HOME
Restart=always
RestartSec=3
StandardOutput=append:$LOGS/server.log
StandardError=append:$LOGS/server.log

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable "$UNIT_NAME" >/dev/null
systemctl --user restart "$UNIT_NAME"
# keep the service running without an open login session
loginctl enable-linger "$USER" 2>/dev/null || echo "Note: could not enable lingering; the service runs while you are logged in."
wait_url "$KIT_URL/api/health" 90 || fail "The server did not start. See $LOGS/server.log"

step "Checking the installation"
(cd "$APP" && env HF_HOME="$HF" HF_HUB_OFFLINE=1 KIT_DATA_DIR="$APP_HOME" "$APP/.venv/bin/kit" doctor) || echo "Some checks failed (see above)."

step "Done"
echo "Local AI Kit is running at $KIT_URL"
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null 2>&1; then xdg-open "$KIT_URL" >/dev/null 2>&1 || true; fi
