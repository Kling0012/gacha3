# pon.klinglab.app

ガチャボックスのホーム（/）とガイド（/guide）だけを出す静的な版。アプリ・API・DB は無い。

- 組み方: `cd frontend && npm run build:pon` → `frontend/dist-pon`
- 置き方: `deploy/pon/deploy.sh`（入れ物 gacha3-pon-site、127.0.0.1:18796 だけで待つ）
- 公開: Cloudflare のトンネル pon を、入れ物 gacha3-pon-tunnel（cloudflared）で `http://127.0.0.1:18796` へ向ける。資格ファイルは木の外。
