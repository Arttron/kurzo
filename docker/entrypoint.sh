#!/bin/sh
# Download models on the first start (idempotent), then run the server offline.
set -eu
if [ "${KIT_SKIP_PREFETCH:-0}" != "1" ]; then
  echo "Checking and downloading models (first start can take a long time)..."
  kit prefetch
fi
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
exec kit serve --host 0.0.0.0 --port 8710
