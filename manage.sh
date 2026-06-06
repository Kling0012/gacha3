#!/bin/bash
# ガチャツール3.0 統合管理スクリプト
# 使い方: ./manage.sh <env> <command> [options]
#   env:     dev | prod
#   command: start | stop | restart | status | logs | migrate | reset-db

set -e

cd "$(dirname "$0")"

# ---- 定数 ----
COMPOSE_DEV="docker-compose.yml"
COMPOSE_PROD="docker-compose.prod.yml"
ENV_DEV="backend/.env.dev"
ENV_PROD="backend/.env"

# ---- カラー出力 ----
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

info()    { echo -e "${BLUE}$*${NC}"; }
success() { echo -e "${GREEN}$*${NC}"; }
warn()    { echo -e "${YELLOW}$*${NC}"; }
error()   { echo -e "${RED}$*${NC}" >&2; }

# ---- ヘルプ ----
usage() {
    cat <<EOF
使い方: ./manage.sh <env> <command> [options]

  env:
    dev   開発環境 (docker-compose.yml)
    prod  本番環境 (docker-compose.prod.yml)

  command:
    start           コンテナをビルド・起動し、マイグレーションを実行
    stop            コンテナを停止
    restart         停止してから起動
    status          コンテナ状態とヘルスチェックを表示
    logs [service]  ログを表示 (service 省略時は全サービス選択)
    migrate         マイグレーションのみ実行 (alembic upgrade head)
    reset-db        DBを完全リセット (dev のみ)
    psql            APPコンテナからpsqlに接続
    dump [file]     DBダンプを取得 (デフォルト: backup_YYYYMMDD_HHMMSS.sql)
    restore <file>  ダンプファイルからDBを復元
    backup          DB+アップロードの自動バックアップ (scripts/backup.sh)
    setup-backup-cron  cron に毎日3:00の自動バックアップを登録
    dbshell <sql>   SQLを直接実行

例:
    ./manage.sh dev start
    ./manage.sh prod status
    ./manage.sh dev logs backend
    ./manage.sh prod migrate
    ./manage.sh dev reset-db
    ./manage.sh dev psql
    ./manage.sh prod dump
    ./manage.sh prod dump mybackup.sql
    ./manage.sh dev restore mybackup.sql
    ./manage.sh prod backup
    ./manage.sh prod setup-backup-cron
    ./manage.sh dev dbshell "SELECT count(*) FROM users;"
EOF
    exit 1
}

# ---- 引数チェック ----
if [ $# -lt 2 ]; then
    usage
fi

ENV="$1"
CMD="$2"
shift 2

# ---- 環境設定 ----
case "$ENV" in
    dev)
        COMPOSE_FILE="$COMPOSE_DEV"
        ENV_FILE="$ENV_DEV"
        ENV_LABEL="開発環境"
        FRONTEND_URL="http://localhost:5173"
        PROJECT_NAME="gacha3-dev"
        ;;
    prod)
        COMPOSE_FILE="$COMPOSE_PROD"
        ENV_FILE="$ENV_PROD"
        ENV_LABEL="本番環境"
        FRONTEND_URL="https://irgatya.klinglab.site"
        PROJECT_NAME="gacha3-prod"
        ;;
    *)
        error "❌ 不明な環境: $ENV (dev または prod を指定してください)"
        usage
        ;;
esac

# ---- docker compose コマンド検出 ----
if docker compose version > /dev/null 2>&1; then
    DC="docker compose"
elif command -v docker-compose > /dev/null 2>&1; then
    DC="docker-compose"
else
    error "❌ docker compose / docker-compose が見つかりません。"
    exit 1
fi

DC_CMD="$DC -f $COMPOSE_FILE"

# ---- 前提チェック ----
check_docker() {
    if ! docker info > /dev/null 2>&1; then
        error "❌ Docker が起動していません。"
        exit 1
    fi
}

check_env_file() {
    if [ ! -f "$ENV_FILE" ]; then
        error "❌ 環境変数ファイルが見つかりません: $ENV_FILE"
        if [ "$ENV" = "prod" ]; then
            error "   backend/.env.example を参考に backend/.env を作成してください。"
        else
            error "   backend/.env.dev を作成してください。"
        fi
        exit 1
    fi
}

# ---- DB 起動待ち ----
wait_for_db() {
    info "⏳ データベース起動待ち..."
    MAX_RETRIES=30
    RETRY_COUNT=0
    until $DC_CMD exec -T db pg_isready -U postgres > /dev/null 2>&1; do
        RETRY_COUNT=$((RETRY_COUNT + 1))
        if [ "$RETRY_COUNT" -ge "$MAX_RETRIES" ]; then
            error "❌ データベース起動タイムアウト"
            $DC_CMD logs db
            exit 1
        fi
        echo "  待機中... ($RETRY_COUNT/$MAX_RETRIES)"
        sleep 2
    done
    success "✅ データベース起動完了"
}

# ---- マイグレーション ----
run_migrate() {
    info "🔄 マイグレーション実行中..."
    # 開発環境は統合コンテナ(app)、本番環境は backend
    local SERVICE_NAME="backend"
    local WORK_DIR="/app"
    if [ "$ENV" = "dev" ]; then
        SERVICE_NAME="app"
        WORK_DIR="/app/backend"
    fi
    $DC_CMD exec -T -w $WORK_DIR $SERVICE_NAME alembic upgrade head
    success "✅ マイグレーション完了"
}

# ---- ヘルスチェック ----
run_health_check() {
    info "📊 ヘルスチェック中..."
    sleep 5

    # バックエンド
    # DEV: curl が使えるので exec 経由, PROD: curl 非搭載のため python3 で確認
    if [ "$ENV" = "dev" ]; then
        if $DC_CMD exec -T app curl -sf http://localhost:8000/api/health > /dev/null 2>&1; then
            success "  ✅ バックエンドAPI (:8000)"
        else
            warn "  ⚠️  バックエンドAPI - 起動中..."
        fi
    else
        if docker exec gacha3-backend python3 -c \
            "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health').read()" \
            > /dev/null 2>&1; then
            success "  ✅ バックエンドAPI (gacha3-backend:8000)"
        else
            warn "  ⚠️  バックエンドAPI - 起動中..."
        fi
    fi

    # 管理者API
    # DEV: ホストポート 8001 にアクセス, PROD: expose のみなので docker exec で確認
    if [ "$ENV" = "dev" ]; then
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8001/health 2>/dev/null || echo "000")
        if [ "$HTTP_CODE" = "200" ]; then
            success "  ✅ 管理者API (localhost:8001)"
        else
            warn "  ⚠️  管理者API - 起動中... (HTTP: $HTTP_CODE)"
        fi
    else
        if docker exec gacha3-admin-backend python3 -c \
            "import urllib.request; urllib.request.urlopen('http://localhost:8001/health').read()" \
            > /dev/null 2>&1; then
            success "  ✅ 管理者API (gacha3-admin-backend:8001)"
        else
            warn "  ⚠️  管理者API - 起動中..."
        fi
    fi

    # フロントエンド
    if [ "$ENV" = "dev" ]; then
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5173 2>/dev/null || echo "000")
        if [ "$HTTP_CODE" = "200" ]; then
            success "  ✅ フロントエンド (localhost:5173)"
        else
            warn "  ⚠️  フロントエンド - 起動中... (HTTP: $HTTP_CODE)"
        fi
    else
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:7083 2>/dev/null || echo "000")
        if [ "$HTTP_CODE" = "200" ]; then
            success "  ✅ フロントエンド Nginx (localhost:7083) ← Caddy 転送先"
        else
            warn "  ⚠️  フロントエンド Nginx - 起動中... (HTTP: $HTTP_CODE)"
        fi
    fi
}

# ================================================================
# コマンド実装
# ================================================================

cmd_start() {
    check_docker
    check_env_file

    echo ""
    echo "======================================"
    echo "  ガチャツール3.0 ${ENV_LABEL} 起動中..."
    echo "======================================"

    # 既存コンテナ確認・クリーンアップ
    info "📦 既存コンテナを確認中..."
    $DC_CMD down --remove-orphans 2>/dev/null || true

    # PROD: compose 管理外（手動起動など）の同名コンテナを強制削除
    if [ "$ENV" = "prod" ]; then
        for CNAME in gacha3-frontend gacha3-backend gacha3-admin-backend gacha3-db gacha3-redis; do
            if docker ps -a --format "{{.Names}}" | grep -qx "${CNAME}"; then
                warn "  → 残存コンテナ ${CNAME} を削除..."
                docker rm -f "${CNAME}" > /dev/null 2>&1
            fi
        done
    fi

    # ビルド & 起動
    info "🔨 コンテナをビルド中..."
    $DC_CMD build

    info "🚀 コンテナを起動中..."
    $DC_CMD up -d

    wait_for_db
    run_migrate
    run_health_check

    echo ""
    echo "======================================"
    success "  ✅ 起動完了 (${ENV_LABEL})"
    echo "======================================"
    echo ""
    if [ "$ENV" = "dev" ]; then
        echo "📌 アクセス先:"
        echo "  - フロントエンド: http://localhost:5173"
        echo "  - メインAPI:      http://localhost:8000/api/docs"
        echo "  - 管理者API:      http://localhost:8001/docs"
    else
        echo "📌 アクセス先:"
        echo "  - サイト:         https://irgatya.klinglab.site"
        echo "  - 管理者API:      http://localhost:8001/docs (ローカルのみ)"
    fi
    echo ""
}

cmd_stop() {
    check_docker

    echo ""
    echo "======================================"
    echo "  ガチャツール3.0 ${ENV_LABEL} 停止中..."
    echo "======================================"
    echo ""

    $DC_CMD down --remove-orphans

    echo ""
    success "✅ 停止完了 (${ENV_LABEL})"
    echo ""
}

cmd_restart() {
    cmd_stop
    cmd_start
}

cmd_status() {
    check_docker

    echo ""
    echo "======================================"
    echo "  ガチャツール3.0 ${ENV_LABEL} 状態"
    echo "======================================"
    echo ""

    info "📦 コンテナ一覧:"
    $DC_CMD ps
    echo ""

    info "📊 ヘルスチェック:"

    # バックエンド
    # DEV: curl 搭載, PROD: python3 で内部確認
    if [ "$ENV" = "dev" ]; then
        if $DC_CMD exec -T app curl -sf http://localhost:8000/api/health > /dev/null 2>&1; then
            success "  ✅ バックエンドAPI (:8000)"
        else
            warn "  ❌ バックエンドAPI (:8000) - 応答なし"
        fi
    else
        if docker exec gacha3-backend python3 -c \
            "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health').read()" \
            > /dev/null 2>&1; then
            success "  ✅ バックエンドAPI (gacha3-backend:8000)"
        else
            warn "  ❌ バックエンドAPI (gacha3-backend:8000) - 応答なし"
        fi
    fi

    # 管理者API
    # DEV: localhost:8001, PROD: expose のみなので docker exec で内部確認
    if [ "$ENV" = "dev" ]; then
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8001/health 2>/dev/null || echo "000")
        if [ "$HTTP_CODE" = "200" ]; then
            success "  ✅ 管理者API (localhost:8001)"
        else
            warn "  ❌ 管理者API (localhost:8001) - HTTP: $HTTP_CODE"
        fi
    else
        if docker exec gacha3-admin-backend python3 -c \
            "import urllib.request; urllib.request.urlopen('http://localhost:8001/health').read()" \
            > /dev/null 2>&1; then
            success "  ✅ 管理者API (gacha3-admin-backend:8001)"
        else
            warn "  ❌ 管理者API (gacha3-admin-backend:8001) - 応答なし"
        fi
    fi

    # 管理者API 認証テスト (パスワードを .env から読み取り)
    if [ -f "$ENV_FILE" ]; then
        ADMIN_PASS=$(grep -E '^ADMIN_PASSWORD=' "$ENV_FILE" | cut -d= -f2- | tr -d '"' | tr -d "'")
        if [ -n "$ADMIN_PASS" ]; then
            if [ "$ENV" = "dev" ]; then
                AUTH_CODE=$(curl -s -o /dev/null -w "%{http_code}" \
                    -u "admin:${ADMIN_PASS}" \
                    http://localhost:8001/admin/users 2>/dev/null || echo "000")
            else
                AUTH_CODE=$(docker exec -e _ADMIN_CREDS="admin:${ADMIN_PASS}" gacha3-admin-backend \
                    python3 -c "import urllib.request, base64, os
creds = base64.b64encode(os.environ['_ADMIN_CREDS'].encode()).decode()
req = urllib.request.Request('http://localhost:8001/admin/users')
req.add_header('Authorization', 'Basic ' + creds)
try:
    print(urllib.request.urlopen(req).getcode())
except urllib.error.HTTPError as e:
    print(e.code)
except Exception:
    print('000')" 2>/dev/null || echo "000")
            fi
            if [ "$AUTH_CODE" = "200" ]; then
                success "  ✅ 管理者API 認証テスト"
            else
                warn "  ⚠️  管理者API 認証テスト - HTTP: $AUTH_CODE"
            fi
        fi
    fi

    # フロントエンド
    if [ "$ENV" = "dev" ]; then
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5173 2>/dev/null || echo "000")
        if [ "$HTTP_CODE" = "200" ]; then
            success "  ✅ フロントエンド (localhost:5173)"
        else
            warn "  ❌ フロントエンド (localhost:5173) - HTTP: $HTTP_CODE"
        fi
    else
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:7083 2>/dev/null || echo "000")
        if [ "$HTTP_CODE" = "200" ]; then
            success "  ✅ フロントエンド Nginx (localhost:7083)"
        else
            warn "  ❌ フロントエンド Nginx (localhost:7083) - HTTP: $HTTP_CODE"
        fi

        # HTTPS チェック (prod のみ)
        HTTPS_CODE=$(curl -s -o /dev/null -w "%{http_code}" https://irgatya.klinglab.site 2>/dev/null || echo "000")
        if [ "$HTTPS_CODE" = "200" ]; then
            success "  ✅ HTTPS (irgatya.klinglab.site)"
        else
            warn "  ⚠️  HTTPS (irgatya.klinglab.site) - HTTP: $HTTPS_CODE"
        fi
    fi

    echo ""
    info "💾 ディスク使用量:"
    docker system df
    echo ""
}

cmd_logs() {
    check_docker

    SERVICE="$1"

    if [ -z "$SERVICE" ]; then
        echo ""
        echo "======================================"
        echo "  サービスを選択してください:"
        echo "======================================"
        echo "  1) 全サービス"
        echo "  2) backend"
        echo "  3) admin-backend"
        echo "  4) frontend"
        echo "  5) db"
        echo "  6) redis"
        echo ""
        read -p "番号を入力 [1-6]: " -r CHOICE
        echo ""

        case "$CHOICE" in
            1) $DC_CMD logs -f ;;
            2) $DC_CMD logs -f backend ;;
            3) $DC_CMD logs -f admin-backend ;;
            4) $DC_CMD logs -f frontend ;;
            5) $DC_CMD logs -f db ;;
            6) $DC_CMD logs -f redis ;;
            *)
                error "❌ 無効な選択です"
                exit 1
                ;;
        esac
    else
        info "📋 ${SERVICE} のログを表示中..."
        $DC_CMD logs -f "$SERVICE"
    fi
}

cmd_migrate() {
    check_docker
    check_env_file

    echo ""
    echo "======================================"
    echo "  マイグレーション実行 (${ENV_LABEL})"
    echo "======================================"
    echo ""

    run_migrate
}

cmd_reset_db() {
    # reset-db は dev のみ許可
    if [ "$ENV" = "prod" ]; then
        error "❌ reset-db は本番環境では実行できません。"
        error "   本番DBのリセットが必要な場合は手動で実行してください。"
        exit 1
    fi

    check_docker

    echo ""
    echo "======================================"
    echo "  ⚠️  データベースリセット (開発環境)"
    echo "======================================"
    echo ""
    echo "このコマンドは以下を実行します:"
    echo "  1. 全コンテナの停止"
    echo "  2. データベースボリュームの削除"
    echo "  3. コンテナの再起動"
    echo "  4. マイグレーションの実行"
    echo ""
    warn "⚠️  警告: すべてのデータが削除されます！"
    echo ""
    read -p "本当に実行しますか? (yes/no): " -r
    echo ""

    if [ "$REPLY" != "yes" ]; then
        info "❌ キャンセルされました"
        exit 0
    fi

    info "🛑 コンテナを停止中..."
    $DC_CMD down -v

    info "🚀 コンテナを再起動中..."
    $DC_CMD up -d

    wait_for_db
    run_migrate

    echo ""
    echo "======================================"
    success "  ✅ リセット完了"
    echo "======================================"
    echo ""
    echo "💡 アクセス先:"
    echo "  - フロントエンド: http://localhost:5173"
    echo "  - メインAPI:      http://localhost:8000/api/docs"
    echo "  - 管理者API:      http://localhost:8001/docs"
    echo ""
}

# ---- DB接続情報取得 ----
get_db_vars() {
    if [ -f "$ENV_FILE" ]; then
        DB_USER=$(grep -E '^POSTGRES_USER=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'")
        DB_PASS=$(grep -E '^POSTGRES_PASSWORD=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'")
        DB_NAME=$(grep -E '^POSTGRES_DB=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'")
    fi
    DB_USER="${DB_USER:-postgres}"
    DB_PASS="${DB_PASS:-postgres}"
    DB_NAME="${DB_NAME:-gacha3}"
    DB_HOST="db"
}

# ---- APPコンテナ名取得 ----
get_app_service() {
    if [ "$ENV" = "dev" ]; then
        echo "app"
    else
        echo "backend"
    fi
}

# ---- psql接続 ----
cmd_psql() {
    check_docker

    get_db_vars
    local SERVICE=$(get_app_service)

    echo ""
    info "🐘 psql に接続中... (${ENV_LABEL})"
    info "   ホスト: $DB_HOST / DB: $DB_NAME / ユーザー: $DB_USER"
    echo ""

    $DC_CMD exec -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME"
}

# ---- DBダンプ ----
cmd_dump() {
    check_docker

    get_db_vars
    local SERVICE=$(get_app_service)
    local DUMP_FILE="${1:-backup_$(date +%Y%m%d_%H%M%S).sql}"

    echo ""
    echo "======================================"
    echo "  DBダンプ取得 (${ENV_LABEL})"
    echo "======================================"
    echo ""

    info "📦 ダンプ実行中... → $DUMP_FILE"

    $DC_CMD exec -T -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        pg_dump -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" \
        --no-owner --no-acl > "$DUMP_FILE"

    if [ $? -eq 0 ]; then
        local SIZE=$(du -h "$DUMP_FILE" | cut -f1)
        success "✅ ダンプ完了: $DUMP_FILE ($SIZE)"
    else
        error "❌ ダンプ失敗"
        rm -f "$DUMP_FILE"
        exit 1
    fi
    echo ""
}

# ---- DBリストア ----
cmd_restore() {
    check_docker

    local DUMP_FILE="$1"
    if [ -z "$DUMP_FILE" ]; then
        error "❌ リストアファイルを指定してください"
        error "   使い方: ./manage.sh $ENV restore <file.sql>"
        exit 1
    fi

    if [ ! -f "$DUMP_FILE" ]; then
        error "❌ ファイルが見つかりません: $DUMP_FILE"
        exit 1
    fi

    get_db_vars
    local SERVICE=$(get_app_service)

    echo ""
    echo "======================================"
    echo "  ⚠️  DBリストア (${ENV_LABEL})"
    echo "======================================"
    echo ""
    warn "⚠️  警告: 現在のデータベースの内容は上書きされます！"
    echo "  ファイル: $DUMP_FILE"
    echo ""
    read -p "本当に実行しますか? (yes/no): " -r
    echo ""

    if [ "$REPLY" != "yes" ]; then
        info "❌ キャンセルされました"
        exit 0
    fi

    info "🔄 リストア実行中..."

    # 既存の接続を切断してDBを再作成
    $DC_CMD exec -T -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        psql -h "$DB_HOST" -U "$DB_USER" -d postgres \
        -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DB_NAME' AND pid <> pg_backend_pid();" > /dev/null 2>&1

    $DC_CMD exec -T -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        psql -h "$DB_HOST" -U "$DB_USER" -d postgres \
        -c "DROP DATABASE IF EXISTS \"$DB_NAME\";" > /dev/null 2>&1

    $DC_CMD exec -T -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        psql -h "$DB_HOST" -U "$DB_USER" -d postgres \
        -c "CREATE DATABASE \"$DB_NAME\";" > /dev/null 2>&1

    # ダンプファイルをリストア
    cat "$DUMP_FILE" | $DC_CMD exec -T -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" > /dev/null 2>&1

    if [ $? -eq 0 ]; then
        success "✅ リストア完了: $DUMP_FILE"
    else
        error "❌ リストア失敗"
        exit 1
    fi
    echo ""
}

# ---- SQL直接実行 ----
cmd_dbshell() {
    check_docker

    local SQL="$1"
    if [ -z "$SQL" ]; then
        error "❌ SQLを指定してください"
        error "   使い方: ./manage.sh $ENV dbshell \"SELECT ...\""
        exit 1
    fi

    get_db_vars
    local SERVICE=$(get_app_service)

    $DC_CMD exec -T -e PGPASSWORD="$DB_PASS" "$SERVICE" \
        psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" \
        -c "$SQL"
}

# ---- 自動バックアップ ----
cmd_backup() {
    check_docker

    local SCRIPT="./scripts/backup.sh"
    if [ ! -f "$SCRIPT" ]; then
        error "❌ バックアップスクリプトが見つかりません: $SCRIPT"
        exit 1
    fi

    echo ""
    info "💾 バックアップ実行中 (${ENV_LABEL})..."
    echo ""

    bash "$SCRIPT" --env "$ENV"
}

# ---- cron バックアップ登録 ----
cmd_setup_backup_cron() {
    local PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
    local CRON_CMD="cd ${PROJECT_DIR} && ./scripts/backup.sh --env ${ENV} >> backups/backup.log 2>&1"
    local CRON_ENTRY="0 3 * * * ${CRON_CMD}"

    echo ""
    echo "======================================"
    echo "  自動バックアップ cron 登録 (${ENV_LABEL})"
    echo "======================================"
    echo ""
    info "以下の cron エントリを登録します:"
    echo ""
    echo "  $CRON_ENTRY"
    echo ""

    # 既存エントリの確認
    if crontab -l 2>/dev/null | grep -qF "scripts/backup.sh --env ${ENV}"; then
        warn "既に ${ENV_LABEL} のバックアップ cron が登録されています:"
        crontab -l 2>/dev/null | grep "scripts/backup.sh"
        echo ""
        read -p "上書きしますか? (yes/no): " -r
        if [ "$REPLY" != "yes" ]; then
            info "キャンセルされました"
            exit 0
        fi
        # 既存エントリを削除
        crontab -l 2>/dev/null | grep -v "scripts/backup.sh --env ${ENV}" | crontab -
    fi

    # エントリ追加
    (crontab -l 2>/dev/null; echo "$CRON_ENTRY") | crontab -

    success "✅ cron 登録完了"
    echo ""
    info "登録済み cron:"
    crontab -l 2>/dev/null | grep "backup" || echo "  (なし)"
    echo ""
}

# ================================================================
# メイン
# ================================================================

case "$CMD" in
    start)    cmd_start ;;
    stop)     cmd_stop ;;
    restart)  cmd_restart ;;
    status)   cmd_status ;;
    logs)     cmd_logs "$@" ;;
    migrate)  cmd_migrate ;;
    reset-db) cmd_reset_db ;;
    psql)     cmd_psql ;;
    dump)     cmd_dump "$@" ;;
    restore)  cmd_restore "$@" ;;
    backup)   cmd_backup ;;
    setup-backup-cron) cmd_setup_backup_cron ;;
    dbshell)  cmd_dbshell "$@" ;;
    *)
        error "❌ 不明なコマンド: $CMD"
        usage
        ;;
esac
