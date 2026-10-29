#!/bin/bash
# 4日以上経過した完全なバックアップ世代を暗号化してGoogle Driveへ移送する。
# Drive上の内容を復号し、SHA-256が一致した場合に限りローカル原本を削除する。

set -euo pipefail

umask 077

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

BACKUP_DIR="${BACKUP_DIR:-$PROJECT_DIR/backups}"
RCLONE_CONFIG="${RCLONE_CONFIG:-/etc/gacha3-backup/rclone.conf}"
AGE_IDENTITY="${AGE_IDENTITY:-/etc/gacha3-backup/age-identity.txt}"
GDRIVE_REMOTE="${GDRIVE_REMOTE:-gdrive}"
GDRIVE_BASE_PATH="${GDRIVE_BASE_PATH:-gacha3-backups/archive}"
MIN_AGE_DAYS="${MIN_AGE_DAYS:-4}"
LOG_PREFIX="[gdrive-archive $(date '+%Y-%m-%d %H:%M:%S')]"
RCLONE_BIN="${RCLONE_BIN:-rclone}"
AGE_BIN="${AGE_BIN:-age}"
AGE_KEYGEN_BIN="${AGE_KEYGEN_BIN:-age-keygen}"

TEMP_MANIFEST=""

cleanup() {
    if [ -n "$TEMP_MANIFEST" ] && [ -f "$TEMP_MANIFEST" ]; then
        rm -f -- "$TEMP_MANIFEST"
    fi
}
trap cleanup EXIT

fail() {
    echo "$LOG_PREFIX ERROR: $*" >&2
    exit 1
}

for command_name in "$RCLONE_BIN" "$AGE_BIN" "$AGE_KEYGEN_BIN" sha256sum stat flock; do
    command -v "$command_name" >/dev/null 2>&1 \
        || fail "必要なコマンドがありません: $command_name"
done

[[ "$MIN_AGE_DAYS" =~ ^[0-9]+$ ]] && [ "$MIN_AGE_DAYS" -gt 0 ] \
    || fail "MIN_AGE_DAYSは1以上の整数で指定してください"
[[ "$GDRIVE_REMOTE" =~ ^[A-Za-z0-9_-]+$ ]] \
    || fail "GDRIVE_REMOTEの形式が不正です"
[ -n "$GDRIVE_BASE_PATH" ] \
    || fail "GDRIVE_BASE_PATHが空です"
[[ "$GDRIVE_BASE_PATH" != /* && "$GDRIVE_BASE_PATH" != *..* && "$GDRIVE_BASE_PATH" != *:* ]] \
    || fail "GDRIVE_BASE_PATHの形式が不正です"

[ -d "$BACKUP_DIR" ] || fail "バックアップディレクトリがありません: $BACKUP_DIR"
[ -f "$RCLONE_CONFIG" ] || fail "rclone設定がありません: $RCLONE_CONFIG"
[ -f "$AGE_IDENTITY" ] || fail "age秘密鍵がありません: $AGE_IDENTITY"

config_mode=$(stat -c '%a' "$RCLONE_CONFIG")
identity_mode=$(stat -c '%a' "$AGE_IDENTITY")
[ "$config_mode" = "600" ] || fail "rclone設定の権限は600である必要があります"
[ "$identity_mode" = "600" ] || fail "age秘密鍵の権限は600である必要があります"

exec 9>"$BACKUP_DIR/.gdrive-archive.lock"
flock -n 9 || fail "Google Drive移送処理が既に実行中です"

cutoff_epoch=$(( $(date +%s) - MIN_AGE_DAYS * 86400 ))
declare -a generation_ids=()

# 削除処理を始める前に、対象となる全世代のペアが揃っていることを検査する。
while IFS= read -r -d '' db_file; do
    db_name=$(basename "$db_file")
    if [[ ! "$db_name" =~ ^db_([0-9]{8}_[0-9]{6})\.dump$ ]]; then
        continue
    fi

    generation_id="${BASH_REMATCH[1]}"
    uploads_file="$BACKUP_DIR/uploads_${generation_id}.tar.gz"
    db_mtime=$(stat -c '%Y' "$db_file")

    if [ "$db_mtime" -le "$cutoff_epoch" ] && [ ! -f "$uploads_file" ]; then
        fail "4日以上経過したDBダンプに対応するuploadsがありません: $db_name"
    fi

    if [ -f "$uploads_file" ]; then
        uploads_mtime=$(stat -c '%Y' "$uploads_file")
        if [ "$db_mtime" -le "$cutoff_epoch" ] && [ "$uploads_mtime" -le "$cutoff_epoch" ]; then
            generation_ids+=("$generation_id")
        fi
    fi
done < <(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'db_*.dump' -print0 | sort -z)

while IFS= read -r -d '' uploads_file; do
    uploads_name=$(basename "$uploads_file")
    if [[ ! "$uploads_name" =~ ^uploads_([0-9]{8}_[0-9]{6})\.tar\.gz$ ]]; then
        continue
    fi

    generation_id="${BASH_REMATCH[1]}"
    db_file="$BACKUP_DIR/db_${generation_id}.dump"
    uploads_mtime=$(stat -c '%Y' "$uploads_file")
    if [ "$uploads_mtime" -le "$cutoff_epoch" ] && [ ! -f "$db_file" ]; then
        fail "4日以上経過したuploadsに対応するDBダンプがありません: $uploads_name"
    fi
done < <(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'uploads_*.tar.gz' -print0 | sort -z)

if [ "${#generation_ids[@]}" -eq 0 ]; then
    echo "$LOG_PREFIX 対象となるバックアップ世代はありません"
    exit 0
fi

if ! "$RCLONE_BIN" --config "$RCLONE_CONFIG" listremotes | grep -qx "${GDRIVE_REMOTE}:"; then
    fail "Google Driveリモートが設定されていません: ${GDRIVE_REMOTE}:"
fi

# 認証と保存容量を実データ転送前に確認する。
"$RCLONE_BIN" --config "$RCLONE_CONFIG" about "${GDRIVE_REMOTE}:" >/dev/null \
    || fail "Google Driveの認証または容量確認に失敗しました"

age_recipient=$("$AGE_KEYGEN_BIN" -y "$AGE_IDENTITY") \
    || fail "age公開鍵の取得に失敗しました"

verify_remote_file() {
    local local_file="$1"
    local remote_file="$2"
    local local_hash remote_hash

    local_hash=$(sha256sum "$local_file" | awk '{print $1}')
    remote_hash=$(
        "$RCLONE_BIN" --config "$RCLONE_CONFIG" cat "$remote_file" \
            | "$AGE_BIN" --decrypt --identity "$AGE_IDENTITY" \
            | sha256sum \
            | awk '{print $1}'
    ) || fail "Drive上のファイル検証に失敗しました: $remote_file"

    [ "$local_hash" = "$remote_hash" ] \
        || fail "Drive上のSHA-256が一致しません: $remote_file"
}

for generation_id in "${generation_ids[@]}"; do
    db_file="$BACKUP_DIR/db_${generation_id}.dump"
    uploads_file="$BACKUP_DIR/uploads_${generation_id}.tar.gz"
    remote_dir="${GDRIVE_REMOTE}:${GDRIVE_BASE_PATH}/${generation_id}"
    remote_db="${remote_dir}/$(basename "$db_file").age"
    remote_uploads="${remote_dir}/$(basename "$uploads_file").age"
    remote_manifest="${remote_dir}/manifest.sha256"

    echo "$LOG_PREFIX 移送開始: $generation_id"

    "$AGE_BIN" --recipient "$age_recipient" "$db_file" \
        | "$RCLONE_BIN" --config "$RCLONE_CONFIG" rcat "$remote_db" \
        || fail "DBダンプのアップロードに失敗しました: $generation_id"
    verify_remote_file "$db_file" "$remote_db"

    "$AGE_BIN" --recipient "$age_recipient" "$uploads_file" \
        | "$RCLONE_BIN" --config "$RCLONE_CONFIG" rcat "$remote_uploads" \
        || fail "uploadsのアップロードに失敗しました: $generation_id"
    verify_remote_file "$uploads_file" "$remote_uploads"

    TEMP_MANIFEST=$(mktemp "$BACKUP_DIR/.manifest_${generation_id}.XXXXXX")
    {
        sha256sum "$db_file"
        sha256sum "$uploads_file"
    } | sed "s|$BACKUP_DIR/||" > "$TEMP_MANIFEST"

    "$RCLONE_BIN" --config "$RCLONE_CONFIG" copyto "$TEMP_MANIFEST" "$remote_manifest" \
        || fail "完了マーカーのアップロードに失敗しました: $generation_id"
    "$RCLONE_BIN" --config "$RCLONE_CONFIG" cat "$remote_manifest" | cmp -s - "$TEMP_MANIFEST" \
        || fail "完了マーカーの検証に失敗しました: $generation_id"

    rm -f -- "$TEMP_MANIFEST"
    TEMP_MANIFEST=""

    # Drive上の両アーカイブと完了マーカーを検証できた世代だけ削除する。
    rm -- "$db_file" "$uploads_file" \
        || fail "Drive検証後のローカル原本削除に失敗しました: $generation_id"

    echo "$LOG_PREFIX 移送完了・ローカル削除済み: $generation_id"
done

echo "$LOG_PREFIX 全対象世代のGoogle Drive移送が完了しました"
