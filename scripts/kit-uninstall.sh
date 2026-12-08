#!/bin/bash
# Remove the Local AI Kit service and application. Asks before deleting documents, chats and models.
set -uo pipefail
APP_HOME="$HOME/Library/Application Support/LocalAIKit"
LABEL="lt.localaikit.server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
rm -f "$PLIST"
rm -rf "$APP_HOME/app"
echo "Service and application removed."

read -r -p "Also delete documents, chats, OCR data and downloaded models in $APP_HOME? [y/N] " ans
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  rm -rf "$APP_HOME"
  echo "Data deleted. Ollama models stay in ~/.ollama (remove them with: ollama rm qwen3:14b bge-m3)."
fi
