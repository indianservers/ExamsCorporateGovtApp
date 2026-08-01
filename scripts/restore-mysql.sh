#!/bin/sh
set -eu
: "${MYSQL_HOST:?required}" "${MYSQL_DATABASE:?required}" "${MYSQL_USER:?required}" "${MYSQL_PASSWORD:?required}" "${1:?backup path required}"
test "${CONFIRM_RESTORE:-}" = "RESTORE_${MYSQL_DATABASE}" || { echo "Set CONFIRM_RESTORE=RESTORE_${MYSQL_DATABASE}"; exit 2; }
gzip -dc "$1" | MYSQL_PWD="$MYSQL_PASSWORD" mysql -h "$MYSQL_HOST" -u "$MYSQL_USER" "$MYSQL_DATABASE"
