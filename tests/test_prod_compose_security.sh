#!/bin/sh
# Production Docker Compose security hardening test.
#
# Verifies:
#   1. docker-compose.prod.yml fails closed when POSTGRES_PASSWORD is unset.
#   2. docker-compose.prod.yml binds frontend port 7083 to 127.0.0.1 only
#      (host_ip: 127.0.0.1) and keeps db without published host ports.
#   3. docker-compose.prod.yml resolves POSTGRES_PASSWORD from --env-file .env.prod.
#   4. manage.sh prod passes --env-file .env.prod when .env.prod exists,
#      falls back to .env or exported POSTGRES_PASSWORD when present, and
#      fails with a clear error when none is provided.
set -eu

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP_DIR="$(mktemp -d)"

cleanup() {
    rm -rf "$TMP_DIR"
}
trap cleanup EXIT

# Prepare an isolated copy of the compose file and manage.sh so we never
# depend on or mutate real .env.prod / backend/.env files in the repo.
cp "$REPO_ROOT/docker-compose.prod.yml" "$TMP_DIR/docker-compose.prod.yml"
cp "$REPO_ROOT/manage.sh" "$TMP_DIR/manage.sh"
chmod +x "$TMP_DIR/manage.sh"
mkdir -p "$TMP_DIR/backend"
: > "$TMP_DIR/backend/.env"

# 1. Fail closed when POSTGRES_PASSWORD is unset.
if env -u POSTGRES_PASSWORD docker compose -f "$TMP_DIR/docker-compose.prod.yml" config >"$TMP_DIR/fail.out" 2>"$TMP_DIR/fail.err"; then
    echo "FAIL: docker compose config succeeded with POSTGRES_PASSWORD unset" >&2
    exit 1
fi
if ! grep -q "Set POSTGRES_PASSWORD in .env.prod" "$TMP_DIR/fail.err"; then
    echo "FAIL: expected error message mentioning .env.prod, got:" >&2
    cat "$TMP_DIR/fail.err" >&2
    exit 1
fi

# 2. Succeed with POSTGRES_PASSWORD set, and verify loopback-only frontend port 7083.
config_out="$(env POSTGRES_PASSWORD=test-value docker compose -f "$TMP_DIR/docker-compose.prod.yml" config)"
if ! printf '%s\n' "$config_out" | grep -q 'host_ip: 127.0.0.1'; then
    echo "FAIL: frontend port is not bound to host_ip: 127.0.0.1" >&2
    printf '%s\n' "$config_out" >&2
    exit 1
fi
if ! printf '%s\n' "$config_out" | grep -Eq 'published: "?7083"?'; then
    echo "FAIL: frontend published port 7083 not found in resolved config" >&2
    exit 1
fi
if printf '%s\n' "$config_out" | grep -Eq 'published: "?5432"?'; then
    echo "FAIL: db port 5432 must not be published on the host" >&2
    exit 1
fi

# 3. Succeed with --env-file .env.prod.
printf 'POSTGRES_PASSWORD=from-env-prod\n' > "$TMP_DIR/.env.prod"
env_out="$(env -u POSTGRES_PASSWORD docker compose -f "$TMP_DIR/docker-compose.prod.yml" --env-file "$TMP_DIR/.env.prod" config)"
if ! printf '%s\n' "$env_out" | grep -q 'POSTGRES_PASSWORD: from-env-prod'; then
    echo "FAIL: POSTGRES_PASSWORD was not loaded from --env-file .env.prod" >&2
    exit 1
fi
rm -f "$TMP_DIR/.env.prod"

# 4. Verify manage.sh prod env-file handling using a stubbed docker binary.
MOCK_BIN="$TMP_DIR/mock-bin"
mkdir -p "$MOCK_BIN"
cat > "$MOCK_BIN/docker" <<'EOF'
#!/bin/sh
if [ "${1:-}" = "compose" ] && [ "${2:-}" = "version" ]; then
    echo "Docker Compose version v2.0.0"
    exit 0
fi
if [ "${1:-}" = "info" ]; then
    exit 0
fi
printf '%s\n' "$*" >> "$MOCK_DOCKER_LOG"
exit 0
EOF
chmod +x "$MOCK_BIN/docker"

# 4a. Missing .env.prod, .env, and POSTGRES_PASSWORD -> must fail clearly.
if env -u POSTGRES_PASSWORD PATH="$MOCK_BIN:$PATH" MOCK_DOCKER_LOG="$TMP_DIR/docker.log" \
    "$TMP_DIR/manage.sh" prod stop >"$TMP_DIR/m_fail.out" 2>"$TMP_DIR/m_fail.err"; then
    echo "FAIL: manage.sh prod should fail when .env.prod, .env, and POSTGRES_PASSWORD are all absent" >&2
    exit 1
fi
if ! grep -q '\.env\.prod' "$TMP_DIR/m_fail.err"; then
    echo "FAIL: manage.sh prod error message should reference .env.prod" >&2
    cat "$TMP_DIR/m_fail.err" >&2
    exit 1
fi

# 4b. With .env.prod present -> must pass --env-file .env.prod.
printf 'POSTGRES_PASSWORD=prod-secret\n' > "$TMP_DIR/.env.prod"
: > "$TMP_DIR/docker.log"
env -u POSTGRES_PASSWORD PATH="$MOCK_BIN:$PATH" MOCK_DOCKER_LOG="$TMP_DIR/docker.log" \
    "$TMP_DIR/manage.sh" prod stop >/dev/null
if ! grep -q 'compose -f docker-compose\.prod\.yml --env-file \.env\.prod down' "$TMP_DIR/docker.log"; then
    echo "FAIL: manage.sh prod did not pass --env-file .env.prod:" >&2
    cat "$TMP_DIR/docker.log" >&2
    exit 1
fi
rm -f "$TMP_DIR/.env.prod"

# 4c. With only .env present -> must fall back to --env-file .env.
printf 'POSTGRES_PASSWORD=legacy-secret\n' > "$TMP_DIR/.env"
: > "$TMP_DIR/docker.log"
env -u POSTGRES_PASSWORD PATH="$MOCK_BIN:$PATH" MOCK_DOCKER_LOG="$TMP_DIR/docker.log" \
    "$TMP_DIR/manage.sh" prod stop >/dev/null 2>&1
if ! grep -q 'compose -f docker-compose\.prod\.yml --env-file \.env down' "$TMP_DIR/docker.log"; then
    echo "FAIL: manage.sh prod did not fall back to --env-file .env:" >&2
    cat "$TMP_DIR/docker.log" >&2
    exit 1
fi
rm -f "$TMP_DIR/.env"

# 4d. With only shell-exported POSTGRES_PASSWORD -> must succeed without --env-file.
: > "$TMP_DIR/docker.log"
env POSTGRES_PASSWORD=exported-secret PATH="$MOCK_BIN:$PATH" MOCK_DOCKER_LOG="$TMP_DIR/docker.log" \
    "$TMP_DIR/manage.sh" prod stop >/dev/null
if ! grep -q 'compose -f docker-compose\.prod\.yml down' "$TMP_DIR/docker.log"; then
    echo "FAIL: manage.sh prod did not support exported POSTGRES_PASSWORD:" >&2
    cat "$TMP_DIR/docker.log" >&2
    exit 1
fi

echo "OK: production compose loopback binding, required POSTGRES_PASSWORD, and manage.sh .env.prod handling verified"
