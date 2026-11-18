# ガチャボックス フロントエンドのデモ

P0 仕様（`docs/spec-p0.md`、ブランチ `spec/p0-20261118`）の画面を一通り触れるデモ。サーバー無しで動く。

```
npm install
npm run dev      # 開発
npm test         # pt 換算（仕様の試験の値の表）・抽選・天井・X 用の文の試験
npm run build    # dist/ に静的なファイル
```

## 画面（配信者 3・リスナー 1）

| パス | 画面 |
|---|---|
| `/#/` | 入口（登録なしで試す・はじめる・ログイン） |
| `/#/local` | ガチャ一覧（雛形から作る・書き出し・読み込み） |
| `/#/local/g/:id` | ガチャの中身（景品・確率・1 回 pt。まとめ買い・配ポス・コンプ・天井・引き方は畳む） |
| `/#/local/g/:id/run` | 回す（リスナー・pt か連数かコンプ・配ポス → 結果 → コピー） |
| `/#/dl/:token` | 受け取り（`/#/dl/demo` は見本 30 件。広告の置き場は 12 件ごと・末尾・待ち・空、同時 1 枠まで） |
| `/#/me` | 自分の景品（ログインした視聴者がリンクを足す） |
| `/#/signup`・`/#/login` | 登録・ログイン（登録後に端末のガチャを取り込む） |

## 作り

- `src/domain/` — ローカルの形 v1 の型、`convertPtToRolls`（3 章）、抽選・天井 4 形（3.1）、X 用の文（4 章）。Vue に依存しない。
- `src/store/` — 保存は IndexedDB `gacha3-local`／`workspace`／`"default"`、使えなければ localStorage `gacha3-local:v1`、どちらも無理ならメモリ（2 章）。
- `src/api/` — サーバーの口。`types.ts` の `Api` を `mock.ts`（localStorage の中の偽サーバー）が実装している。本物にするときは同じ `Api` を fetch で書き、`index.ts` の 1 行を差し替える。
- ルーターはハッシュ（静的なファイルで配るため）。本物では `createWebHistory` に替える（パスは同じ）。
- 既存の `frontend/`（Vue 3 + Vite）と同じ系統なので、画面ごとに移せる。
