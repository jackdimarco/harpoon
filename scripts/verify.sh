#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export PATH="$HOME/.local/blood:$PATH"
export BLOOD_DB="${BLOOD_DB:-/tmp/harpoon-blood-store}"
export BLOOD_CACHE_DIR="${BLOOD_CACHE_DIR:-/tmp/harpoon-blood-cache}"
mkdir -p "$BLOOD_CACHE_DIR"

if [ "$(uname -s)" = "Linux" ] && [ -f /usr/local/include/webgpu/wgpu.h ] && [ -z "${BLOOD_CC:-}" ]; then
  chmod +x "$ROOT/scripts/wgpu-clang"
  export BLOOD_CC="$ROOT/scripts/wgpu-clang"
fi

echo "==> blood check"
blood check

echo "==> blood lint"
blood lint

echo "==> blood test"
blood test

echo "==> blood build"
mkdir -p /tmp/harpoon-build
blood build harpoon.main -o /tmp/harpoon-build/harpoon

echo "==> smoke run (demo Docker mode)"
/tmp/harpoon-build/harpoon --demo ps
/tmp/harpoon-build/harpoon --demo diagnose
/tmp/harpoon-build/harpoon --demo topology
/tmp/harpoon-build/harpoon --demo stats b2c3d4e5f678
/tmp/harpoon-build/harpoon --demo explain b2c3d4e5f678
/tmp/harpoon-build/harpoon --demo logs b2c3d4e5f678 --errors

echo "==> smoke run (demo Kubernetes mode)"
/tmp/harpoon-build/harpoon --demo --k8s ps
/tmp/harpoon-build/harpoon --demo --k8s diagnose
/tmp/harpoon-build/harpoon --demo --k8s topology
/tmp/harpoon-build/harpoon --demo --k8s events payments/fraud-scorer-8b3e1a-p4k8n
/tmp/harpoon-build/harpoon --demo --k8s stats
/tmp/harpoon-build/harpoon --demo --k8s explain
/tmp/harpoon-build/harpoon --demo --k8s logs production/checkout-api-7f9b8c-xk2p9 --errors
