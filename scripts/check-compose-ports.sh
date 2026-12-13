#!/usr/bin/env bash
# Fails if a port mapping in the compose file is not bound to 127.0.0.1.
set -u
file="${1:-$(dirname "$0")/../docker-compose.yml}"
bad=$(awk '/^[[:space:]]*ports:/{p=1;next} p&&/^[[:space:]]*-/{ if ($0 !~ /^[[:space:]]*-[[:space:]]*["'"'"']?127\.0\.0\.1:/) print NR": "$0; next} {p=0}' "$file")
if [ -n "$bad" ]; then
  echo "Port mappings not bound to 127.0.0.1 in $file:" >&2
  echo "$bad" >&2
  exit 1
fi
echo "compose ports ok"
