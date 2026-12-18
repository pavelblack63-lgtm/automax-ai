#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
  echo "Usage: verify-backup.sh BACKUP_FILE" >&2
  exit 2
fi
file="$1"
[ -f "$file" ] || { echo "Backup file not found: $file" >&2; exit 3; }
sha256sum "$file"
pg_restore --list "$file" >/dev/null
printf 'Backup archive is readable: %s\n' "$file"
