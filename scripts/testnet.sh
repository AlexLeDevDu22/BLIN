#!/usr/bin/env bash
# BLIN on the public Bittensor testnet (subnet 733), from the owner's Mac: the validator, which also asks its own
# questions, and a public address for the apps and the test clients.
#   scripts/testnet.sh up      start everything, print the dashboard and the public address
#   scripts/testnet.sh pi      start the test client on a Raspberry Pi over SSH (PI=user@host)
#   scripts/testnet.sh logs    follow the logs
#   scripts/testnet.sh down    stop what `up` started, and the Pi's client if PI is set
# Once before: brew install cloudflared && uv run python -m blin.devices
# Settings: PI_MIB: memory the Pi lends (small on purpose, so that the devices need each other).
set -euo pipefail
cd "$(dirname "$0")/.."
export BLIN_NETWORK=test BLIN_NETUID=733 BT_WALLET_PATH="$HOME/.bittensor/wallets"
port=8766 run=.localnet/testnet  # the simulation may be running on 8765
mkdir -p "$run"
start() {  # start NAME COMMAND...: in the background, with its log and its pid
  local name=$1; shift
  nohup "$@" > "$run/$name.log" 2>&1 &
  echo $! > "$run/$name.pid"
}
case "${1:-}" in
  up)
    command -v cloudflared >/dev/null || { echo "First: brew install cloudflared" >&2; exit 1; }
    [ -d "$BT_WALLET_PATH/blin-devices" ] || { echo "First: uv run python -m blin.devices" >&2; exit 1; }
    "$0" down >/dev/null 2>&1 || true
    # no account needed; the address is new each time, the miners and the app read it on chain
    start tunnel cloudflared tunnel --no-autoupdate --url "http://localhost:$port"
    for _ in $(seq 60); do
      url=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$run/tunnel.log" | head -1) && break || sleep 0.5
    done
    [ -n "${url:-}" ] || { cat "$run/tunnel.log"; exit 1; }
    start validator uv run python -m blin.validator --wallet blin-owner --port "$port" --sponsor blin-devices --public-url "$url"
    until curl -sf "http://localhost:$port/api/identity" >/dev/null; do kill -0 "$(cat "$run/validator.pid")" || { cat "$run/validator.log"; exit 1; }; sleep 1; done
    echo "Dashboard: http://localhost:$port"
    echo "This Mac joins with the BLIN app, or in a terminal: uv run blin"
    echo "Public address, on chain for the app and the miners: $url";;
  pi)
    : "${PI:?set PI=user@host}"
    # the Pi joins like anyone: the test client makes its own key there, the validator registers it. No wallet copied.
    # shellcheck disable=SC2029  # PI_MIB is expanded here on purpose
    ssh "$PI" "cd ~/blin/BLIN && { pkill -f '^[^ ]*python[^ ]* -m blin[.]client' || true; } && nohup ~/blin/.venv/bin/python -m blin.client --plain --memory ${PI_MIB:-700} --name 'Raspberry Pi 5' > ~/blin/client.log 2>&1 < /dev/null &"
    echo "The Pi's client is starting: it reads the validator's address on chain. Its log: ~/blin/client.log";;
  logs) tail -n 20 -F "$run"/*.log;;
  down)
    for p in "$run"/*.pid; do
      [ -f "$p" ] || continue
      pkill -P "$(cat "$p")" 2>/dev/null || true; kill "$(cat "$p")" 2>/dev/null || true; rm -f "$p"
    done
    [ -z "${PI:-}" ] || ssh "$PI" "pkill -f '^[^ ]*python[^ ]* -m blin[.]client'" || true;;
  *) sed -n '2,10p' "$0" | cut -c3-; exit 1;;
esac
