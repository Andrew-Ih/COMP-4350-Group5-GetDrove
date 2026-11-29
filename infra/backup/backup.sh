#!/usr/bin/env bash
# Nightly backup of the live site's database and driver documents (#194).
#
# Runs on the server from cron (see docs/deployment/server-setup.md, "Backups"). Writes
#   /opt/getdrove/backups/<date>/getdrove.dump        pg_dump of the whole database (custom format)
#   /opt/getdrove/backups/<date>/driver-documents.tgz the uploaded licences and insurance
# and keeps the last 7 days. These sit next to Google Cloud's daily disk snapshots: a dump is
# consistent on its own and can be restored into a fresh database without restoring the disk.
set -euo pipefail

APP_DIR=${APP_DIR:-/opt/getdrove}
KEEP_DAYS=${KEEP_DAYS:-7}
COMPOSE=(docker compose -f "$APP_DIR/docker-compose.prod.yml")
OUT="$APP_DIR/backups/$(date +%F)"

mkdir -p "$OUT"
chmod 700 "$APP_DIR/backups"

# The database: the custom format restores with pg_restore, schema by schema if needed.
"${COMPOSE[@]}" exec -T postgres pg_dump -U postgres -d getdrove --format=custom > "$OUT/getdrove.dump.part"
mv "$OUT/getdrove.dump.part" "$OUT/getdrove.dump"

# Driver documents: streamed out of the running Accounts container (only it mounts them).
"${COMPOSE[@]}" exec -T accounts tar -czf - -C /data driver-documents > "$OUT/driver-documents.tgz.part"
mv "$OUT/driver-documents.tgz.part" "$OUT/driver-documents.tgz"

# Keep the last $KEEP_DAYS days.
find "$APP_DIR/backups" -mindepth 1 -maxdepth 1 -type d -mtime +"$KEEP_DAYS" -exec rm -rf {} +

echo "$(date -Is) backup ok: $(du -sh "$OUT" | cut -f1) in $OUT"
