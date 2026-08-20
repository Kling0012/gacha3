#!/bin/sh
# Backup script permission hardening test.
#
# Verifies backup.sh sets a restrictive umask before creating archives.
# DB dumps contain user password hashes and invitation tokens, and the
# upload tarballs contain user files, so both must never be group- or
# world-readable; without umask 077 cron-created archives land on 0644
# and leak to every local account.
set -eu

script_dir="$(cd "$(dirname "$0")" && pwd)"
backup_sh="$script_dir/../scripts/backup.sh"

# umask はアーカイブ作成（pg_dump / tar）より前に設定されている必要がある
line_no="$(grep -n '^umask 077$' "$backup_sh" | cut -d: -f1)"
test -n "$line_no"

# 設定位置は set -euo pipefail の直後（どのファイル作成よりも前）
set_line="$(grep -n '^set -euo pipefail$' "$backup_sh" | cut -d: -f1)"
test -n "$set_line"
test "$line_no" -gt "$set_line"

# アップロードの tar.gz はコンテナ直書きではなくホストのリダイレクトで作る。
# BACKUP_DIR をコンテナにマウントする書き方だと root:644 で作られて umask 077 が無効になる。
if grep -q '\${BACKUP_DIR}:/backup' "$backup_sh"; then
    echo "FAIL: backup.sh mounts BACKUP_DIR into the tar container (root:644 output)" >&2
    exit 1
fi
grep -q '> "$UPLOADS_FILE"' "$backup_sh"

echo "OK: backup.sh creates archives with umask 077 (owner-only)"
