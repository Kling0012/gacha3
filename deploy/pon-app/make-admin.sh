#!/usr/bin/env bash
# 自分で登録したアカウントをサイト管理者（super_admin）にする。パスワードには触らない。
#   deploy/pon-app/make-admin.sh you@example.com          # 管理者にする
#   deploy/pon-app/make-admin.sh --revoke you@example.com # 普通に戻す
#   deploy/pon-app/make-admin.sh --list                   # 今の管理者
set -euo pipefail
role=super_admin
case "${1:-}" in
  --list) docker exec -i gacha3-ponapp-db psql -U postgres -d gacha3 -c "SELECT id, email, username, created_at FROM users WHERE site_role = 'super_admin' ORDER BY id"; exit ;;
  --revoke) role=normal; shift ;;
esac
email=${1:?使い方: make-admin.sh [--revoke] <登録したメールアドレス>}
# 値は psql の変数で渡す（SQL に文字を埋め込まない）
out=$(docker exec -i gacha3-ponapp-db psql -U postgres -d gacha3 -v ON_ERROR_STOP=1 -v email="$email" -v role="$role" -tA <<'SQL'
UPDATE users SET site_role = :'role', updated_at = now() WHERE lower(email) = lower(:'email') RETURNING id, email, site_role;
SQL
)
[ -n "$out" ] || { echo "そのメールアドレスのアカウントが無い: $email（先に https://pon.klinglab.app で登録する）" >&2; exit 1; }
echo "$out"
echo "ログインし直すとメニューに「サイト管理」が出る"
