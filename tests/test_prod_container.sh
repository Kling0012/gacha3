#!/bin/sh
# Production backend container startup test.
#
# Verifies the non-root privilege de-escalation contract:
#   1. The entrypoint must run as root so it can fix named-volume ownership
#      (Docker mounts named volumes as root:root by default).
#   2. The entrypoint then drops to appuser (UID 1001) via gosu.
#
# This catches the regression where `USER appuser` was set in the Dockerfile:
# with the container already running as non-root appuser, `gosu appuser` in the
# entrypoint fails with "operation not permitted" and the backend crash-loops.
set -eu

image="$1"
upload_volume="gacha3-prod-uploads-test-$$"

cleanup() {
    docker volume rm "$upload_volume" >/dev/null 2>&1 || true
}
trap cleanup EXIT

# A freshly-created named volume mounts as root:root, so appuser could not
# write to /app/uploads without the entrypoint fixing ownership first.
docker volume create "$upload_volume" >/dev/null

# Run with image defaults (the real entrypoint). The entrypoint must:
#   (a) chown /app/uploads to appuser (root-owned named volume),
#   (b) gosu-drop to appuser,
# then run the command. If `USER appuser` were set in the Dockerfile, gosu
# would fail with "operation not permitted" and the check below would never run.
docker run --rm \
    -v "$upload_volume":/app/uploads \
    "$image" sh -c '
test "$(id -u)" = "1001"
test -w /app/uploads
touch /app/uploads/can_write.file
'

echo "OK: production backend entrypoint drops to appuser and makes uploads writable"
