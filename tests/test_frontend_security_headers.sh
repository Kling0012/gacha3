#!/bin/sh
# Frontend (nginx) security headers test (issue #453).
#
# Boots nginx:1.27-alpine with each real nginx config (frontend/nginx.conf
# and deploy/pon-app/nginx/default.conf) as conf.d/default.conf and a tiny
# html root, then checks that the four hardening headers are present on:
#   /            (SPA index.html via `location /`)
#   /p/1/g/1     (SPA history-route fallback via `location /`)
#   /assets/a.js (static regex location, which defines its own add_header
#                 and therefore would NOT inherit server-level headers)
# and that Cache-Control survives on the static asset.
#
# Headers live in each location because a location that sets its own
# add_header discards server-level ones, and server-level headers would
# also double up on /api and /c where the backend already adds them.
#
# Needs docker + curl on the host running the docker daemon.
set -eu

image="nginx:1.27-alpine"
port="${PORT:-18080}"
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
html="$(mktemp -d)"
container="gacha3-453-headers-$$"

cleanup() {
    docker rm -f "$container" >/dev/null 2>&1 || true
    rm -rf "$html"
}
trap cleanup EXIT

mkdir -p "$html/assets"
printf '<!doctype html><title>ok</title>' > "$html/index.html"
printf 'console.log("ok");\n' > "$html/assets/a.js"

# mktemp -d is 0700: the container's nginx worker must be able to traverse
# and read the html root, otherwise every path 403s and the non-always
# Cache-Control header is missing from the error response.
chmod 755 "$html"
chmod -R a+rX "$html"

headers_ok() {
    rel_conf="$1"
    path="$2"
    resp="$(curl -sI "http://127.0.0.1:$port$path" | tr -d '\r')"
    if ! printf '%s\n' "$resp" | grep -qi '^HTTP/[0-9.]* 200'; then
        echo "FAIL ($rel_conf): $path did not return 200 (nginx cannot read the html root?)" >&2
        exit 1
    fi
    for line in \
        'X-Frame-Options: DENY' \
        "Content-Security-Policy: frame-ancestors 'none'" \
        'X-Content-Type-Options: nosniff' \
        'Referrer-Policy: strict-origin-when-cross-origin'
    do
        if ! printf '%s\n' "$resp" | grep -qi "^$line\$"; then
            echo "FAIL ($rel_conf): $path is missing header: $line" >&2
            exit 1
        fi
    done
}

check_conf() {
    rel_conf="$1"
    conf="$repo_root/$rel_conf"

    docker rm -f "$container" >/dev/null 2>&1 || true

    # nginx resolves literal proxy_pass hostnames when loading the config, so
    # backend host mappings must exist or the container exits on startup.
    docker run --rm -d --name "$container" \
        -p "127.0.0.1:$port:80" \
        --add-host gacha3-backend:127.0.0.1 \
        --add-host gacha3-ponapp-backend:127.0.0.1 \
        -v "$conf":/etc/nginx/conf.d/default.conf:ro \
        -v "$html":/usr/share/nginx/html:ro \
        "$image"

    i=0
    until curl -s -o /dev/null "http://127.0.0.1:$port/"; do
        i=$((i + 1))
        if [ "$i" -gt 50 ]; then
            echo "FAIL ($rel_conf): nginx did not answer on port $port (config error?)" >&2
            exit 1
        fi
        sleep 0.2
    done

    for path in / /p/1/g/1 /assets/a.js; do
        headers_ok "$rel_conf" "$path"
    done

    if ! curl -sI "http://127.0.0.1:$port/assets/a.js" | tr -d '\r' | grep -qi '^Cache-Control: public, immutable$'; then
        echo "FAIL ($rel_conf): /assets/a.js lost Cache-Control" >&2
        exit 1
    fi

    docker rm -f "$container" >/dev/null 2>&1 || true
    echo "OK ($rel_conf): security headers on /, /p/1/g/1 and /assets/a.js (Cache-Control kept)"
}

for rel_conf in frontend/nginx.conf deploy/pon-app/nginx/default.conf; do
    check_conf "$rel_conf"
done
