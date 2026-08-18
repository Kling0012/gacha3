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

echo "OK: backup.sh creates archives with umask 077 (owner-only)"
