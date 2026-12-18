#!/bin/sh
set -eu
interval="${BACKUP_INTERVAL_SECONDS:-86400}"
while true; do
  sh /scripts/backup.sh
  sleep "$interval"
done
