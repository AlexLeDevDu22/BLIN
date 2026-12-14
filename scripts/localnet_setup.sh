#!/usr/bin/env bash
# Starts the local Bittensor chain and creates the BLIN dev subnet with
# 1 validator + N miners. LOCALNET ONLY: wallets have no password and live in
# ./.localnet/wallets, never mixed with your real wallets in ~/.bittensor.
set -euo pipefail
cd "$(dirname "$0")/.."

N_MINERS="${N_MINERS:-2}"
IMAGE="ghcr.io/raofoundation/subtensor-localnet:devnet"
export BT_NETWORK=local
export BT_WALLET_PATH="$PWD/.localnet/wallets"
btcli() { uv run btcli "$@"; }

if ! docker ps --format '{{.Names}}' | grep -qx blin_localnet; then
  docker rm -f blin_localnet >/dev/null 2>&1 || true
  docker run -d --name blin_localnet -p 9944:9944 -p 9945:9945 "$IMAGE" >/dev/null
fi
echo "Waiting for the chain..."
for _ in $(seq 1 60); do btcli query is-fast-blocks >/dev/null 2>&1 && break; sleep 2; done

mkw() { [ -d "$BT_WALLET_PATH/$1" ] || btcli wallet create -w "$1" -H "${2:-default}" --no-password -q; }

# Alice: public dev account pre-funded with 1M TAO on every localnet.
[ -d "$BT_WALLET_PATH/alice" ] || btcli wallet regen-coldkey -w alice --no-password -q \
  --seed 0xe5be9a5092b81bca64be81d212e7f2f9eba183bb7a90954f7b76361f6edb5c0a
mkw owner
mkw validator
mkw miner m1
for i in $(seq 2 "$N_MINERS"); do
  [ -f "$BT_WALLET_PATH/miner/hotkeys/m$i" ] || btcli wallet new-hotkey -w miner -H "m$i" -q
done

btcli tx transfer --dest owner --amount-tao 2000 -w alice -y -q
btcli tx transfer --dest validator --amount-tao 1000 -w alice -y -q
btcli tx transfer --dest miner --amount-tao 500 -w alice -y -q

# Create the subnet only once; its netuid is saved in .localnet/netuid.
if [ ! -f .localnet/netuid ]; then
  btcli tx register-subnet -w owner -y
  netuid=$(btcli query subnets --json | python3 -c "import sys,json;d=json.load(sys.stdin);print(max(int(s['netuid']) for s in d))")
  echo "$netuid" > .localnet/netuid
  btcli tx start-call --netuid "$netuid" -w owner -y
fi
NETUID=$(cat .localnet/netuid)

hotkey() { python3 -c "import json;print(json.load(open('$BT_WALLET_PATH/$1/hotkeys/$2'))['ss58Address'])"; }
registered() { btcli query metagraph --netuid "$NETUID" --json | grep -q "$(hotkey "$1" "$2")"; }
register() {
  for _ in $(seq 1 10); do  # localnet MEV shield key is sometimes unset or the tx expires: retry
    registered "$1" "$2" && return 0
    btcli tx burned-register --netuid "$NETUID" -w "$1" -H "$2" -y -q || sleep 4
  done
  registered "$1" "$2" || { echo "ERROR: $1/$2 not registered" >&2; exit 1; }
}

register validator default
# Localnet only (fake TAO, no front-runners): stake unshielded, no slippage guard.
staked() { btcli query metagraph --netuid "$NETUID" --json | python3 -c "import sys,json;m=json.load(sys.stdin);sys.exit(0 if m['total_stake'][m['hotkeys'].index(sys.argv[1])]>0 else 1)" "$(hotkey validator default)"; }
staked || btcli tx add-stake --netuid "$NETUID" -w validator --amount-tao 50 --no-mev-shield --no-slippage-protection -y -q
for i in $(seq 1 "$N_MINERS"); do register miner "m$i"; done

echo "BLIN dev subnet: netuid=$NETUID"
btcli query metagraph --netuid "$NETUID" --json | python3 -c "
import sys,json; m=json.load(sys.stdin)
print({k:m[k] for k in ('hotkeys','validator_permit','total_stake') if k in m})"
