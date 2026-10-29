#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ARCHIVE_SCRIPT="$SCRIPT_DIR/../scripts/archive_backups_to_gdrive.sh"
TEST_ROOT=$(mktemp -d "$SCRIPT_DIR/.tmp-gdrive-archive.XXXXXX")
trap 'rm -rf "$TEST_ROOT"' EXIT

make_fake_commands() {
    local bin_dir="$1"
    mkdir -p "$bin_dir"

    cat > "$bin_dir/age-keygen" <<'EOF'
#!/bin/sh
printf '%s\n' 'age1testrecipient'
EOF

    cat > "$bin_dir/age" <<'EOF'
#!/bin/sh
if [ "$1" = "--decrypt" ]; then
    cat
else
    cat "${3:?input file is required}"
fi
EOF

    cat > "$bin_dir/rclone" <<'EOF'
#!/bin/bash
set -euo pipefail
if [ "$1" = "--config" ]; then
    shift 2
fi
command_name="$1"
shift
remote_root="${FAKE_REMOTE_ROOT:?}"
to_path() {
    printf '%s/%s' "$remote_root" "${1#*:}"
}
case "$command_name" in
    listremotes)
        printf '%s\n' 'gdrive:'
        ;;
    about)
        ;;
    rcat)
        destination=$(to_path "$1")
        mkdir -p "$(dirname "$destination")"
        if [ -n "${FAIL_UPLOAD_PATTERN:-}" ] && [[ "$destination" == *"$FAIL_UPLOAD_PATTERN"* ]]; then
            exit 20
        fi
        cat > "$destination"
        ;;
    cat)
        source_file=$(to_path "$1")
        if [ -n "${CORRUPT_DOWNLOAD_PATTERN:-}" ] && [[ "$source_file" == *"$CORRUPT_DOWNLOAD_PATTERN"* ]]; then
            printf '%s' 'corrupt'
        else
            cat "$source_file"
        fi
        ;;
    copyto)
        destination=$(to_path "$2")
        mkdir -p "$(dirname "$destination")"
        cp "$1" "$destination"
        ;;
    *)
        exit 64
        ;;
esac
EOF

    chmod +x "$bin_dir/age-keygen" "$bin_dir/age" "$bin_dir/rclone"
}

make_fixture() {
    local case_dir="$1"
    mkdir -p "$case_dir/backups" "$case_dir/remote" "$case_dir/bin"
    make_fake_commands "$case_dir/bin"
    printf '%s' 'identity' > "$case_dir/identity.txt"
    printf '%s' 'config' > "$case_dir/rclone.conf"
    chmod 600 "$case_dir/identity.txt" "$case_dir/rclone.conf"
}

run_archive() {
    local case_dir="$1"
    shift
    env \
        PATH="$case_dir/bin:$PATH" \
        BACKUP_DIR="$case_dir/backups" \
        RCLONE_CONFIG="$case_dir/rclone.conf" \
        AGE_IDENTITY="$case_dir/identity.txt" \
        GDRIVE_REMOTE="gdrive" \
        GDRIVE_BASE_PATH="archive" \
        MIN_AGE_DAYS="4" \
        FAKE_REMOTE_ROOT="$case_dir/remote" \
        RCLONE_BIN="$case_dir/bin/rclone" \
        AGE_BIN="$case_dir/bin/age" \
        AGE_KEYGEN_BIN="$case_dir/bin/age-keygen" \
        "$@" \
        bash "$ARCHIVE_SCRIPT"
}

test_verified_generation_is_removed() {
    local case_dir="$TEST_ROOT/success"
    make_fixture "$case_dir"
    printf '%s' 'old-db' > "$case_dir/backups/db_20260101_030000.dump"
    printf '%s' 'old-uploads' > "$case_dir/backups/uploads_20260101_030000.tar.gz"
    touch -d '5 days ago' "$case_dir/backups/db_20260101_030000.dump" "$case_dir/backups/uploads_20260101_030000.tar.gz"

    printf '%s' 'fresh-db' > "$case_dir/backups/db_20990101_030000.dump"
    printf '%s' 'fresh-uploads' > "$case_dir/backups/uploads_20990101_030000.tar.gz"

    run_archive "$case_dir"

    test ! -e "$case_dir/backups/db_20260101_030000.dump"
    test ! -e "$case_dir/backups/uploads_20260101_030000.tar.gz"
    test -e "$case_dir/backups/db_20990101_030000.dump"
    test -e "$case_dir/backups/uploads_20990101_030000.tar.gz"
    cmp "$case_dir/remote/archive/20260101_030000/db_20260101_030000.dump.age" <(printf '%s' 'old-db')
    cmp "$case_dir/remote/archive/20260101_030000/uploads_20260101_030000.tar.gz.age" <(printf '%s' 'old-uploads')
    test -s "$case_dir/remote/archive/20260101_030000/manifest.sha256"
}

test_upload_failure_preserves_pair() {
    local case_dir="$TEST_ROOT/upload-failure"
    make_fixture "$case_dir"
    printf '%s' 'db' > "$case_dir/backups/db_20260102_030000.dump"
    printf '%s' 'uploads' > "$case_dir/backups/uploads_20260102_030000.tar.gz"
    touch -d '5 days ago' "$case_dir/backups/db_20260102_030000.dump" "$case_dir/backups/uploads_20260102_030000.tar.gz"

    if run_archive "$case_dir" FAIL_UPLOAD_PATTERN='uploads_'; then
        echo 'FAIL: upload failure must return non-zero' >&2
        exit 1
    fi

    test -e "$case_dir/backups/db_20260102_030000.dump"
    test -e "$case_dir/backups/uploads_20260102_030000.tar.gz"
    test ! -e "$case_dir/remote/archive/20260102_030000/manifest.sha256"
}

test_verification_failure_preserves_pair() {
    local case_dir="$TEST_ROOT/verification-failure"
    make_fixture "$case_dir"
    printf '%s' 'db' > "$case_dir/backups/db_20260103_030000.dump"
    printf '%s' 'uploads' > "$case_dir/backups/uploads_20260103_030000.tar.gz"
    touch -d '5 days ago' "$case_dir/backups/db_20260103_030000.dump" "$case_dir/backups/uploads_20260103_030000.tar.gz"

    if run_archive "$case_dir" CORRUPT_DOWNLOAD_PATTERN='uploads_'; then
        echo 'FAIL: verification failure must return non-zero' >&2
        exit 1
    fi

    test -e "$case_dir/backups/db_20260103_030000.dump"
    test -e "$case_dir/backups/uploads_20260103_030000.tar.gz"
    test ! -e "$case_dir/remote/archive/20260103_030000/manifest.sha256"
}

test_incomplete_generation_raises_before_upload() {
    local case_dir="$TEST_ROOT/incomplete"
    make_fixture "$case_dir"
    printf '%s' 'db-only' > "$case_dir/backups/db_20260104_030000.dump"
    touch -d '5 days ago' "$case_dir/backups/db_20260104_030000.dump"

    if run_archive "$case_dir"; then
        echo 'FAIL: incomplete generation must return non-zero' >&2
        exit 1
    fi

    test -e "$case_dir/backups/db_20260104_030000.dump"
    test -z "$(find "$case_dir/remote" -type f -print -quit)"
}

test_verified_generation_is_removed
test_upload_failure_preserves_pair
test_verification_failure_preserves_pair
test_incomplete_generation_raises_before_upload

echo 'OK: Google Drive archive only deletes complete, verified generations'
