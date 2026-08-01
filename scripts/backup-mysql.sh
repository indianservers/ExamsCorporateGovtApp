#!/bin/sh
set -eu
: "${MYSQL_HOST:?required}" "${MYSQL_DATABASE:?required}" "${MYSQL_USER:?required}" "${MYSQL_PASSWORD:?required}" "${BACKUP_DIR:?required}"
umask 077
mkdir -p "$BACKUP_DIR"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
MYSQL_PWD="$MYSQL_PASSWORD" mysqldump -h "$MYSQL_HOST" -u "$MYSQL_USER" --single-transaction --routines --triggers --set-gtid-purged=OFF "$MYSQL_DATABASE" | gzip > "$BACKUP_DIR/${MYSQL_DATABASE}_${stamp}.sql.gz"
find "$BACKUP_DIR" -type f -name '*.sql.gz' -mtime +"${BACKUP_RETENTION_DAYS:-30}" -delete
