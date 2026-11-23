#!/usr/bin/env bash
# pon（アプリ本体）を組んで起こし、migration を head まで当てる。何度流してもよい（データは残る）。
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ -e "$here/env/backend.env" ] || "$here/make-env.sh"
DC=(docker compose -p gacha3-ponapp -f "$here/compose.yaml" --env-file "$here/env/.env")
"${DC[@]}" build backend frontend
"${DC[@]}" up -d --wait db redis
"${DC[@]}" run --rm --no-deps backend alembic upgrade head
"${DC[@]}" up -d backend frontend
for _ in $(seq 60); do curl -fsS "http://127.0.0.1:${PONAPP_PORT:-18797}/api/health" >/dev/null 2>&1 && break; sleep 2; done
curl -fsS "http://127.0.0.1:${PONAPP_PORT:-18797}/api/health"; echo
