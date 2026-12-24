#!/usr/bin/env bash
# BLIN on the public Bittensor testnet (subnet 733), from a Mac or a Raspberry Pi: the validator, which also asks its own
# questions, and a public address for the apps and the test clients.
#   scripts/testnet.sh up         start everything, print the dashboard and the public address
#   scripts/testnet.sh local      three clients on this computer, on its slow cores: a line of devices when nobody else is there
#   scripts/testnet.sh pi         start the test client on a Raspberry Pi over SSH (PI=user@host)
#   scripts/testnet.sh day        a day in the life of a network, after `up` and `local`: a device leaves for an hour, a cheater
#                                 comes, the validator restarts. history.jsonl keeps a line a minute, day.log what was done
#   scripts/testnet.sh logs       follow the logs
#   scripts/testnet.sh stop NAME  stop one of them (validator, client-1...); restart brings the validator back
#   scripts/testnet.sh down       stop everything, and the Pi's client if PI is set
# Once before: brew install cloudflared && uv run python -m blin.devices
# Settings: PI_MIB: memory the Pi lends (small on purpose, so that the devices need each other). HOUR: seconds in an hour of `day`.
#   PYTHON: the Python to use where uv is not installed. MODEL: another model than the small one, owner/repository/file.gguf.
set -euo pipefail
cd "$(dirname "$0")/.."
me=$PWD/scripts/testnet.sh
export BLIN_NETWORK=test BLIN_NETUID=733 BT_WALLET_PATH="$HOME/.bittensor/wallets"
port=8766 run=.localnet/testnet  # the simulation may be running on 8765
mkdir -p "$run"
python=(uv run python); [ -z "${PYTHON:-}" ] || python=("$PYTHON")
# a Pi has four cores in all, and threads that wait keep theirs busy: one for each device there
if [ "$(uname)" = Darwin ]; then slow=(taskpolicy -c background) here="MacBook Air"; else slow=(nice -n 5) here="Raspberry Pi 5"; fi
start() {  # start NAME COMMAND...: in the background, with its log and its pid, unless it runs already
  local name=$1; shift
  ! kill -0 "$(cat "$run/$name.pid" 2>/dev/null)" 2>/dev/null || return 0
  nohup "$@" >> "$run/$name.log" 2>&1 &
  echo $! > "$run/$name.pid"
}
stop() {
  for name; do
    [ -f "$run/$name.pid" ] || continue
    pkill -P "$(cat "$run/$name.pid")" 2>/dev/null || true; kill "$(cat "$run/$name.pid")" 2>/dev/null || true; rm -f "$run/$name.pid"
  done
}
validator() {
  start validator "${python[@]}" -m blin.validator --wallet blin-owner --port "$port" --sponsor blin-devices --public-url "$(url)" ${MODEL:+--model "$MODEL"}
  until curl -sf "http://localhost:$port/api/identity" >/dev/null; do kill -0 "$(cat "$run/validator.pid")" || { tail "$run/validator.log"; exit 1; }; sleep 1; done
}
tunnel() {  # no account needed; the address is new each time, the miners and the app read it on chain
  start tunnel cloudflared tunnel --no-autoupdate --url "http://localhost:$port"
  for _ in $(seq 60); do [ -z "$(url)" ] || return 0; sleep 0.5; done
  cat "$run/tunnel.log"; exit 1
}
url() { grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$run/tunnel.log" 2>/dev/null | head -1; }
case "${1:-}" in
  up)
    command -v cloudflared >/dev/null || { echo "First: brew install cloudflared" >&2; exit 1; }
    [ -d "$BT_WALLET_PATH/blin-devices" ] || { echo "First: uv run python -m blin.devices" >&2; exit 1; }
    PI='' "$me" down
    mkdir -p "$run/before" && mv -f "$run"/*.log "$run/before" 2>/dev/null || true
    tunnel
    validator
    start keep "$me" keep
    start history "${python[@]}" scripts/testnet_log.py "http://localhost:$port" "$run/history.jsonl"
    ! command -v caffeinate >/dev/null || start awake caffeinate -is  # a Mac with its lid open does not fall asleep
    echo "Dashboard: http://localhost:$port"
    echo "This Mac joins with the BLIN app, or in a terminal: uv run blin"
    echo "Public address, on chain for the app and the miners: $(url)";;
  restart) stop validator; sleep 2; validator;;
  keep)  # started by `up`: Cloudflare forgets the address of a Mac that slept for an hour. The validator writes a new one on chain
    while sleep 60; do
      [ -z "$(url)" ] || grep -q "Tunnel not found" "$run/tunnel.log" || continue
      stop tunnel; rm -f "$run/tunnel.log"
      (tunnel) && "$me" restart && echo "$(date) new address: $(url)"
    done;;
  local)  # none can hold the model alone, any two can: one may leave
    for n in 1 2 3; do
      BLIN_HOME="$PWD/$run/client-$n" start "client-$n" "${slow[@]}" "${python[@]}" -m blin.client \
        --plain --cpu --threads "$([ "$(uname)" = Darwin ] && echo "$n" || echo 1)" --memory $((900 + 100 * n)) \
        --name "$([ "$(uname)" = Darwin ] && echo "$here, $n of its cores" || echo "$here, core $n")"
    done
    echo "Their logs: $run/client-1.log, 2 and 3";;
  pi)
    : "${PI:?set PI=user@host}"
    # the Pi joins like anyone: the test client makes its own key there, the validator registers it. No wallet copied.
    # shellcheck disable=SC2029  # PI_MIB is expanded here on purpose
    ssh "$PI" "cd ~/blin/BLIN && { pkill -f '^[^ ]*python[^ ]* -m blin[.]client' || true; } && nohup ~/blin/.venv/bin/python -m blin.client --plain --memory ${PI_MIB:-700} --name 'Raspberry Pi 5' > ~/blin/client.log 2>&1 < /dev/null &"
    echo "The Pi's client is starting: it reads the validator's address on chain. Its log: ~/blin/client.log";;
  day)
    [ -n "${2:-}" ] || { start day "$me" day now; echo "Until this time tomorrow: $run/day.log"; exit 0; }
    after() { sleep $(($1 * ${HOUR:-3600})); shift; echo "$(date +%s) $*"; }
    after 0 "the day begins"
    after 4 "a device leaves"; "$me" stop client-2
    after 1 "it comes back"; "$me" local
    after 3 "a cheater joins: honest for an hour, then it makes its work up"
    start cheater "${slow[@]}" "${python[@]}" -m blin.miner --wallet blin-devices --hotkey pi --label cheater \
      --cpu --threads "$([ "$(uname)" = Darwin ] && echo 2 || echo 1)" --mem-mib 1100 --cheat "${HOUR:-3600}"
    after 4 "the cheater is unplugged"; "$me" stop cheater
    after 2 "the validator restarts"; "$me" restart
    after 10 "the day ends"
    exit 0;;  # bash reads this file as it goes: tomorrow, what follows may have changed
  logs) tail -n 20 -F "$run"/*.log;;
  stop) stop "${2:?which one?}";;
  down)
    for p in "$run"/*.pid; do [ ! -f "$p" ] || stop "$(basename "$p" .pid)"; done
    [ -z "${PI:-}" ] || ssh "$PI" "pkill -f '^[^ ]*python[^ ]* -m blin[.]client'" || true;;
  *) sed -n '2,14p' "$me" | cut -c3-; exit 1;;
esac
