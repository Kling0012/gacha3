# 試験の手順（gacha3）

AX の試験役・実装役が試験を書いて走らせるときに従う。

## 置き場所と走らせ方

- 新しい試験は `tests/ax_generated/<ID>/test_*.py` に書く。根の `conftest.py` が backend の fixture（`client`・`db_session`・`test_user` など）をそのまま使えるようにしている。
- 走らせ方（リポジトリの根から）: `python -m pytest -q -p no:cacheprovider tests/ax_generated/<ID>`
- 既存の backend の試験: `cd backend && python -m pytest -q -p no:cacheprovider`
- Python は 3.11（入れ物に依存込みで入っている）。DB は試験用の sqlite のメモリ DB で、本物の DB には触れない。

## 書き方

- 1 つの試験で確かめる振る舞いは 1 つ。名前は `test_<対象>_<条件>_<結果>`。
- 依頼の「してほしいこと」と「してはいけないこと」（例: 状態コードを変えない）を、どちらも試験にする。
- ネットワーク・本物の DB・Redis・外部サービスは使わない。失敗させたいときは monkeypatch で置き換える。
- 既存の試験は変えない。

## 既知の外れ

- `backend/tests/test_login_e2e.py::TestLoginE2EFlow::test_login_rate_limit_blocks_repeated_failures` は Redis が要るので、検証では外している。
