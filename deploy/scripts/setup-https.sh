#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "Usage: setup-https.sh DOMAIN" >&2
  exit 2
fi
DOMAIN="$1"

if command -v certbot >/dev/null 2>&1; then
  certbot certonly --standalone -d "$DOMAIN"
else
  echo "Certbot is not installed. Install certbot or configure your existing reverse proxy/TLS certificates." >&2
  exit 3
fi
