#!/usr/bin/env bash
# pon 用の env/（.env と backend.env）を新しく作る。DB のパスワードと SECRET_KEY はここで新しく生成し、画面に出さない。
# irgatya の設定は読まない（pon は空の DB から始める）。既に env/ があれば何もしない（上書きすると全員ログインし直しになる）。
# メールは送らない（SMTP_ENABLED=false、決まったら backend.env に足す）。Discord の鍵も入れない。
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
url=${PON_URL:-https://pon.klinglab.app}
if [ -e "$here/env/backend.env" ]; then echo "env/ はもうある。作り直すなら手で消してから"; exit 0; fi
umask 077; mkdir -p "$here/env"
rnd() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
pw=$(rnd 32)
printf 'POSTGRES_USER=postgres\nPOSTGRES_PASSWORD=%s\nPOSTGRES_DB=gacha3\n' "$pw" > "$here/env/.env"
cat > "$here/env/backend.env" <<EOT
APP_NAME=ガチャボックス
DEBUG=false
ENVIRONMENT=production
DATABASE_URL=postgresql+asyncpg://postgres:${pw}@db:5432/gacha3
SECRET_KEY=$(rnd 48)
ALGORITHM=HS256
MAX_LOGIN_ATTEMPTS=5
LOCKOUT_DURATION_MINUTES=30
LOGIN_RATE_LIMIT_PER_MINUTE=10
DOWNLOAD_RATE_LIMIT_PER_MINUTE=20
OPEN_REGISTRATION=${OPEN_REGISTRATION:-true}
UPLOAD_DIR=uploads
MAX_FILE_SIZE=104857600
FRONTEND_URL=${url}
CORS_ORIGINS=["${url}"]
SMTP_ENABLED=false
EOT
chmod 600 "$here/env/.env" "$here/env/backend.env"
echo "env/ を作った: $(grep -c . "$here/env/backend.env") 行（値は出さない）"
