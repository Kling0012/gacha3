# pon（アプリ本体）

pon.klinglab.app を新しい本番にするための入れ物。irgatya（`gacha3-prod`）とは入れ物・網・ボリューム・DB を全部分ける。
DB は空から始める（irgatya のデータは持ってこない）。

| 入れ物 | 役目 |
|---|---|
| `gacha3-ponapp-db` | Postgres 15（ボリューム `gacha3-ponapp_postgres_data`） |
| `gacha3-ponapp-redis` | 回数制限など |
| `gacha3-ponapp-backend` | FastAPI（ボリューム `gacha3-ponapp_backend_uploads`） |
| `gacha3-ponapp-frontend` | nginx。`127.0.0.1:18797` で待つ（網 `gacha3-ponapp-net` 192.168.128.0/24 の .10） |
| `gacha3-ponapp-discord-bot` | `--profile discord` のときだけ。Discord の鍵が入るまで起こさない |

## 起こす

```
deploy/pon-app/up.sh     # 初回は make-env.sh が env/ を作る（DB のパスワードと SECRET_KEY を新しく生成、600）
```

`env/` は git の外。消すと SECRET_KEY が変わって全員ログインし直しになる。メールは `SMTP_ENABLED=false`（送らない）。
登録は `OPEN_REGISTRATION=true`（招待なしで作れる）。

## 接続元の IP

トンネル（cloudflared）を通った要求の本当の接続元は `CF-Connecting-IP`。`nginx.conf` は `X-Forwarded-For` をそれ 1 つに置き換え、
backend は `TRUSTED_PROXY_IPS=192.168.128.10`（この nginx）からの要求だけ `X-Forwarded-For` を信じる。

## まだやっていない事（公開の切り替え）

- トンネル pon（`~/.cloudflared-pon/config.yml`）の向け先は今 `127.0.0.1:18796`（ホームとガイドだけの `gacha3-pon-site`）。
  切り替えは、向け先を `127.0.0.1:18797` に変えてトンネルを起こし直す（`gacha3-pon-site` はその後に止める）。
- Discord: 鍵を画面（サイトの設定）か `env/backend.env` に入れ、Developer Portal の Redirect に `https://pon.klinglab.app/discord/callback` を足して `--profile discord up -d`。
- メール: SMTP の値を `env/backend.env` に入れて `SMTP_ENABLED=true`。
- 控え: `scripts/backup.sh` はまだ irgatya の入れ物名を見る。pon の分を足す。
