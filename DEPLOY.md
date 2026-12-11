# ガチャツール3.0 — サーバーデプロイ手順

**構成:** Ubuntu サーバー + Docker Compose + Caddy (HTTPS) + FRP (トンネル)  
**ドメイン:** `irgatya.klinglab.site`

---

## 目次

1. [サーバー前提条件](#1-サーバー前提条件)
2. [初回セットアップ](#2-初回セットアップ)
3. [環境変数の設定](#3-環境変数の設定)
4. [Caddy のセットアップ](#4-caddy-のセットアップ)
5. [FRP のセットアップ（任意）](#5-frp-のセットアップ任意)
6. [アプリケーションの起動](#6-アプリケーションの起動)
7. [初期管理者ユーザーの作成](#7-初期管理者ユーザーの作成)
8. [動作確認](#8-動作確認)
9. [更新手順](#9-更新手順)
10. [バックアップ](#10-バックアップ)
11. [トラブルシューティング](#11-トラブルシューティング)

---

## 1. サーバー前提条件

### 必要なソフトウェア

```bash
# Docker Engine
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# ログアウト→再ログインして反映

# Docker Compose v2 の確認
docker compose version
# → Docker Compose version v2.x.x

# Git
sudo apt install -y git
```

### ポート開放（ファイアウォール）

```bash
# UFW を使う場合
sudo ufw allow 80/tcp    # HTTP (Caddy が HTTPS にリダイレクト)
sudo ufw allow 443/tcp   # HTTPS
sudo ufw allow 443/udp   # HTTPS/3 (HTTP3)
sudo ufw enable
```

> **注意:** DB (5432)、Redis (6379)、バックエンド (8000) は外部に開放しないこと。

---

## 2. 初回セットアップ

```bash
# リポジトリをクローン
git clone <リポジトリURL> /opt/gacha3
cd /opt/gacha3

# ディレクトリ構造の確認
ls -la
```

---

## 3. 環境変数の設定

### 3-1. シークレットキーの生成

```bash
# JWT SECRET_KEY 生成
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
# → 例: xK9mP2vL8nQ4rT7wY1uA3sD6fH0jB5cE (これをコピーしておく)

# DB パスワード生成
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
# → 例: mN3pQ7rS1tU5vW9xY2zA4bC6dE (これをコピーしておく)

# 管理者パスワード生成
python3 -c "import secrets; print(secrets.token_urlsafe(16))"
```

### 3-2. ルート環境変数ファイル（Docker Compose 用）

```bash
cp .env.prod.example .env.prod
nano .env.prod
```

```env
# .env.prod
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<上で生成したDBパスワード>
POSTGRES_DB=gacha3
```

### 3-3. バックエンド環境変数ファイル

```bash
cp backend/.env.prod.example backend/.env
nano backend/.env
```

設定が必要な項目：

| 項目 | 値 | 説明 |
|------|-----|------|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:<DBパスワード>@db:5432/gacha3` | `.env.prod` の `POSTGRES_PASSWORD` と一致させる |
| `SECRET_KEY` | `<生成したキー>` | JWT 署名用。絶対に漏らさない |
| `CORS_ORIGINS` | `["https://irgatya.klinglab.site"]` | 本番ドメインのみ |
| `SMTP_*` | メールサーバー情報 | 招待メール送信に使用 |
| `TRUSTED_PROXY_IPS` | `172.16.0.0/12,127.0.0.1,::1` | Docker 内部ネットワーク + localhost |

> メール（2026-11-22）: さくらのメールは `SMTP_HOST=klinglab.sakura.ne.jp`・`SMTP_PORT=465`・`SMTP_SKIP_SSL_VERIFY=false` にする（`mail.klinglab.site` は証明書が *.sakura.ne.jp で名前が合わず、今の本番は検証を切っている）。`SMTP_ALLOW_TO` は本番では空のまま（Dev だけ、許可した宛先以外を `SMTP_FALLBACK_HOST`＝mailpit へ回す）。

```bash
# 設定確認（パスワードが入っているか）
grep -E "SECRET_KEY|POSTGRES_PASSWORD" backend/.env
```

### 3-4. パーミッション設定

```bash
# 環境変数ファイルは所有者のみ読み取り可能に
chmod 600 .env.prod backend/.env
```

---

## 4. Caddy のセットアップ

Caddy はホスト上で直接動かします（Docker 外）。

### 4-1. Caddy のインストール

```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

### 4-2. Caddyfile の配置

```bash
# プロジェクトの Caddyfile をシステムに配置
sudo cp caddy/Caddyfile /etc/caddy/Caddyfile

# ログディレクトリ作成
sudo mkdir -p /var/log/caddy
sudo chown caddy:caddy /var/log/caddy
```

`caddy/Caddyfile` の内容確認：

```caddyfile
irgatya.klinglab.site {
    # /api と /c はバックエンドが完全な CSP を付けるため、ここでは上書きしない。
    # HTML と静的ファイルにだけ枠対策を付ける。
    @backend path /api /api/* /c /c/*
    handle @backend {
        reverse_proxy localhost:7083 {
            header_up X-Real-IP {remote_host}
            header_up X-Forwarded-For {remote_host}
            header_up X-Forwarded-Proto {scheme}
        }
    }

    handle {
        header {
            X-Frame-Options DENY
            Content-Security-Policy "frame-ancestors 'none'"
            X-Content-Type-Options nosniff
            Referrer-Policy strict-origin-when-cross-origin
        }
        reverse_proxy localhost:7083 {
            header_up X-Real-IP {remote_host}
            header_up X-Forwarded-For {remote_host}
            header_up X-Forwarded-Proto {scheme}
        }
    }

    request_body {
        max_size 110MB
    }

    log {
        output file /var/log/caddy/access.log {
            roll_size 10MB
            roll_keep 5
        }
    }
}
```

> **注意:** Caddy は Docker ネットワーク外にいるため、`frontend:80` ではなく `localhost:7083` を指定します。

### 4-3. Caddy の起動

```bash
# 設定ファイルの構文チェック
sudo caddy validate --config /etc/caddy/Caddyfile

# Caddy を起動・有効化
sudo systemctl enable --now caddy
sudo systemctl status caddy
```

---

## 5. FRP のセットアップ（任意）

FRP はサーバーが NAT 内にある場合のトンネリングに使用します。  
VPS など直接インターネットに繋がっている場合は不要です。

```bash
# FRP クライアント設定
nano frp/frpc.toml
```

```toml
# frp/frpc.toml
serverAddr = "<FRPサーバーのIP>"
serverPort = 7000

[[proxies]]
name = "gacha3-http"
type = "tcp"
localIP = "127.0.0.1"
localPort = 80
remotePort = 80

[[proxies]]
name = "gacha3-https"
type = "tcp"
localIP = "127.0.0.1"
localPort = 443
remotePort = 443
```

```bash
# FRP をサービスとして登録
sudo cp frp/frpc /usr/local/bin/frpc
sudo chmod +x /usr/local/bin/frpc

sudo tee /etc/systemd/system/frpc.service > /dev/null <<EOF
[Unit]
Description=FRP Client
After=network.target

[Service]
Type=simple
ExecStart=/usr/local/bin/frpc -c /opt/gacha3/frp/frpc.toml
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable --now frpc
```

---

## 6. アプリケーションの起動

```bash
cd /opt/gacha3

# 本番環境を起動
./manage.sh prod start
```

スクリプトは以下を自動実行します：
1. Docker イメージのビルド
2. コンテナ起動（DB, Redis, Backend, Admin-Backend, Frontend）
3. DB 起動待ち
4. Alembic マイグレーション実行

### 手動で実行する場合

```bash
# ビルド
docker compose -f docker-compose.prod.yml build

# 起動
docker compose -f docker-compose.prod.yml up -d

# DB 起動確認
docker compose -f docker-compose.prod.yml exec db pg_isready -U postgres

# マイグレーション
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
```

### コンテナ状態確認

```bash
docker compose -f docker-compose.prod.yml ps
```

期待される出力：

```
NAME                   STATUS
gacha3-db              Up (healthy)
gacha3-redis           Up
gacha3-backend         Up
gacha3-frontend        Up
```

---

## 7. 初期管理者ユーザーの作成

アプリケーション起動後、最初のサイト管理者（super_admin）ユーザーを作成します。
サイト管理APIはsuper_adminのログインが必要なため、初回のみバックエンドコンテナ内の
サービス関数で直接作成します。

```bash
docker exec -it gacha3-backend python -c "
import asyncio
from app.database import async_session_maker
from app.services.auth import create_user

async def main():
    async with async_session_maker() as db:
        user = await create_user(
            db=db,
            email='your-email@example.com',
            password='your-strong-password',
            username='管理者',
        )
        user.site_role = 'super_admin'
        await db.commit()
        print('created super_admin:', user.email)

asyncio.run(main())
"
```

成功すると `created super_admin: your-email@example.com` と出力されます。
以降のユーザーは `/site-admin` のサイト管理画面（cookie認証）から作成してください。

---

## 8. 動作確認

```bash
# フロントエンド（Caddy 経由）
curl -I https://irgatya.klinglab.site
# → HTTP/2 200

# バックエンド ヘルスチェック（内部）
curl http://localhost:8000/api/health
# → {"status":"healthy","app":"ガチャボックス","version":"1.0.0"}
```

---

## 9. 更新手順

```bash
cd /opt/gacha3

# 最新コードを取得
git pull origin main

# コンテナを再ビルド・再起動
./manage.sh prod restart

# マイグレーションのみ実行（スキーマ変更がある場合）
./manage.sh prod migrate
```

---

## 10. バックアップ

### DB バックアップ

```bash
# バックアップ取得
docker compose -f docker-compose.prod.yml exec db \
  pg_dump -U postgres gacha3 | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# リストア
gunzip -c backup_YYYYMMDD_HHMMSS.sql.gz | \
  docker compose -f docker-compose.prod.yml exec -T db \
  psql -U postgres gacha3
```

### アップロードファイルのバックアップ

```bash
# Docker ボリュームをバックアップ
docker run --rm \
  -v gacha3_backend_uploads:/data \
  -v $(pwd):/backup \
  alpine tar czf /backup/uploads_$(date +%Y%m%d).tar.gz -C /data .
```

### 自動バックアップ（cron）

```bash
sudo crontab -e
```

```cron
# 毎日 3:00 に DB バックアップ（30日分保持）
0 3 * * * cd /opt/gacha3 && docker compose -f docker-compose.prod.yml exec -T db pg_dump -U postgres gacha3 | gzip > /opt/backups/gacha3_$(date +\%Y\%m\%d).sql.gz && find /opt/backups -name "gacha3_*.sql.gz" -mtime +30 -delete
```

---

## 11. トラブルシューティング

### ログ確認

```bash
# 対話形式でサービスを選択してログ表示
./manage.sh prod logs

# 特定コンテナのログを直接表示
./manage.sh prod logs backend
./manage.sh prod logs db

# Caddy のログ
sudo journalctl -u caddy -f
sudo tail -f /var/log/caddy/access.log
```

### よくある問題

**DB 接続エラー**
```bash
# DATABASE_URL の POSTGRES_PASSWORD が .env.prod と一致しているか確認
grep POSTGRES_PASSWORD .env.prod
grep DATABASE_URL backend/.env
```

**マイグレーションエラー**
```bash
# 現在のマイグレーション状態確認
docker compose -f docker-compose.prod.yml exec backend alembic current

# マイグレーション履歴
docker compose -f docker-compose.prod.yml exec backend alembic history
```

**HTTPS が動かない**
```bash
# Caddy の証明書取得状況確認
sudo caddy list-certificates
sudo journalctl -u caddy --since "10 minutes ago"

# ポート 80/443 が開いているか確認
sudo ss -tlnp | grep -E '80|443'
```

**コンテナが起動しない**
```bash
# 詳細ログ確認
./manage.sh prod logs <コンテナ名>

# コンテナを削除して再作成
./manage.sh prod restart
```

### コンテナへの接続

```bash
# バックエンドコンテナに入る
docker compose -f docker-compose.prod.yml exec backend bash

# DB に接続
docker compose -f docker-compose.prod.yml exec db psql -U postgres -d gacha3

# Redis に接続
docker compose -f docker-compose.prod.yml exec redis redis-cli
```
