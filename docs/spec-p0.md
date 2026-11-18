# ガチャボックス P0 仕様

製品名は「ガチャボックス」（リポジトリ名は gacha3 のまま）。画面と文書の名前はガチャボックスに揃える。

2026-11-18 決定（利用者 13:18・13:23・13:24 JST）。競合 shimmy3 の分析（tailnet の分析ページ、`/srv/hot/wang/gacha3-analysis/`）を元にする。

- P0: 入口を開く／ログイン無しのローカルモード／IRIAM の pt 制／受け取りリンクへの誘導
- 作り分け: バックエンドは issue にして AX のループで作る。フロントエンドは司令塔が直接作る（issue にしない）。
- 確かめる場所は Dev（khome の gacha3-dev-app）だけ。本番には Dev で動いたのを確かめてから出す。

## 設計の原則

- **機能を足しても使いやすさを落とさない。** どの機能を足しても、配信者は 3 画面（ガチャ一覧・ガチャの中身・回す）、視聴者は 1 画面（受け取り）のまま。新しい設定は既定値で動き、使わない人には畳んで見せる。説明文で補わず、レイアウトで分かるようにする。
- 視聴者にログインを強制しない。受け取りリンクを開くだけで受け取れる。ログインは「自分の景品」をまとめたい人だけ。
- ローカルモード・アカウントの両方で、抽選と pt の決まりは同じ（同じ試験の値で確かめる）。

## 言葉

| 画面の言葉 | コードの名前 |
|---|---|
| ライバー（配信者） | `User` |
| リスナー（視聴者） | `Target`（配信者が管理する名前）。ログインした視聴者は `User` |
| ガチャ | `GachaSet` |
| 景品 | `GachaPrize`（中身は `File`） |
| 受け取りリンク | `Target.dl_token` → `/dl/<token>` |
| 1 回 pt・まとめ買い（バンドル）・配ポス特典・コンプ・天井 | `pt_per_roll`・`bundles`・`haipos_free_rolls`・`comp_pt`・`pity_count` |

画面では「対象者」「ガチャセット」「ウェイト」でなく、IRIAM の言葉（リスナー・ガチャ・pt・連）を使う。

---

## 1. 入口を開く

招待なしで誰でも始められるようにする。今の招待の登録（`/invite`）は残す。

### 画面の流れ

```
/ (トップ)
 ├─ 「登録なしで試す」 → /local（2 章）
 ├─ 「はじめる」       → /signup
 └─ 「ログイン」       → /login
/signup: メール・パスワード（8〜100 文字）・配信者名 → 登録 → 端末にローカルのガチャがあれば「取り込む？」→ /projects/:id
```

- 登録が閉じているとき（`GET /api/auth/registration` が `open: false`）は「はじめる」を出さず、「登録なしで試す」と「ログイン」だけにする。
- メールの確認は P0 では入れない（shimmy3 も無し）。迷惑な大量登録は回数制限で抑える。

### API（新規）

- `POST /api/auth/register` — 本文 `{email, password, username?}`。成功は 201 で、`/invite/register` と同じ `AuthResponse` と認証の cookie。`site_role` は必ず `normal`。容量は `DEFAULT_STORAGE_QUOTA_BYTES`。
  - メールが既にある → 400「このメールアドレスは既に使用されています」。パスワードの長さの決まりは `/invite/register` と同じ（400）。
  - 同じ IP から 1 分に `REGISTER_RATE_LIMIT_PER_MINUTE`（既定 5）回を超えたら 429。
  - 設定 `OPEN_REGISTRATION`（既定 `true`）が `false` なら 403。招待の登録はこの設定に関係なく通る。
- `GET /api/auth/registration` — 認証なし。`{"open": bool}`。

### 受け入れ条件

- 招待なしで登録 → そのままログイン済みになり、プロジェクトを作れる。
- 招待の登録・ログイン・パスワード再設定の既存の試験は変わらず通る。
- 登録で `super_admin` にはなれない（本文に入れても無視）。

---

## 2. ログイン無しのローカルモード

配信者がアカウント無しで「作って引く」まで試せる。保存はブラウザの中だけ（IndexedDB）。サーバーの DB には一切書かない。

- 受け取りリンク・ファイルのアップロード・ZIP は無し（配信者だけが使う形）。リレー（サーバーで一時的に配る）は後回し。
- 景品は名前とレアリティ（タグ）だけ。画像は P0 では持たない。
- 抽選はブラウザの中で行う。pt の換算は 3 章と同じ決まり（同じ試験の値で確かめる）。
- あとでアカウントを作ったら、ローカルのガチャを取り込める（取り込みの API）。

### 画面の流れ（配信者 3 画面）

```
/local            ガチャ一覧（作る・選ぶ）。雛形: 闇ガチャ 1回10pt／デジタル 300pt・11連3,000pt／リアグ 500pt
/local/g/:id      ガチャの中身（景品・確率・pt を 1 ページ。詳しい設定は畳む）
/local/g/:id/run  回す（リスナー名・pt か連数・配ポス・コンプ → 引く → 結果）
```

結果の下には「受け取りリンクを出すにはアカウントを作る（このガチャはそのまま引き継げます）」の 1 行を出す（4 章の誘導）。

### ブラウザの保存

- IndexedDB の DB `gacha3-local`、store `workspace`、key `"default"` に下の形の 1 個の JSON。履歴が増えても 1 個に収める（履歴は新しい 1,000 件まで）。
- IndexedDB が使えない（プライベートブラウズ等）ときは localStorage の `gacha3-local:v1` に同じ JSON。どちらも使えなければ「この端末では保存できません」と出し、メモリの中だけで動く。
- 「書き出し（JSON）」「読み込み」を一覧の画面に置く（端末の消去への備え）。

### ローカルの形 v1（取り込みの API もこの形を受け取る）

```json
{
  "format": "gacha3-local",
  "version": 1,
  "exported_at": "2026-11-18T13:00:00+09:00",
  "name": "配信者名や作業の名前（取り込み時のプロジェクト名）",
  "tags": [{"local_id": "t1", "name": "SSR", "color": "#f59e0b", "probability": 3.0, "sort_order": 3}],
  "gachas": [{
    "local_id": "g1",
    "name": "11月の闇ガチャ",
    "draw_mode": "repeatable",
    "probability_mode": "fixed",
    "pity_count": null,
    "pity_rules": [{"type": "per_draw", "n": 11, "quantity": 1, "reward": {"kind": "tag_at_least", "tag_local_id": "t1"}}],
    "pt": {"pt_per_roll": 10, "bundles": [{"pt": 100, "rolls": 11}], "comp_pt": null, "haipos_free_rolls": null},
    "prizes": [{"local_id": "p1", "name": "ボイス A", "tag_local_id": "t1", "weight": 1,
                "is_lose": false, "lose_message": null, "stock_quantity": null}]
  }],
  "listeners": [{"local_id": "l1", "name": "リスナーA"}],
  "draws": [{"local_id": "d1", "gacha_local_id": "g1", "listener_local_id": "l1", "kind": "pt",
             "pt_spent": 100, "haipos_rolls": 0, "at": "2026-11-18T13:05:00+09:00",
             "results": [{"prize_local_id": "p1", "is_pity": false}]}]
}
```

- `draw_mode`・`probability_mode` の値は サーバーの `DrawMode`・`ProbabilityMode` と同じ。
- `pity_rules` は 3.1 と同じ形で、`tag_id`・`prize_id` の代わりに `tag_local_id`・`prize_local_id` を使う。
- `draws`（履歴）は P0 の取り込みでは入れない（形は残す）。
- `tags` の `sort_order` は**大きいほど上のレアリティ**（サーバーの既定タグ N=0, R=1, SR=2, SSR=3, UR=4, LR=5 と同じ向き）。取り込みは値をそのまま `PrizeTag.sort_order` に入れ、並べ替えない。ローカルのタグは可変（足す・名前と色を変える・上下を入れ替える・消す）。
- ハズレはタグではなく景品の `is_lose` で表す。ローカルの「ハズレ」のタグは取り込みで送らない（`is_lose` の景品は `tag_id` 無し）。
- 旧い向き（SSR=0 が上）の書き出しファイルは、読み込むときにフロントが向きを直してから扱う（`demo/src/domain/tags.ts` の `normalizeTagOrder`）。
- 取り込みの確認の画面には「引いた記録は取り込まれません」を 1 行出す。

### API（新規）

- `POST /api/projects/import-local`（ログイン要）— 本文は上の v1。1 回で 1 つのプロジェクトを作り、タグ・ガチャ（pt 設定込み、状態は `draft`）・景品（ファイル無し）・リスナー（`Target`）を作る。応答 201 `{project_id, gacha_set_ids: {local_id: id}, target_ids: {local_id: id}}`。
  - `format`・`version` が違う、参照が切れている（`tag_local_id` が無い等）、件数の上限（ガチャ 50・景品 1 ガチャ 500・リスナー 2,000）を超える → 422 で、何も書かない（全部か無し）。

### 受け入れ条件

- アカウント無しでガチャを作って 10 連を引ける。そのあいだサーバーへの書き込みの通信が 0 件。
- 再読み込みしてもガチャと履歴が残る。
- アカウントを作って取り込むと、同じ景品・確率・pt のガチャが `draft` で出来ている。

---

## 3. IRIAM の pt 制

### ガチャの設定（`GachaSet` に足す）

| 項目 | 型 | 意味 |
|---|---|---|
| `pt_per_roll` | int ≥ 1 か null | 1 回の pt。null なら pt 制を使わない（回数指定だけ） |
| `bundles` | `[{pt, rolls}]`（JSON、最大 5 個） | まとめ買い。`pt` pt で `rolls` 連 |
| `comp_pt` | int ≥ 1 か null | コンプの pt（全部の当たりを 1 個ずつ確定） |
| `haipos_free_rolls` | int ≥ 1 か null | 配ポス特典の無料の回数 |

- バンドルの決まり: `rolls` ≥ 2、`pt` ≥ 1、`pt < rolls × pt_per_roll`（損になるまとめ買いは弾く）。`pt_per_roll` が null なのにバンドルがある → 422。
- 天井は 3.1 の「天井の決まり」で選べるようにする。既存の天井（`pity_enabled`・`pity_count`＝累計 n 回で残りの当たり全部）はそのまま残し、画面では選択肢の 1 つ「残り全部確定」として出す。

### pt → 連数の換算

`convert_pt_to_rolls(pt, pt_per_roll, bundles) -> (rolls, spent, leftover)`

- 1 回（`pt_per_roll` pt で 1 連）とバンドルを何回でも組み合わせ、**使う pt ≤ 持っている pt** の中で**連数が最大**の組み合わせを選ぶ。連数が同じなら**使う pt が少ない方**。
- 作り方の目安: 連数 r ごとの最小の pt を `cost[r] = min(cost[r-1] + pt_per_roll, cost[r-b] + b_pt)` で 0〜1,000 まで埋め、`cost[r] ≤ pt` の最大の r を取る（連数の上限は今の 1,000 回）。
- 1 連にも足りない → 422「pt が 1 回分に足りません」。1,000 連を超える → 422。

試験の値（サーバーの試験とフロントのローカルの換算の両方で使う）:

| pt_per_roll | bundles | pt | rolls | spent | leftover |
|---|---|---|---|---|---|
| 300 | 3000→11 | 300 | 1 | 300 | 0 |
| 300 | 3000→11 | 3000 | 11 | 3000 | 0 |
| 300 | 3000→11 | 3299 | 11 | 3000 | 299 |
| 300 | 3000→11 | 3300 | 12 | 3300 | 0 |
| 300 | 3000→11 | 6500 | 23 | 6300 | 200 |
| 300 | 3000→11, 5000→20 | 5000 | 20 | 5000 | 0 |
| 300 | 3000→11, 5000→20 | 8000 | 31 | 8000 | 0 |
| 10 | なし | 95 | 9 | 90 | 5 |
| 300 | 3000→11 | 299 | 422 | – | – |

### 回す（`POST .../roll`・`.../test-roll` の本文を広げる）

```json
{"target_id": 1, "count": 10}                 // 今までどおり（pt は 0 として記録）
{"target_id": 1, "pt": 3300}                  // pt 指定。換算して回す
{"target_id": 1, "pt": 3000, "haipos": true}  // + 配ポス特典の無料分
{"target_id": 1, "haipos": true}              // 配ポス特典だけ
{"target_id": 1, "comp": true}                // コンプ
```

- `count` と `pt` は同時に使えない。`comp` は他と同時に使えない。どれも無い → 422。
- `pt` は `pt_per_roll` が null のガチャでは 422。`comp` は `comp_pt` が null なら 422。`haipos` は `haipos_free_rolls` が null なら 422。
- 配ポス特典は **1 人のリスナーにつき 1 つのガチャで 1 回**。2 回目は 409「配ポス特典は使用済みです」。
- コンプ: 当たりの景品（`is_lose = false`）を 1 個ずつ出す。在庫切れの景品は出さず `stock_out_prize_names` に入れる。引切型なら、まだ出ていない物だけ。`comp_pt` を使った pt として記録する。
- 天井の数え方: 配ポス特典の無料分は天井の回数に**数える**。コンプで出た分（連数・pt とも）は**数えない**。既存の天井も新しい天井の決まりも同じ。

応答（`GachaRollResponse` に足す）:

| 項目 | 意味 |
|---|---|
| `draw_id` | 1 回の「引く」の記録の id（`test-roll` は null） |
| `pt_spent` | 使った pt（`count` 指定は 0、コンプは `comp_pt`） |
| `pt_leftover` | 換算で余った pt（`pt` 指定のときだけ、ほかは null） |
| `paid_rolls` / `haipos_rolls` | 有料の連数／配ポス特典の連数 |
| `dl_url` | そのリスナーの受け取りリンク（4 章。`test-roll` は null） |

### 3.1 天井の決まり（選べる形）

IRIAM のガチャ枠でよく使われる形（shimmy3 の「n 連以上で 1 回」「n 連毎（合計）」×「レアリティ以上／アイテム指定」、11 連の「SR 以上 1 枚確定」、累計 pt での景品交換）を、`GachaSet.pity_rules`（JSON、最大 5 個）で組み合わせる。

```json
{"type": "per_draw", "n": 11, "quantity": 1, "reward": {"kind": "tag_at_least", "tag_id": 3}}
```

| `type` | 名前（画面） | いつ | 出し方 |
|---|---|---|---|
| `per_draw` | 確定枠 | 1 回の引きの連数（有料＋配ポス）が n 以上 | 結果の中に条件を満たす物が `quantity` 個未満なら、足りない数だけ**最後の結果から置き換える** |
| `every_n` | n 連ごと | そのリスナーのそのガチャの累計の連数が n の倍数を越えるたび | `quantity` 個を**足す** |
| `total_count` | 回数天井 | 累計の連数が初めて n 以上になったとき（1 回だけ） | `quantity` 個を**足す** |
| `total_pt` | pt 天井 | 累計の pt が初めて n 以上になったとき（1 回だけ） | `quantity` 個を**足す** |

| `reward.kind` | 名前（画面） | 候補 |
|---|---|---|
| `tag_at_least` | ◯◯以上確定 | 当たりの景品で、タグの `sort_order` が指定のタグの `sort_order` **以上**（大きいほど上）の物。候補の中は普段の確率の比で選ぶ |
| `prize` | 景品指定 | `prize_id` の 1 つ |
| `choice` | 好きな物と交換 | 配信者があとで選ぶ（`per_draw` では使えない） |

- `quantity` は 1〜10。累計はコンプを除き、天井で足した結果も数えない。天井で出た結果は `is_pity = true`、`pity_rule_index` を付ける。
- 在庫切れ・引切型で出し切った景品は候補から外す。候補が 0 なら、その天井は**持ち越し**（`gacha_pity_grants` に `pending` で残し、次にそのリスナーが引いたとき最初に出す）。
- `choice` は `pending` で残り、`POST .../gacha-sets/{sid}/pity-grants/{gid}/choose {prize_id}` で配信者が景品を決める（決めた景品は受け取りに入る）。
- 検査: `n` ≥ 1、`tag_id`・`prize_id` がそのガチャ・プロジェクトの物、`total_pt` は `pt_per_roll` が null なら不可、`per_draw` で `choice` は不可 → どれも 422。
- 表 `gacha_pity_grants`: `id, gacha_set_id, target_id, rule_index, draw_id, status ('pending'|'granted'), prize_id, created_at`。

### 引いた記録（新しい表 `gacha_draws`）

`id, gacha_set_id, target_id, kind ('count'|'pt'|'comp'), pt_spent, paid_rolls, haipos_rolls, created_at`。`gacha_rolls` に `draw_id`（null 可、既存の行は null）を足す。`test-roll` は何も書かない。

- リスナーの一覧（`GET /api/projects/:id/targets`）の各行に `total_pt_spent`（そのプロジェクトで使った pt の合計）を足す。

### 受け入れ条件

- 上の試験の値の表が全部そのとおりになる（サーバー・ローカルの両方）。
- pt 指定で回すと、連数・使った pt・余りが応答と記録に残り、リスナーの合計 pt に足される。
- 配ポス特典の 2 回目は 409、コンプで出た分は天井に数えない。
- 天井の 4 つの形と 3 つの出し方が、表のとおりに出る（候補が無いときは持ち越し）。
- `count` 指定の既存の試験は変わらず通る。

---

## 4. 受け取りリンクへの誘導

配信中に「引く → リンクを渡す」までを 1 画面で済ませる。リスナーには「ここだけ見ればいい」1 画面を出す。

### 配信者の画面（回す画面の結果の下）

- 「受け取りリンクをコピー」（`dl_url`）と「X 用にコピー」（`{リスナー名}さん {ガチャ名} {連数}連 の結果: …` + リンク。140 字を超えたら景品名を「ほか n 件」に畳む）を 2 つ並べる。
- リスナーの一覧に「まだ開いていない」印（`receive_last_opened_at` が null か、最後に引いた時刻より前）を出す。リンクの送り忘れに気づける。

### リスナーの受け取りページ（`/dl/:token`）

- 上に配信者名とプロジェクト名、下に景品、いちばん下に「まとめて保存」。ログインの勧誘は置かない。足元に小さく「ガチャボックスで作られています」（配信者の入口へのリンク）。

### 視聴者の「自分の景品」（ログインは任意）

- 視聴者は受け取りリンクを開くだけで受け取れる（今までどおり、ログイン不要）。
- ログインした視聴者（アカウントは配信者と同じ `User`、`/signup` で作る）は、受け取りリンク（URL かトークン）を入れて「自分の景品」に足せる。足したリンクは一覧になり、配信者やプロジェクトが違っても 1 か所で見られる。受け取りページにも「自分の景品に追加」を小さく置く（ログイン済みのときだけ）。
- 表 `viewer_receive_links`: `id, user_id, target_id, dl_token, added_at`。(`user_id`, `target_id`) で一意。配信者がリンクを再発行して `Target.dl_token` が変わったら、古いトークンで足した行は `status: "rotated"`（中身は見せない）。
- この表が「引いたリスナー（`Target`）とログインした視聴者（`User`）の結び付け」になる。P1 の複数リンクの合併と Discord の直送は、この結び付けの上に作る。
- API:
  - `POST /api/me/receive-links` `{link}`（URL か トークン）→ 201 `{id, target_id, project_name, streamer_name, target_name}`。無効なトークン → 404。同じ物の 2 回目 → 200 で同じ行。
  - `GET /api/me/receive-links` → `[{id, project_name, streamer_name, target_name, file_count, dl_url, status ('ok'|'rotated'|'archived')}]`。`rotated`・`archived` の行は `dl_url` と `file_count` を null。
  - `DELETE /api/me/receive-links/{id}` → 204。他人の行は 404。

### API（変更）

- `GET /api/download/{dl_token}/info` に `project_name` と `streamer_name`（オーナーの `username`、無ければ null）を足す。無効化されたリンクの応答は今までどおり。
- 同じ `info` を開いたら、そのリスナーの `receive_last_opened_at` を今の時刻にする（新しい列）。リスナーの一覧の各行に `receive_last_opened_at` を出す。
- 回す応答の `dl_url`（3 章）。

### 受け入れ条件

- 回した直後の画面から、リンクのコピーまで 1 タップ。
- ログインした視聴者がリンクを足すと「自分の景品」に出る。配信者がリンクを再発行すると、その行は中身を見せない。
- リスナーがリンクを開くと、配信者のリスナーの一覧で「まだ開いていない」が消える。

---

## フロントエンドが使う API の一覧

**新規・変更**（issue で作る物。番号は下の「issue」の表）

| メソッド・パス | 使う画面 | 中身 |
|---|---|---|
| `GET /api/auth/registration` | `/`・`/signup` | `{open}`（#6） |
| `POST /api/auth/register` | `/signup` | `{email, password, username?}` → `AuthResponse`（#3・#4・#5） |
| `POST /api/projects/import-local` | `/signup` のあと・プロジェクト一覧 | ローカルの形 v1 → `{project_id, gacha_set_ids, target_ids}`（#31・#32） |
| `POST/PATCH /api/projects/{pid}/gacha-sets[/{sid}]` | ガチャの中身 | `pt_per_roll`・`bundles`・`comp_pt`・`haipos_free_rolls` を足す（#7・#8） |
| `GET /api/projects/{pid}/gacha-sets[/{sid}]` | ガチャ一覧・中身・回す | 同じ 4 項目を返す |
| `POST /api/projects/{pid}/gacha-sets/{sid}/roll` | 回す | `count`/`pt`/`haipos`/`comp` → `draw_id`・`pt_spent`・`pt_leftover`・`paid_rolls`・`haipos_rolls`・`dl_url`（#10・#11・#12・#13・#14・#15・#25） |
| `POST /api/projects/{pid}/gacha-sets/{sid}/test-roll` | 回す（試し） | roll と同じ本文、何も書かない（#16） |
| `GET /api/projects/{pid}/targets` | 回す（名前の候補）・リスナー一覧 | 各行に `total_pt_spent`・`receive_last_opened_at`（#17・#27） |
| `GET /api/download/{token}/info` | 受け取りページ | `project_name`・`streamer_name` を足す（#26・#27） |
| `PATCH /api/projects/{pid}/gacha-sets/{sid}`（`pity_rules`） | ガチャの中身（天井） | 3.1 の形（#18・#19・#20・#21・#22・#23） |
| `POST /api/projects/{pid}/gacha-sets/{sid}/pity-grants/{gid}/choose`、`GET …/pity-grants?status=pending` | 回す（交換の天井） | `{prize_id}`（#24） |
| `POST/GET /api/me/receive-links`、`DELETE /api/me/receive-links/{id}` | 自分の景品 | 4 章（#28・#29・#30） |

**今のまま使う物**

| メソッド・パス | 使う画面 |
|---|---|
| `POST /api/auth/login`・`/logout`・`/refresh`、`GET /api/auth/me` | ログイン・全体 |
| `GET/POST /api/projects`、`GET /api/projects/{pid}` | プロジェクト一覧・作成 |
| `GET/POST/PATCH/DELETE /api/projects/{pid}/tags…`、`POST …/tags/init-defaults` | ガチャの中身（レアリティ） |
| `POST/PATCH/DELETE /api/projects/{pid}/gacha-sets/{sid}/prizes…`、`GET …/validate-probability`、`POST …/activate` | ガチャの中身 |
| `GET/POST /api/projects/{pid}/files…` | 景品のファイル |
| `POST /api/projects/{pid}/targets`（新しい名前で回すとき先に作る）、`…/rotate-token` | 回す・リスナー一覧 |
| `GET /api/download/{token}`・`/{token}/file/{fid}`・`/{token}/gacha-history` | 受け取りページ |
| `POST /api/auth/forgot-password`・`/reset-password` | `/forgot`・`/reset`（認証コード 6 桁で再設定） |
| `GET /api/auth/invite/validate`・`POST /api/auth/invite/register` | `/invite?token=`（今の招待の登録） |
| `GET /api/projects/user/my-projects`、`PATCH/DELETE /api/projects/{pid}` | プロジェクト一覧・名前の変更・削除 |
| `PATCH /api/projects/{pid}/files/{fid}`（名前）・`…/{fid}/stock`、`DELETE …/files/{fid}`、`POST …/files/text`、`GET /api/uploads/endpoint`・`/api/uploads/chunked…`（分割アップロード） | 景品のファイル（ファイル・テキスト/リンクの景品） |
| `GET /api/projects/{pid}/targets?include_archived=`、`PATCH/DELETE …/targets/{tid}`（名前の変更・アーカイブ）、`POST/DELETE …/targets/{tid}/common-files`（個別に景品を足す） | リスナー一覧・リスナーの画面 |
| `POST /api/projects/{pid}/gacha-sets/{sid}/copy`、`DELETE …/gacha-sets/{sid}` | ガチャの中身（複製・削除） |
| `GET /api/projects/{pid}/gacha-history?target_id=&gacha_set_id=&target_name=&page=&page_size=` | 履歴・集計・CSV（集計と CSV は今のフロントと同じく画面側で数える） |
| `GET /api/dl/{token}`（ガチャごとの見出し・共通グループの元） | 受け取りページ |

**追記の案（2026-11-18、完成版のデモ demo/frontend-uupm-20261118 から）**

- 上の表の「今のまま使う物」の 9 行（再設定・招待・プロジェクト・ファイル・リスナー・複製・履歴・`/api/dl`）は、今の画面にあるのにこの表から漏れていた物。どれも master の backend にそのままある。
- `GET /api/projects/{pid}/gacha-history` の各行に `is_pity` と `tag_id`（または `tag_name`）を足す。集計を等級で並べるのと、天井の印のため（今は景品の id からフロントで引いている）。
- `GET /api/dl/{token}` の応答にも `project_name`・`streamer_name` を足す（4 章で info に足す物と同じ）。受け取りページが 1 回の呼び出しで足りる。等級の色のため、各ファイルに `tag_color` を足す。
- 天井の選択肢: 既存の `pity_enabled`・`pity_count`（累計 n 連で未獲得を全部）は 3.1 の 4 形と並べて画面に出す（最大 1 つ）。回す画面に「次の天井まであと n 連」と引切の「残り n 回」を 1 行で出す（`remaining_rolls` は今の応答にある）。
- 受け取りページ: ガチャごとの見出し（新しい順）・ガチャごとの保存（`GET /api/download/{token}?gacha_set_id=`）・2 組以上で目次・20 件を超えたら検索・畳んだ「引いた記録」（全部／当たり／ハズレ／天井）・共通グループ（個別にもらった物）を残したうえで、広告の置き場（12 行ごと・末尾・待ち・空、同時 1 枠）と「自分の景品に追加」を載せる。
- `/privacy` は今の文面のまま残す（Google の OAuth の同意画面が参照している）。

ローカルモードはサーバーの API を使わない（`/signup` の後の取り込みだけ）。

---

## issue（バックエンド、1 issue = 1 受け入れ条件）

依存は「先に要る」の列。依存の無い物（#3・#7・#9・#10・#25・#26・#27）から並べて進められる。

| issue | 章 | 中身 | 先に要る |
|---|---|---|---|
| #3 | 1 | 招待なしで登録できる POST /api/auth/register | なし |
| #4 | 1 | 登録の回数制限（1 分に REGISTER_RATE_LIMIT_PER_MINUTE 回） | #3 |
| #5 | 1 | OPEN_REGISTRATION=false で招待なしの登録を閉じる | #3 |
| #6 | 1 | 登録が開いているかを返す GET /api/auth/registration | #5 |
| #7 | 3 | ガチャに pt の設定を足す（pt_per_roll・bundles・comp_pt・haipos_free_rolls） | なし |
| #8 | 3 | 損になるまとめ買い（バンドル）を弾く | #7 |
| #9 | 3 | pt を連数に換える関数 convert_pt_to_rolls | なし |
| #10 | 3 | 1 回の「引く」を記録する表 gacha_draws | なし |
| #11 | 3 | pt を指定して回す（POST .../roll に pt） | #7、#9、#10 |
| #12 | 3 | 配ポス特典の無料分を足して回す（haipos） | #11 |
| #13 | 3 | 配ポス特典は 1 人 1 ガチャ 1 回まで | #12 |
| #14 | 3 | コンプ（全部の当たりを 1 個ずつ）で回す | #10 |
| #15 | 3 | コンプで出た分を天井の回数に数えない | #14 |
| #16 | 3 | 試し回し（test-roll）でも pt・配ポス・コンプを使える | #11、#12、#14 |
| #17 | 3 | リスナーの一覧に使った pt の合計（total_pt_spent） | #11、#14 |
| #18 | 3.1 | 天井の決まり pity_rules を保存・検査する | #7 |
| #19 | 3.1 | 確定枠（per_draw）: n 連以上の引きで ◯◯以上を確定 | #18、#10 |
| #20 | 3.1 | n 連ごと（every_n）の天井 | #18、#15 |
| #21 | 3.1 | 回数天井（total_count）: 累計 n 連で 1 回だけ | #18、#15 |
| #22 | 3.1 | pt 天井（total_pt）: 累計 n pt で 1 回だけ | #18、#11 |
| #23 | 3.1 | 天井の候補が無いときは持ち越す（gacha_pity_grants） | #20 |
| #24 | 3.1 | 好きな物と交換（choice）の天井を配信者が選ぶ | #23 |
| #25 | 4 | 回した応答に受け取りリンク dl_url を付ける | なし |
| #26 | 4 | 受け取りページに配信者名とプロジェクト名（download/info） | なし |
| #27 | 4 | リスナーが受け取りリンクを開いた時刻 receive_last_opened_at | なし |
| #28 | 4 | ログインした視聴者が受け取りリンクを「自分の景品」に足す | #26 |
| #29 | 4 | 「自分の景品」の一覧 GET /api/me/receive-links | #28 |
| #30 | 4 | 「自分の景品」から外す DELETE /api/me/receive-links/{id} | #28 |
| #31 | 2 | ローカルのガチャを取り込む POST /api/projects/import-local | #7、#18 |
| #32 | 2 | ローカルの取り込みの形が正しくないときは何も書かない | #31 |

---

## P1（見出しだけ。仕様は後で）

- 当たり一覧のデザインカード（画像にして X・Discord に貼れる）
- 複数の受け取りリンクの合併: 4 章の「自分の景品」（`viewer_receive_links`）の上に、プロジェクトを分けた配信者のリンクを 1 つの束として見せる・まとめて保存する
- Discord 連携（必須）: 最良の形は「引いたリスナー（`Target`）↔ ログインした視聴者（`User`）↔ Discord のユーザー ↔ 個人チャンネル」の結び付け。視聴者が Discord でログインし、`viewer_receive_links` で `Target` と結び付いたら、以後そのリスナーの結果と受け取りリンクを個人チャンネルへ直送する。結び付いていないリスナーは配信者が手で個人チャンネルを選ぶ
- 役職ガチャ（景品ファイル無しで肩書きを配る。候補の一覧＋貼り付け）
- 確率の表示（受け取りページとガチャの中身に排出率を出す。出すかは配信者が選ぶ）

## 今後（関連の機能。将来「IRIAM tools」としてまとめる構想）

- ボーダー予想（IRIAM のイベントのボーダーと予測）
- バッジ管理（ファンごとの ★0〜★5 を月ごとに）
- リアグの原価計算（発注先・原価・利益率）
- 支援特典（機能が増えるのに合わせて後から入れる）
