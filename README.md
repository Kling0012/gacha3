# ガチャツール3.0 - File Distribution Gacha System

配信者向けファイル配布ガチャシステム

## 📚 ドキュメント

- [起動スクリプト使用ガイド](SCRIPTS.md) - システムの起動・停止・管理方法

## 🎯 概要

ガチャツール3.0は、配信者が視聴者にファイルをガチャ形式で配布するためのシステムです。
配信者はガチャを実行し、当選した視聴者には専用のダウンロードリンクが発行されます。

### 主な機能

- **プロジェクト管理**: 配信者がプロジェクトを作成・管理
- **対象者管理**: 視聴者を名前で登録、永続DLリンク発行
- **ファイル管理**: 配布するファイルをアップロード
- **ガチャシステム**:
  - **反復型**: 同じ景品が何度も当たる可能性あり
  - **引切型**: 各対象者は同じ景品を2回以上当てられない
  - 景品ごとに比重を設定可能
  - ハズレ枠の設定が可能
  - ガチャセットのコピー・編集が可能
- **ダウンロード機能**:
  - 対象者専用DLリンク（ログイン不要）
  - 当選ファイルをまとめてZIPダウンロード
  - DLリンクのローテーション機能

### サイト管理者機能

- **独立した管理者API**: 別ポート（8001）で動作し、外部アクセスを完全に遮断
- **Basic認証**: 管理者専用のユーザー名/パスワードで保護
- **ユーザー管理**: プロジェクト管理者（配信者）の作成・管理
- **統計情報**: ユーザー数、アクティブユーザー数、管理者数、プロジェクト数の確認
- **権限管理**: ユーザーのロール変更（通常ユーザー ⇔ サイト管理者）
- **アカウント制御**: ユーザーの有効化・無効化
- **セキュリティ**: 一般ユーザーの新規登録は無効化されています（管理者による作成のみ）

**管理者API接続情報**:
- URL: `http://localhost:8001` （localhostのみバインド、外部アクセス不可）
- 認証方式: HTTP Basic認証
- ユーザー名: `admin` （環境変数 `ADMIN_USERNAME` で変更可能）
- パスワード: `admin123` （環境変数 `ADMIN_PASSWORD` で変更可能）
- ⚠️ 本番環境では必ず変更してください

**セキュリティ機能**:
- ポート8001は127.0.0.1（localhost）のみにバインド
- 外部ネットワークからの直接アクセスは不可能
- フロントエンドからのアクセスのみ許可（CORS設定）
- Basic認証による二重保護

## 🔄 使い方の流れ

### プロジェクト管理者（配信者）の場合

1. **ログイン** → サイト管理者から発行されたアカウントでログイン
2. **プロジェクト作成** → 配布用プロジェクトを作成
3. **対象者を追加** → 視聴者を名前で登録、DLリンクを発行
4. **ファイルをアップロード** → 配布するファイルを登録
5. **ガチャセットを作成** → 景品と確率を設定（引切型/反復型）
6. **ガチャを実行** → 対象者を指定してガチャを回す
7. **DLリンクを共有** → 対象者に `/dl/{token}` を送信

### サイト管理者の場合

1. **ログイン** → 管理者アカウントでログイン
2. **サイト管理画面にアクセス** → ヘッダーの「サイト管理」リンクから
3. **ユーザー管理** → プロジェクト管理者の作成・権限変更・有効化/無効化
4. **統計確認** → システム全体の使用状況を確認

## 🏗️ 技術スタック

### バックエンド
- Python 3.12
- FastAPI
- SQLAlchemy (async)
- PostgreSQL
- Alembic (migrations)

### フロントエンド
- Vue.js 3
- Vite
- TypeScript
- Tailwind CSS
- Pinia

## 🚀 クイックスタート

### Docker Composeを使用する場合（推奨）

#### 起動スクリプトを使用

```bash
# 起動（初回はビルド＆マイグレーション自動実行）
./start.sh

# 停止
./stop.sh

# 再起動
./restart.sh

# 状態確認
./status.sh

# ログ表示
./logs.sh [service名]

# データベースリセット（全データ削除）
./reset-db.sh
```

#### 手動でDocker Composeを使用

```bash
# コンテナを起動
docker-compose up -d

# データベースマイグレーション
docker-compose exec backend alembic upgrade head

# サービス確認
docker-compose ps

# ログ確認
docker-compose logs -f [service名]

# 停止
docker-compose down

# データも削除して停止
docker-compose down -v
```

**ポート構成**:
- `5173`: フロントエンド（Vue.js）
- `8000`: メインバックエンドAPI（FastAPI）
- `127.0.0.1:8001`: 管理者専用API（外部アクセス不可）
- `5432`: PostgreSQL データベース

**アクセス先**:
- フロントエンド: http://localhost:5173
- メインAPI: http://localhost:8000/api/docs
- 管理者API: http://localhost:8001/docs （Basic認証: admin/admin123）

### 手動でセットアップする場合

#### バックエンド

```bash
cd backend

# 仮想環境を作成
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
.\venv\Scripts\activate  # Windows

# 依存関係をインストール
pip install -r requirements.txt

# 環境変数を設定
cp .env.example .env
# .envを編集してデータベース接続情報を設定

# データベースマイグレーション
alembic upgrade head

# サーバーを起動
uvicorn app.main:app --reload
```

#### フロントエンド

```bash
cd frontend

# 依存関係をインストール
npm install

# 環境変数を設定
cp .env.example .env

# 開発サーバーを起動
npm run dev
```

## 📁 プロジェクト構造

```
tukuru/
├── backend/
│   ├── app/
│   │   ├── models/        # SQLAlchemyモデル
│   │   │   ├── user.py    # ユーザー（配信者のみ）
│   │   │   ├── project.py # プロジェクト
│   │   │   ├── target.py  # 対象者（視聴者）
│   │   │   ├── file.py    # アップロードファイル
│   │   │   ├── gacha.py   # ガチャセット・賞品・実行記録
│   │   │   └── distribution.py # 配布管理
│   │   ├── schemas/       # Pydanticスキーマ
│   │   ├── routers/       # APIエンドポイント
│   │   ├── services/      # ビジネスロジック
│   │   └── utils/         # ユーティリティ
│   ├── alembic/           # データベースマイグレーション
│   └── uploads/           # アップロードファイル
├── frontend/
│   ├── src/
│   │   ├── views/         # Vueコンポーネント
│   │   │   ├── admin/     # 管理画面（ダッシュボード、ファイル、ガチャ、対象者）
│   │   │   ├── TargetDLView.vue  # 公開DLページ
│   │   │   └── ...
│   │   ├── components/    # 再利用可能コンポーネント
│   │   ├── router/        # Vue Router
│   │   ├── stores/        # Piniaストア
│   │   ├── api/           # APIクライアント
│   │   └── types/         # TypeScript型定義
│   └── package.json
└── docker-compose.yml
```

## 🗃️ データモデル

### User（ユーザー）
- 配信者として登録
- プロジェクトのオーナーとなる

### Project（プロジェクト）
- 配信者が作成
- ファイル、ガチャセット、対象者を管理

### Target（対象者）
- 視聴者を名前で管理
- 永続DLトークンを発行
- ソフトデリート（アーカイブ）対応

### GachaSet（ガチャセット）
- **draw_mode**: `exhaustible`(引切型) / `repeatable`(反復型)
- 賞品と確率を設定
- コピー機能（別のdraw_modeを選択可能）

### Distribution（配布）
- 対象者ごとに当選ファイルを管理
- 複数ガチャセットの結果を統合

## 📡 API エンドポイント

### 認証
- `POST /api/auth/register` - ユーザー登録
- `POST /api/auth/login` - ログイン
- `GET /api/auth/me` - 現在のユーザー情報

### プロジェクト
- `GET /api/projects` - プロジェクト一覧
- `POST /api/projects` - プロジェクト作成
- `GET /api/projects/{id}` - プロジェクト詳細
- `PATCH /api/projects/{id}` - プロジェクト更新
- `POST /api/projects/{id}/archive` - プロジェクトアーカイブ

### 対象者（要認証・オーナーのみ）
- `GET /api/projects/{id}/targets` - 対象者一覧
- `POST /api/projects/{id}/targets` - 対象者追加
- `PATCH /api/projects/{id}/targets/{targetId}` - 対象者名変更
- `DELETE /api/projects/{id}/targets/{targetId}` - 対象者アーカイブ
- `POST /api/projects/{id}/targets/{targetId}/rotate-token` - DLトークンローテーション

### ファイル（要認証・オーナーのみ）
- `POST /api/projects/{id}/files/upload` - ファイルアップロード
- `GET /api/projects/{id}/files` - ファイル一覧
- `DELETE /api/projects/{id}/files/{fileId}` - ファイル削除

### ガチャ（要認証・オーナーのみ）
- `GET /api/projects/{id}/gacha-sets` - ガチャセット一覧
- `POST /api/projects/{id}/gacha-sets` - ガチャセット作成
- `PATCH /api/projects/{id}/gacha-sets/{setId}` - ガチャセット更新
- `POST /api/projects/{id}/gacha-sets/{setId}/copy` - ガチャセットコピー
- `POST /api/projects/{id}/gacha-sets/{setId}/activate` - ガチャセット有効化
- `POST /api/projects/{id}/gacha-sets/{setId}/prizes` - 賞品追加
- `DELETE /api/projects/{id}/gacha-sets/{setId}/prizes/{prizeId}` - 賞品削除
- `POST /api/projects/{id}/gacha-sets/{setId}/roll` - ガチャ実行

### ダウンロード（公開・認証不要）
- `GET /api/dl/{dlToken}` - 対象者のDLページ情報
- `GET /api/download/{dlToken}` - ZIP ダウンロード

## 🎰 ガチャの抽選モード

### 反復型（repeatable）
- 毎回独立した抽選
- 同じ景品が何度も当たる可能性あり

### 引切型（exhaustible）
- 各対象者ごとに当選履歴を管理
- 一度当たった景品は同じ対象者には再度当たらない
- 全景品を引き切るとハズレのみになる

## 📝 ライセンス

MIT
