#!/usr/bin/env bash

BLOOD_VERSION="$(awk -F '"' '/^[[:space:]]*toolchain:/ { print $2; exit }' workspace.blood)"
if [[ ! "$BLOOD_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "error: expected a pinned Blood version in workspace.blood" >&2
  exit 1
fi

export PATH="$HOME/.local/blood:$PATH"
export BLOOD_DB="${BLOOD_DB:-/tmp/harpoon-blood-store-$BLOOD_VERSION}"
export BLOOD_CACHE_DIR="${BLOOD_CACHE_DIR:-/tmp/harpoon-blood-cache}"
