# 起動スクリプト使用ガイド

## 概要

ガチャツール3.0の管理は `manage.sh` 一本で行います。
開発環境と本番環境を同一サーバーで同時運用することを想定した設計です。

```bash
./manage.sh <env> <command> [options]
```

| 引数 | 値 | 説明 |
|------|----|------|
| `env` | `dev` / `prod` | 対象環境 |
| `command` | 下記参照 | 実行する操作 |

---

## コマンド一覧

| コマンド | 説明 |
|---------|------|
| `start` | ビルド → 起動 → DB待機 → マイグレーション → ヘルスチェック |
| `stop` | コンテナ停止 |
| `restart` | 停止してから起動 |
| `status` | コンテナ状態・ヘルスチェック・ディスク使用量を表示 |
| `logs [service]` | ログ表示（service 省略時は対話選択） |
| `migrate` | マイグレーションのみ実行 |
| `reset-db` | DB完全リセット（**dev のみ**） |

---

## 使用例

### 開発環境

```bash
# 起動
./manage.sh dev start

# 状態確認
./manage.sh dev status

# バックエンドのログを見る
./manage.sh dev logs backend

# マイグレーションのみ実行
./manage.sh dev migrate

# DBをリセット（全データ削除）
./manage.sh dev reset-db

# 停止
./manage.sh dev stop
```

### 本番環境

```bash
# 起動
./manage.sh prod start

# 状態確認（HTTPS チェックも含む）
./manage.sh prod status

# ログ確認
./manage.sh prod logs

# アップデート後のマイグレーション
./manage.sh prod migrate

# 停止
./manage.sh prod stop

# 再起動
./manage.sh prod restart
```

---

## 環境ファイル

| 環境 | 使用する Compose ファイル | 使用する ENV ファイル |
|------|--------------------------|----------------------|
| `dev` | `docker-compose.yml` | `backend/.env.dev` |
| `prod` | `docker-compose.prod.yml` | `backend/.env` |

---

## ポート構成

### 開発環境

| ポート | 用途 |
|--------|------|
| `5173` | フロントエンド (Vite dev server) |
| `8000` | メインAPI |
| `8001` | 管理者API |

### 本番環境

| ポート | バインド | 用途 |
|--------|----------|------|
| `7083` | `127.0.0.1` | フロントエンド Nginx ← Caddy 転送先 |
| `8001` | `127.0.0.1` | 管理者API（ローカルのみ） |
| DB・バックエンド・Redis | 内部のみ | コンテナ間通信 |

---

## インフラ構成（本番）

```
Internet
  └── VPS (ジャンプ台)
        └── FRP サーバー (frps)
              └── [トンネル]
                    └── Ubuntu サーバー
                          ├── FRP クライアント (frpc)  ← VPS と接続
                          ├── Caddy (リバースプロキシ)  ← HTTPS 終端
                          │     └── → localhost:7083
                          └── Docker Compose (prod)
                                ├── frontend (Nginx)  :7083  ← Caddy 転送先
                                │     └── /api, /dl → backend:8000 (内部)
                                ├── backend (FastAPI)  内部のみ
                                ├── admin-backend      localhost:8001 のみ
                                ├── redis              内部のみ
                                └── db (PostgreSQL)    内部のみ
```

---

## 開発・本番同時運用時の注意

- `dev` と `prod` はコンテナ名・ネットワークが分離されているため、同時起動可能
- ポートが重複しないよう設計済み（dev: 5173/8000/8001、prod: 7083/8001）
  - **注意**: 管理者API (8001) は dev/prod で共有。同時起動時はどちらか一方のみ
- `reset-db` は `dev` 環境のみ実行可能（本番誤操作防止）
- `prod` 操作前に必ず `./manage.sh prod status` で状態を確認すること
