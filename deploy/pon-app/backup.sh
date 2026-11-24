#!/usr/bin/env bash
# pon（gacha3-ponapp）の DB と uploads を控える。irgatya の scripts/backup.sh と同じ形（pg_dump --format=custom と uploads の tar.gz、
# 7 日で刈る）で、置き場は別（既定 ~/backups/pon）。cont2 の控え置き場（gachabk、消せない口）の pon/ にも送る。
# cron（kuf）: 30 3 * * * /home/kuf/work/gacha3-ponapp/deploy/pon-app/backup.sh >> /home/kuf/backups/pon/backup.log 2>&1
# 戻し方は README.md の「控えと戻し方」。
set -euo pipefail
umask 077
DIR=${PON_BACKUP_DIR:-$HOME/backups/pon}
RETENTION_DAYS=${RETENTION_DAYS:-7}
OFFSITE=${PON_OFFSITE:-gachabk@100.95.117.9:./pon/}
OFFSITE_KEY=${PON_OFFSITE_KEY:-$HOME/.ssh/gacha3_backup_ed25519}
TS=$(date +%Y%m%d_%H%M%S)
P="[pon-backup $(date '+%Y-%m-%d %H:%M:%S')]"
mkdir -p "$DIR"
db="$DIR/pon_db_${TS}.dump" up="$DIR/pon_uploads_${TS}.tar.gz"
docker exec gacha3-ponapp-db pg_dump -U postgres -d gacha3 --format=custom --no-owner --no-acl > "$db.part"
mv "$db.part" "$db"
docker run --rm -v gacha3-ponapp_backend_uploads:/data:ro alpine tar cz -C /data . > "$up.part"
mv "$up.part" "$up"
echo "$P DB $(du -h "$db" | cut -f1) uploads $(du -h "$up" | cut -f1)"
find "$DIR" -maxdepth 1 \( -name 'pon_db_*.dump' -o -name 'pon_uploads_*.tar.gz' \) -mtime +"$RETENTION_DAYS" -print -delete | sed "s/^/$P 削除 /"
if [ -n "$OFFSITE" ] && [ -r "$OFFSITE_KEY" ]; then
  rsync -rt --ignore-existing --partial-dir=.rsync-partial \
    --include='pon_db_*.dump' --include='pon_uploads_*.tar.gz' --exclude='*' \
    -e "ssh -i $OFFSITE_KEY -p 2202 -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30" \
    "$DIR/" "$OFFSITE" && echo "$P cont2 へ送った" || { echo "$P ERROR: cont2 へ送れなかった" >&2; exit 1; }
fi
