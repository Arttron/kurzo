#!/bin/bash
# Remove the Local AI Kit service and application on Linux. Asks before deleting documents, chats and models.
set -uo pipefail
APP_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/local-ai-kit"
UNIT_NAME="local-ai-kit.service"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

systemctl --user disable --now "$UNIT_NAME" 2>/dev/null
rm -f "$UNIT_DIR/$UNIT_NAME"
systemctl --user daemon-reload 2>/dev/null
rm -rf "$APP_HOME/app"
echo "Service and application removed."

read -r -p "Also delete documents, chats, OCR data and downloaded models in $APP_HOME? [y/N] " ans
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  rm -rf "$APP_HOME"
  echo "Data deleted. Ollama models stay in ~/.ollama (remove them with: ollama rm qwen3:14b bge-m3)."
fi
