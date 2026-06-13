#!/bin/sh
set -eu

image="$1"
log_volume="gacha3-dev-supervisor-test-$$"
upload_volume="gacha3-dev-uploads-test-$$"

cleanup() {
    docker volume rm "$log_volume" "$upload_volume" >/dev/null
}
trap cleanup EXIT

docker volume create "$log_volume" >/dev/null
docker volume create "$upload_volume" >/dev/null

docker run --rm --user root \
    -v "$log_volume":/var/log/supervisor \
    -v "$upload_volume":/app/backend/uploads \
    --entrypoint sh "$image" -c 'touch /var/log/supervisor/root.log /app/backend/uploads/root.file'

docker run --rm \
    -v "$log_volume":/var/log/supervisor \
    -v "$upload_volume":/app/backend/uploads \
    "$image" sh -c '
test "$(id -u)" = "1001"
test -w /var/log/supervisor
test -w /app/backend/uploads
test "$(stat -c %u /var/log/supervisor/root.log)" = "1001"
test "$(stat -c %u /app/backend/uploads/root.file)" = "1001"
grep -qx "pidfile=/tmp/supervisord.pid" /etc/supervisord.conf
'
