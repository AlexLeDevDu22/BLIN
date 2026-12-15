#!/usr/bin/env bash
# BLIN demo on Docker: a local chain, the validator and six simulated devices, on any machine.
#   scripts/demo.sh up            build and start everything (first time: ~10 min, downloads the model)
#   scripts/demo.sh cheat         add a device that works honestly for 90 s, then cheats: watch it get caught
#   scripts/demo.sh unplug DEVICE cut a device off mid-run (gaming-pc, laptop, raspberry-pi, phone, tablet, pi-zero)
#   scripts/demo.sh plug DEVICE   bring it back
#   scripts/demo.sh logs [NAME]   follow the logs
#   scripts/demo.sh down          stop and remove everything but the downloaded model
set -euo pipefail
cd "$(dirname "$0")/.."
dc() { docker compose -f docker/compose.yml "$@"; }
url="http://localhost:${BLIN_PORT:-8765}"
docker info >/dev/null 2>&1 || { echo "Docker is not running: start Docker Desktop (or the docker service) first." >&2; exit 1; }

case "${1:-}" in
  up)
    dc up -d --build
    echo "Waiting for the validator..."
    until curl -sf "$url/api/identity" >/dev/null; do sleep 2; done
    echo "Dashboard: $url  (devices are measured, then join their lines within a minute or two)";;
  cheat) dc --profile cheat up -d --no-deps cheater;;
  unplug) dc stop -t 0 "${2:?which device?}";;
  plug) dc start "${2:?which device?}";;
  logs) shift; dc logs -f --tail 50 "$@";;
  down) dc --profile cheat down;;
  *) sed -n '2,8p' "$0"; exit 1;;
esac
