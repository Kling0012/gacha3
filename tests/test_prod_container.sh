#!/bin/sh
# Production backend container startup test.
#
# Verifies the non-root privilege de-escalation contract:
#   1. The entrypoint must run as root so it can fix named-volume ownership
#      (Docker mounts named volumes as root:root by default).
#   2. The entrypoint then drops to appuser (UID 1001) via gosu.
#   3. Ownership fix must be RECURSIVE: pre-existing root-owned subdirectories
#      inside the volume (e.g. uploads/projects created by an older
#      root-running container) must also become appuser-writable, or every
#      file upload fails with [Errno 13] Permission denied.
#
# This catches the regression where `USER appuser` was set in the Dockerfile:
# with the container already running as non-root appuser, `gosu appuser` in
# the entrypoint fails with "operation not permitted" and the backend crash-loops.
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

# Seed the volume with root-owned subdirectories, mimicking the real production
# volume whose uploads/projects tree was created by a pre-appuser container.
docker run --rm \
    -v "$upload_volume":/app/uploads \
    alpine sh -c '
mkdir -p /app/uploads/projects/12
echo seed > /app/uploads/projects/12/seed.bin
'

# Run with image defaults (the real entrypoint). The entrypoint must:
#   (a) chown -R /app/uploads to appuser (root-owned named volume + subdirs),
#   (b) gosu-drop to appuser,
# then run the command. If `USER appuser` were set in the Dockerfile, gosu
# would fail with "operation not permitted" and the check below would never run.
docker run --rm \
    -v "$upload_volume":/app/uploads \
    "$image" sh -c '
test "$(id -u)" = "1001"
test -w /app/uploads
touch /app/uploads/can_write.file

# Recursive ownership fix: seeded root-owned subtree must now be appuser-owned.
test "$(stat -c %u /app/uploads/projects)" = "1001"
test "$(stat -c %u /app/uploads/projects/12)" = "1001"
test "$(stat -c %u /app/uploads/projects/12/seed.bin)" = "1001"

# The two paths that broke production uploads:
touch /app/uploads/projects/12/existing_write.file
mkdir /app/uploads/projects/13
touch /app/uploads/projects/13/new_project.file
'

echo "OK: production backend entrypoint drops to appuser and makes the whole uploads tree writable"
