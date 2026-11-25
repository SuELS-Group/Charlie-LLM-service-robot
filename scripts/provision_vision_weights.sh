#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 ]]; then
  echo "Usage: bash scripts/provision_vision_weights.sh [LOCAL_WEIGHTS_FILE]" >&2
  exit 2
fi

model_name=yolo11x-seg.pt
model_url="https://github.com/ultralytics/assets/releases/download/v8.4.0/$model_name"
model_sha256=4e53a5f5fd3ee2ae3361c62169c6bb3ed4ae251dd0e57606e230955aa52d919c
model_dir="$HOME/.local/share/pg-llm-service-robot/models/vision"
model_path="$model_dir/$model_name"

valid_weights() {
  [[ -f "$1" ]] && printf '%s  %s\n' "$model_sha256" "$1" | sha256sum --check --status
}

if valid_weights "$model_path"; then
  echo "YOLO weights are ready at $model_path"
  exit 0
fi

mkdir -p -- "$model_dir"
partial="$(mktemp "$model_dir/.$model_name.XXXXXX")"
trap 'if [[ -e "$partial" ]]; then unlink -- "$partial"; fi' EXIT

if [[ $# -eq 1 ]]; then
  cp -- "$1" "$partial"
else
  curl --fail --location --silent --show-error --retry 3 --connect-timeout 10 \
    --max-time 300 --output "$partial" "$model_url"
fi

if ! valid_weights "$partial"; then
  echo "SHA-256 verification failed for $model_name." >&2
  exit 1
fi

mv -fT -- "$partial" "$model_path"
echo "YOLO weights are ready at $model_path"
