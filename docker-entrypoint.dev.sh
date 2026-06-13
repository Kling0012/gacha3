#!/bin/sh
set -eu

mkdir -p /var/log/supervisor /app/backend/uploads
chown -R appuser:appuser /var/log/supervisor /app/backend/uploads

exec gosu appuser "$@"
