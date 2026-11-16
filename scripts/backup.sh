#!/bin/bash
# ガチャツール3.0 自動バックアップスクリプト
#
# DB (pg_dump --format=custom) と アップロードファイル (tar.gz) をバックアップする。
# pg_dump は読み取り専用であり、DB に一切書き込まない。
#
# 使い方:
#   ./scripts/backup.sh
#   ./scripts/backup.sh --env dev
#   ./scripts/backup.sh --env prod --retention 14 --dir /opt/backups
#
# cron 登録例 (毎日 3:00):
#   ※cron は HOME ディレクトリで実行されるため、相対パス指定だと
#     「./scripts/backup.sh: not found」になります（スクリプト内の cd に
#     届きません）。必ず絶対パスで指定してください。
#   0 3 * * * /opt/gacha3/scripts/backup.sh --env prod >> /opt/gacha3/backups/backup.log 2>&1

set -euo pipefail

# バックアップファイルにはユーザーのパスワードハッシュ等が含まれるため、
# 作成直後から所有者のみ読み取り可能（0644 で漏れないように）にする
umask 077

# プロジェクトディレクトリに移動（cron実行時に備える）
cd "$(cd "$(dirname "$0")" && pwd)/.."
ENV="prod"
RETENTION_DAYS=7
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(pwd)"
BACKUP_DIR="$PROJECT_DIR/backups"

# ---- 引数パース ----
while [[ $# -gt 0 ]]; do
    case "$1" in
        --env)
            ENV="$2"
            shift 2
            ;;
        --retention)
            RETENTION_DAYS="$2"
            shift 2
            ;;
        --dir)
            BACKUP_DIR="$2"
            shift 2
            ;;
        *)
            echo "不明な引数: $1" >&2
            exit 1
            ;;
    esac
done

# ---- 定数 ----
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
DB_FILE="$BACKUP_DIR/db_${TIMESTAMP}.dump"
UPLOADS_FILE="$BACKUP_DIR/uploads_${TIMESTAMP}.tar.gz"
LOG_PREFIX="[backup $(date '+%Y-%m-%d %H:%M:%S')]"

# ---- 環境ごとの設定 ----
case "$ENV" in
    prod)
        DB_CONTAINER="gacha3-db"
        UPLOADS_VOLUME="gacha3-prod_backend_uploads"
        COMPOSE_FILE="docker-compose.prod.yml"
        ;;
    dev)
        DB_CONTAINER="gacha3-dev-db"
        UPLOADS_VOLUME="gacha3-dev_backend_uploads"
        COMPOSE_FILE="docker-compose.yml"
        ;;
    *)
        echo "$LOG_PREFIX ERROR: 不明な環境: $ENV (prod または dev)" >&2
        exit 1
        ;;
esac

# ---- DB接続情報 ----
DB_USER="postgres"
DB_NAME="gacha3"

# 本番: ルート .env.prod → backend/.env の順で検索
# 開発: backend/.env.dev
if [ "$ENV" = "prod" ]; then
    for _F in "$PROJECT_DIR/.env.prod" "$PROJECT_DIR/backend/.env"; do
        if [ -f "$_F" ]; then
            _U=$(grep -E '^POSTGRES_USER=' "$_F" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'" || true)
            _N=$(grep -E '^POSTGRES_DB=' "$_F" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'" || true)
            [ -n "${_U:-}" ] && DB_USER="$_U"
            [ -n "${_N:-}" ] && DB_NAME="$_N"
            break
        fi
    done
else
    _F="$PROJECT_DIR/backend/.env.dev"
    if [ -f "$_F" ]; then
        _U=$(grep -E '^POSTGRES_USER=' "$_F" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'" || true)
        _N=$(grep -E '^POSTGRES_DB=' "$_F" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'" || true)
        [ -n "${_U:-}" ] && DB_USER="$_U"
        [ -n "${_N:-}" ] && DB_NAME="$_N"
    fi
fi

# ---- ディレクトリ準備 ----
mkdir -p "$BACKUP_DIR"

echo "$LOG_PREFIX === バックアップ開始 (env=$ENV, retention=${RETENTION_DAYS}d) ==="

# ---- 前提チェック ----
if ! docker info > /dev/null 2>&1; then
    echo "$LOG_PREFIX ERROR: Docker が起動していません" >&2
    exit 1
fi

# 本番DBの置き場所は backend/.env の DATABASE_URL で判断する。
# Neon（neon.tech）なら URL で pg_dump、それ以外（2026-11-16 から khome の gacha3-db）はコンテナ内で pg_dump。
USE_NEON=false
if [ "$ENV" = "prod" ] && grep -E '^DATABASE_URL=' backend/.env | head -1 | grep -q 'neon\.tech'; then
    USE_NEON=true
fi

if [ "$USE_NEON" = true ]; then
    # 本番DBはNeon: backend/.env の DATABASE_URL (postgresql+asyncpg://...) を libpq 形式に変換して使う
    NEON_URL=$(grep -E '^DATABASE_URL=' backend/.env | head -1 | cut -d= -f2- | sed 's|postgresql+asyncpg://|postgresql://|' | sed 's|?ssl=|?sslmode=|')
    if [ -z "$NEON_URL" ]; then
        echo "$LOG_PREFIX ERROR: backend/.env に DATABASE_URL がありません" >&2
        exit 1
    fi
elif ! docker ps --format '{{.Names}}' | grep -qx "$DB_CONTAINER"; then
    echo "$LOG_PREFIX ERROR: DBコンテナが起動していません: $DB_CONTAINER" >&2
    exit 1
fi

# ================================================================
# 1. DB バックアップ (pg_dump --format=custom)
#    - 読み取り専用。DBに一切変更を加えない
#    - custom形式は圧縮済み。pg_restore で復元する
# ================================================================
echo "$LOG_PREFIX DBダンプ取得中..."

db_success=false
if [ "$USE_NEON" = true ]; then
    docker run --rm postgres:15-alpine pg_dump \
        --dbname="$NEON_URL" \
        --format=custom \
        --no-owner \
        --no-acl \
        > "$DB_FILE" 2>/dev/null \
        && db_success=true
else
    docker exec "$DB_CONTAINER" pg_dump \
        -U "$DB_USER" \
        -d "$DB_NAME" \
        --format=custom \
        --no-owner \
        --no-acl \
        > "$DB_FILE" 2>/dev/null \
        && db_success=true
fi

if [ "$db_success" = true ]; then
    DB_SIZE=$(du -h "$DB_FILE" | cut -f1)
    echo "$LOG_PREFIX DBダンプ完了: $(basename "$DB_FILE") ($DB_SIZE)"
else
    echo "$LOG_PREFIX ERROR: DBダンプ失敗" >&2
    rm -f "$DB_FILE"
    exit 1
fi

# ================================================================
# 2. アップロードファイル バックアップ (tar.gz)
# ================================================================
echo "$LOG_PREFIX アップロードファイル バックアップ中..."

uploads_success=false
# tar はコンテナ内rootで動かすが、出力は stdout でホスト側に受け取る。
# BACKUP_DIR をコンテナにマウントして直接書かせると、コンテナ側の umask(022)
# で root:644 のファイルが作られ、スクリプトの umask 077 が無効になるため。
docker run --rm \
    -v "${UPLOADS_VOLUME}:/data:ro" \
    alpine tar cz -C /data . \
    > "$UPLOADS_FILE" 2>/dev/null \
    && uploads_success=true

if [ "$uploads_success" = true ]; then
    UPLOADS_SIZE=$(du -h "$UPLOADS_FILE" | cut -f1)
    echo "$LOG_PREFIX アップロード完了: $(basename "$UPLOADS_FILE") ($UPLOADS_SIZE)"
else
    echo "$LOG_PREFIX WARNING: アップロードファイルのバックアップに失敗（ボリュームが存在しない可能性）"
    rm -f "$UPLOADS_FILE"
fi

# ================================================================
# 3. ローテーション (古いバックアップの削除)
# ================================================================
echo "$LOG_PREFIX ローテーション: ${RETENTION_DAYS}日以上古いファイルを削除..."

DELETED_DB=$(find "$BACKUP_DIR" -name 'db_*.dump' -mtime +"$RETENTION_DAYS" -print -delete 2>/dev/null | wc -l)
DELETED_UPLOADS=$(find "$BACKUP_DIR" -name 'uploads_*.tar.gz' -mtime +"$RETENTION_DAYS" -print -delete 2>/dev/null | wc -l)

echo "$LOG_PREFIX 削除: DB ${DELETED_DB}個, アップロード ${DELETED_UPLOADS}個"

# ================================================================
# 4. サマリー
# ================================================================
TOTAL_DB=$(find "$BACKUP_DIR" -name 'db_*.dump' 2>/dev/null | wc -l)
TOTAL_UPLOADS=$(find "$BACKUP_DIR" -name 'uploads_*.tar.gz' 2>/dev/null | wc -l)
TOTAL_SIZE=$(du -sh "$BACKUP_DIR" 2>/dev/null | cut -f1)

echo "$LOG_PREFIX === バックアップ完了 ==="
echo "$LOG_PREFIX 保持中: DB ${TOTAL_DB}個, アップロード ${TOTAL_UPLOADS}個"
echo "$LOG_PREFIX 総容量: ${TOTAL_SIZE}"
