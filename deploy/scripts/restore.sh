#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then echo "Usage: restore.sh BACKUP_FILE" >&2; exit 2; fi
: "${POSTGRES_HOST:=postgres}"
: "${POSTGRES_DB:=automax}"
: "${POSTGRES_USER:=automax}"
pg_restore --clean --if-exists --no-owner -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$1"
