#!/usr/bin/env bash
# BLIN demo on Docker: a local chain, the validator and six simulated devices, on any machine.
#   scripts/demo.sh up            build and start everything, then open the dashboard (first time: ~10 min, downloads the model)
#   scripts/demo.sh cheat         add a device that works honestly for 90 s, then cheats: watch it get caught
#   scripts/demo.sh unplug DEVICE cut a device off mid-run (gaming-pc, laptop, raspberry-pi, phone, tablet, pi-zero)
#   scripts/demo.sh plug DEVICE   bring it back
#   scripts/demo.sh logs [NAME]   follow the logs
#   scripts/demo.sh down          stop and remove everything but the downloaded model
# Settings: BLIN_SIM_SCALE=4 makes every device 4x slower (a fanless laptop stays cool longer),
#           BLIN_TESTS=off starts without the validator's automatic questions (also a switch in the Lab),
#           BLIN_ENGINE=off keeps the devices off the Mac's GPU (slower, and more memory),
#           BLIN_WITHOUT=mtp,... switches optimizations off (blin/router.py), BLIN_CPU=cpu-start the faster CPU engine,
#           BLIN_SLOTS=1 runs version 0 (one request per line) to compare, BLIN_NO_BROWSER=1 opens nothing.
set -euo pipefail
cd "$(dirname "$0")/.."
dc() { docker compose -f docker/compose.yml "$@"; }
url="http://localhost:${BLIN_PORT:-8765}"
engine_pid=.localnet/engine.pid engine_log=.localnet/engine.log
stop_engine() {
  if [ -f "$engine_pid" ]; then pkill -P "$(cat "$engine_pid")" 2>/dev/null || true; kill "$(cat "$engine_pid")" 2>/dev/null || true; rm -f "$engine_pid"; fi
}
[ ! -f "$engine_pid" ] || export BLIN_ENGINE="${BLIN_ENGINE:-host.docker.internal:9933}"
docker info >/dev/null 2>&1 || { echo "Docker is not running: start Docker Desktop (or the docker service) first." >&2; exit 1; }

case "${1:-}" in
  up)
    if [ "$(uname)" = Darwin ]; then  # shown on the dashboard: what the six simulated devices really run on
      host="$(system_profiler SPHardwareDataType 2>/dev/null | sed -n 's/ *Model Name: //p'), $(sysctl -n machdep.cpu.brand_string)"
    else host="$(uname -s) computer"; fi
    # containers on a Mac cannot see its GPU: a small program lends it to them (BLIN_ENGINE=off: they use the CPU)
    if [ "$(uname -sm)" = "Darwin arm64" ] && [ -x engines/llamacpp/build/blin-shard ] && [ "${BLIN_ENGINE:-}" != off ]; then
      stop_engine
      nohup uv run python scripts/engine_host.py > "$engine_log" 2>&1 &
      echo $! > "$engine_pid"
      until grep -q "^engine host" "$engine_log"; do kill -0 "$(cat "$engine_pid")" || { cat "$engine_log"; exit 1; }; sleep 0.5; done
      export BLIN_ENGINE=host.docker.internal:9933
    else export BLIN_ENGINE=; fi
    BLIN_HOST="${BLIN_HOST:-$host}" dc up -d --build
    dc --profile cheat rm -sf cheater >/dev/null 2>&1 || true  # the cheater waits, unplugged
    dc --profile cheat create --no-build cheater
    echo "Waiting for the validator..."
    until curl -sf "$url/api/identity" >/dev/null; do sleep 2; done
    echo "Dashboard: $url  (devices are measured, then join their lines within a minute or two)"
    echo "Live shows the network at work. Lab lets you ask your own question, add, change or unplug devices."
    if [ -z "${BLIN_NO_BROWSER:-}" ]; then
      if [ "$(uname)" = Darwin ]; then open "$url/?$(date +%s)"; elif command -v xdg-open >/dev/null; then xdg-open "$url" >/dev/null 2>&1 || true; fi
    fi;;
  cheat) # only tests and audits catch it: switch the validator's test requests on
    curl -sf "$url/api/testing" -H "content-type: application/json" -d '{"on": true}' >/dev/null
    dc --profile cheat up -d --no-deps cheater;;
  unplug) dc stop -t 0 "${2:?which device?}";;
  plug) dc start "${2:?which device?}";;
  logs) shift; dc logs -f --tail 50 "$@";;
  down) dc --profile cheat down --remove-orphans; stop_engine;;
  *) sed -n '2,14p' "$0"; exit 1;;
esac
