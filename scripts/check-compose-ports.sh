#!/usr/bin/env bash
# Fails if any published port in the compose file is not bound to 127.0.0.1.
# Parses the normalized `docker compose config` output, so every port syntax is covered.
set -eu
file="${1:-$(dirname "$0")/../docker-compose.yml}"
docker compose -f "$file" config --format json | python3 -I -c '
import json, sys
bad = [(name, p) for name, svc in json.load(sys.stdin).get("services", {}).items()
       for p in svc.get("ports", []) if p.get("host_ip") != "127.0.0.1"]
for name, p in bad:
    msg = "service %s: port %s:%s is not bound to 127.0.0.1"
    print(msg % (name, p.get("published"), p.get("target")), file=sys.stderr)
if bad:
    sys.exit(1)
print("compose ports ok")
'
