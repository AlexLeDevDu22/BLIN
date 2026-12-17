#!/usr/bin/env bash
# BLIN on the public Bittensor testnet (subnet 733), from the owner's Mac: the validator, which also asks its own
# questions, a public address for the iPhones, and this Mac as a miner.
#   scripts/testnet.sh up      start everything, print the dashboard and the public address
#   scripts/testnet.sh pi      start the Raspberry Pi's miner over SSH (PI=user@host)
#   scripts/testnet.sh logs    follow the logs
#   scripts/testnet.sh down    stop what `up` started, and the Pi's miner if PI is set
# Once before: brew install cloudflared && uv run python -m blin.devices
# Settings: MAC_MIB, PI_MIB: memory each device lends (small on purpose, so that they need each other).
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
    start mac uv run python -m blin.miner --wallet blin-devices --hotkey mac --label "MacBook Air" --mem-mib "${MAC_MIB:-700}" --validator "ws://localhost:$port/ws"
    echo "Dashboard: http://localhost:$port"
    echo "Public address, on chain for the app and the miners: $url";;
  pi)
    : "${PI:?set PI=user@host}"
    key="$BT_WALLET_PATH/blin-devices"
    ssh "$PI" 'mkdir -p -m 700 ~/.bittensor/wallets/blin-devices/hotkeys'
    scp -q "$key/hotkeys/pi" "$PI:.bittensor/wallets/blin-devices/hotkeys/"  # this hotkey only, never the coldkey
    scp -q "$key/coldkeypub.txt" "$PI:.bittensor/wallets/blin-devices/"
    # shellcheck disable=SC2029  # PI_MIB is expanded here on purpose
    ssh "$PI" "cd ~/blin/BLIN && { pkill -f 'blin[.]miner' || true; } && BLIN_NETWORK=test BLIN_NETUID=733 BT_WALLET_PATH=\$HOME/.bittensor/wallets nohup ~/blin/.venv/bin/python -m blin.miner --wallet blin-devices --hotkey pi --label 'Raspberry Pi 5' --mem-mib ${PI_MIB:-700} > ~/blin/miner.log 2>&1 < /dev/null &"
    echo "The Pi's miner is starting: it reads the validator's address on chain.";;
  logs) tail -n 20 -F "$run"/*.log;;
  down)
    for p in "$run"/*.pid; do
      [ -f "$p" ] || continue
      pkill -P "$(cat "$p")" 2>/dev/null || true; kill "$(cat "$p")" 2>/dev/null || true; rm -f "$p"
    done
    [ -z "${PI:-}" ] || ssh "$PI" "pkill -f 'blin[.]miner'" || true;;
  *) sed -n '2,10p' "$0" | cut -c3-; exit 1;;
esac
