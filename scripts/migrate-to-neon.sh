#!/bin/bash
# gacha3 DB移行スクリプト: 本番Docker postgres -> Neon
#
# 使い方:
#   ./migrate-to-neon.sh "postgresql://user:pass@ep-xxx-pooler.xx.aws.neon.tech/gacha3?sslmode=require"
#
# 事前にNeonコンソールでプロジェクト作成済みであること（DB名は何でもよい。
# 空でないDBへの流し込みはエラーになるので、基本は作成直後の空DBへ）。
set -euo pipefail

NEON_URL="${1:?usage: migrate-to-neon.sh <NEON_DATABASE_URL>}"
SRC_CONTAINER="gacha3-db"
SRC_DB="gacha3"
STAMP=$(date +%Y%m%d_%H%M%S)
DUMP_FILE="/tmp/gacha3_neon_${STAMP}.dump"

echo "=== 1. 本番DBのダンプ取得 (${SRC_CONTAINER}/${SRC_DB}) ==="
docker exec "$SRC_CONTAINER" pg_dump -U postgres -d "$SRC_DB" --format=custom --no-owner > "$DUMP_FILE"
echo "dump: $DUMP_FILE ($(du -h "$DUMP_FILE" | cut -f1))"

echo "=== 2. Neonへリストア ==="
docker run --rm -i \
    -v "$DUMP_FILE":/dump:ro \
    postgres:15-alpine \
    pg_restore --no-owner --no-privileges --dbname="$NEON_URL" --verbose /dump 2>&1 | tail -5
echo "リストア完了"

echo "=== 3. 行数検証 ==="
TABLES=$(docker exec "$SRC_CONTAINER" psql -U postgres -d "$SRC_DB" -t -A -c \
    "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")

FAIL=0
for t in $TABLES; do
    SRC_N=$(docker exec "$SRC_CONTAINER" psql -U postgres -d "$SRC_DB" -t -A -c "SELECT count(*) FROM \"$t\"")
    DST_N=$(docker run --rm postgres:15-alpine psql "$NEON_URL" -t -A -c "SELECT count(*) FROM \"$t\"" 2>/dev/null)
    if [ "$SRC_N" = "$DST_N" ]; then
        echo "  OK  $t: $SRC_N"
    else
        echo "  NG  $t: src=$SRC_N dst=${DST_N:-ERROR}"
        FAIL=1
    fi
done

rm -f "$DUMP_FILE"
if [ "$FAIL" = 1 ]; then
    echo "=== 検証失敗: 一致しないテーブルあり ==="
    exit 1
fi
echo "=== 移行完了・全テーブル行数一致 ==="
echo "次: backend/.env の DATABASE_URL を Neon (postgresql+asyncpg://...) に変更し、"
echo "    docker compose -f docker-compose.prod.yml up -d backend で再起動"
