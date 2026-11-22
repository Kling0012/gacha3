#!/usr/bin/env bash
# pon.klinglab.app（ホームとガイドだけ）を組んで入れ物を起こし直す。トンネル pon は別に動かす（README 参照）
# 機械に node が無くても組めるよう、組むのは node:22-slim の入れ物の中（frontend/Dockerfile.prod と同じ）
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
front="$here/../../frontend"
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$front:/w" -w /w node:22-slim \
  sh -c 'npm ci --no-audit --no-fund && npm run build:pon'
docker compose -p gacha3-pon -f "$here/compose.yaml" up -d --force-recreate site
