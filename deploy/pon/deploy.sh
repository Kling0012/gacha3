#!/usr/bin/env bash
# pon.klinglab.app（ホームとガイドだけ）を組んで入れ物を起こし直す。トンネル pon は別に動かす（README 参照）
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../frontend"
npm ci --no-audit --no-fund
npm run build:pon
cd "$here"
docker compose -p gacha3-pon -f compose.yaml up -d --force-recreate
