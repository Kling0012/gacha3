# pon（アプリ本体）

https://pon.klinglab.app のガチャボックス本番。khome の `~/work/gacha3-ponapp`（master を detached で置く）で動く。
irgatya（`gacha3-prod`、irgatya.klinglab.site）とは入れ物・網・ボリューム・DB・利用者を全部分ける。

| 入れ物 | 役目 |
|---|---|
| `gacha3-ponapp-db` | Postgres 15（ボリューム `gacha3-ponapp_postgres_data`、`max_connections=200`） |
| `gacha3-ponapp-redis` | 回数制限・Discord の状態（保存しない） |
| `gacha3-ponapp-backend` | FastAPI（ボリューム `gacha3-ponapp_backend_uploads`）。4 worker × 接続の枠 20＋20 |
| `gacha3-ponapp-frontend` | nginx。`127.0.0.1:18797` で待つ（網 `gacha3-ponapp-net` 192.168.128.0/24 の .10） |
| `gacha3-ponapp-discord-bot` | Discord の Bot。鍵が無い間は待つだけで、入れると繋ぐ |
| `gacha3-pon-tunnel` | Cloudflare のトンネル pon（`~/.cloudflared-pon/config.yml`、向け先 `127.0.0.1:18797`）。この compose の外 |

全部 `restart: unless-stopped` で、khome を起こし直すと docker と一緒に上がる。db・redis・backend・frontend はヘルスチェック付き。

## 入れ替え

```
deploy/pon-app/up.sh     # 組み直し → migration を head まで → 起こして healthy を待つ。何度流してもよい
```

kclab からは `/srv/hot/wang/pon-refresh.sh`（origin/master を bundle で渡して up.sh）。khome は GitHub に出られない。

## 設定（env/）

`env/` は git の外（600）。初回は `make-env.sh` が作る（DB のパスワードと SECRET_KEY を新しく生成）。
消すと SECRET_KEY が変わって全員ログインし直しになり、画面から入れた Discord の鍵も読めなくなる。

- 登録: `OPEN_REGISTRATION=true`（招待なしで作れる）。同じ IP から 1 分に 5 回まで（`REGISTER_RATE_LIMIT_PER_MINUTE`）。
- メール: `SMTP_ENABLED=true`、`klinglab.sakura.ne.jp:465`（SMTPS、証明書を確かめる）。差出人と口座は irgatya と同じ。
  パスワード再設定の認証コードと、招待のリンク（`FRONTEND_URL` = https://pon.klinglab.app）を送る。
- 接続の枠: worker 数 × (`DB_POOL_SIZE` + `DB_MAX_OVERFLOW`) ≤ `POSTGRES_MAX_CONNECTIONS` − 10。超えると backend が起動時に警告する。

## ログイン（2026-11-25 から）

`env/backend.env` に次を入れてある。有料プラン（`BILLING_ENABLED`）は入れていないので、課金・プラン・デザイン・テーマ・
メール確認・招待コード・チケットの口は 404 のまま（`/api/features` の `billing` が false）。

- パスキー: `WEBAUTHN_RP_ID=klinglab.app`、`WEBAUTHN_ORIGINS=https://pon.klinglab.app`。セキュリティのページ（/security）で追加する。
- 外部ログイン: `OAUTH_REDIRECT_BASE=https://pon.klinglab.app`。Discord は Bot と同じアプリの鍵（サイト管理の Discord に入れた値）を使い、
  `DISCORD_LOGIN_ENABLED=true` で出る。Developer Portal の OAuth2 の Redirect に
  `https://pon.klinglab.app/api/auth/oauth/discord/callback` が要る（Bot 用の `/discord/callback` とは別）。
- Google・X は `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`・`X_CLIENT_ID`/`X_CLIENT_SECRET` がそろうまで出ない。
  Redirect は同じ形（`/api/auth/oauth/google/callback`・`/api/auth/oauth/x/callback`）。

入れ替えたら `/api/features` で `passkey`・`oauth` の値を見る。外すときは該当の行を消して `up.sh`。

## サイト管理者

サイト管理（ユーザー・招待・Discord の鍵）は `site_role=super_admin` のアカウントだけが開ける。登録した人は全員 `normal`。

1. https://pon.klinglab.app/signup で自分のアカウントを作る（パスワードは自分で決める）。
2. khome で `~/work/gacha3-ponapp/deploy/pon-app/make-admin.sh <登録したメールアドレス>`。
3. ログインし直すと「サイト管理」が開ける（/admin）。

外すときは `make-admin.sh --revoke <メールアドレス>`、今の管理者は `make-admin.sh --list`。
2 人目からは、サイト管理の招待で「サイト管理者」として招待してもよい。

## Discord

1. Developer Portal でアプリと Bot を作り、OAuth2 の Redirect に `https://pon.klinglab.app/discord/callback` を足す。
2. サイト管理 → Discord（/admin/discord）に Bot トークン・Client ID・Client Secret を入れる（`env/backend.env` の `DISCORD_*` でもよい）。
3. `gacha3-ponapp-discord-bot` はいつも起きていて、鍵が入ると数十秒で繋ぐ。起こし直しは要らない。

鍵が無い間、配信者の Discord のページは「準備中です」と出る。

## 控えと戻し方

毎日 03:30（khome の kuf の crontab）に `backup.sh` が DB（`pg_dump --format=custom`）と uploads（tar.gz）を
`~/backups/pon/pon_{db,uploads}_<日時>` に取る。手元は 7 日、cont2 の `/srv/backups/gacha3/data/pon/`（gachabk、消せない口）にも送り、
あちらは 30 日（cont2 の `/etc/cron.d/pon-backup-retention`）。記録は `~/backups/pon/backup.log`。irgatya の控え（`scripts/backup.sh`）とは別。

戻すとき（DB を控えの時点に戻す。今の中身は消える）:

```
DC="docker compose -p gacha3-ponapp -f deploy/pon-app/compose.yaml --env-file deploy/pon-app/env/.env"
$DC stop backend discord-bot
docker exec -i gacha3-ponapp-db pg_restore -U postgres -d gacha3 --clean --if-exists --no-owner < ~/backups/pon/pon_db_<日時>.dump
docker run --rm -i -v gacha3-ponapp_backend_uploads:/data alpine sh -c 'rm -rf /data/* && tar xz -C /data' < ~/backups/pon/pon_uploads_<日時>.tar.gz
$DC up -d --wait backend discord-bot
```

## 接続元の IP

トンネルを通った要求の本当の接続元は `CF-Connecting-IP`。`nginx/default.conf` は `X-Forwarded-For` をそれ 1 つに置き換え、
backend は `TRUSTED_PROXY_IPS=192.168.128.10`（この nginx）からの要求だけ `X-Forwarded-For` を信じる。
nginx は backend の名前を 10 秒ごとに引き直す（backend を作り直して IP が変わっても 502 にならない）。

## 戻す（トンネルを前の静的な版へ）

`~/.cloudflared-pon/config.yml` を `config.yml.bak-pre-ponapp-20261124` に戻して `docker restart gacha3-pon-tunnel`、
`docker update --restart unless-stopped gacha3-pon-site && docker start gacha3-pon-site`。
