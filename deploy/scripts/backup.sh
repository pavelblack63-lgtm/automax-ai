#!/bin/sh
set -eu
: "${POSTGRES_HOST:=postgres}"
: "${POSTGRES_DB:=automax}"
: "${POSTGRES_USER:=automax}"
: "${BACKUP_DIR:=/backups}"
mkdir -p "$BACKUP_DIR"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
pg_dump -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f "$BACKUP_DIR/automax-$stamp.dump"
printf '%s\n' "$BACKUP_DIR/automax-$stamp.dump"
