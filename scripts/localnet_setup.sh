#!/usr/bin/env bash
# Starts the local Bittensor chain and creates the BLIN dev subnet with 1 validator + N miners.
# LOCALNET ONLY: wallets have no password and live in ./.localnet/wallets, never mixed with your
# real wallets in ~/.bittensor. Runs on the host, or inside docker compose (BT_NETWORK=ws://chain:9944).
set -euo pipefail
cd "$(dirname "$0")/.."

N_MINERS="${N_MINERS:-2}"
IMAGE="ghcr.io/raofoundation/subtensor-localnet:devnet"
export BT_NETWORK="${BT_NETWORK:-local}"
export BT_WALLET_PATH="${BT_WALLET_PATH:-$PWD/.localnet/wallets}"
mkdir -p .localnet
if [ -z "${BLIN_IN_DOCKER:-}" ]; then btcli() { uv run btcli "$@"; }; py() { uv run python "$@"; }
else py() { python "$@"; }; fi

if [ "$BT_NETWORK" = local ]; then  # in docker compose the chain is a service of its own
  if ! docker ps --format '{{.Names}}' | grep -qx blin_localnet; then
    docker rm -f blin_localnet >/dev/null 2>&1 || true
    # one node, the dev chain's only block author: the image's default runs three, ~6 GB of memory
    docker run -d --name blin_localnet -p 9944:9944 --entrypoint /target/fast-runtime/release/node-subtensor \
      "$IMAGE" --chain dev --one --validator --force-authoring --tmp --unsafe-force-node-key-generation \
      --unsafe-rpc-external --rpc-cors all --rpc-port 9944 >/dev/null
  fi
fi
echo "Waiting for the chain..."
for _ in $(seq 1 90); do btcli query is-fast-blocks >/dev/null 2>&1 && break; sleep 2; done

# Localnet only (fake TAO, no front-runners): no MEV shield, whose encrypted transactions a one-node
# chain often lets expire.
tx() { btcli tx "$@" --no-mev-shield; }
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

# Alice holds the local chain's sudo key. Each subnet epoch lasts 10 blocks here, and settings are frozen
# for the last 10 blocks of an epoch, so almost always: lift the freeze (localnet only).
root() { btcli call "$1" --args "$2" --sudo -w alice -y -q --no-mev-shield; }
root AdminUtils.sudo_set_admin_freeze_window '{"window": 0}'

tx transfer --dest owner --amount-tao 2000 -w alice -y -q
tx transfer --dest validator --amount-tao 1000 -w alice -y -q
tx transfer --dest miner --amount-tao 10 -w alice -y -q  # it pays for the phones that join

# A fresh chain has forgotten the subnet of a previous run: create it again.
subnet_exists() { btcli query subnets --json | python3 -c "import sys,json;n=int(sys.argv[1]);sys.exit(0 if any(int(s['netuid'])==n for s in json.load(sys.stdin)) else 1)" "$1"; }
if [ -f .localnet/netuid ] && ! subnet_exists "$(cat .localnet/netuid)"; then rm .localnet/netuid; fi
if [ ! -f .localnet/netuid ]; then
  tx register-subnet -w owner -y
  netuid=$(btcli query subnets --json | python3 -c "import sys,json;d=json.load(sys.stdin);print(max(int(s['netuid']) for s in d))")
  echo "$netuid" > .localnet/netuid
  tx start-call --netuid "$netuid" -w owner -y
fi
NETUID=$(cat .localnet/netuid)
# Neurons register by proof of work (free, unshielded), with an easy proof: a proof is only valid for
# 5 blocks, 1.25 s on this chain, too short at the default difficulty.
root AdminUtils.sudo_set_network_pow_registration_allowed "{\"netuid\": $NETUID, \"registration_allowed\": true}"
root AdminUtils.sudo_set_min_difficulty "{\"netuid\": $NETUID, \"min_difficulty\": 10000}"
root AdminUtils.sudo_set_difficulty "{\"netuid\": $NETUID, \"difficulty\": 10000}"
# A phone pays its registration. On a new chain the price falls by half every 10 blocks here, so that it soon is one
# that the validator accepts (MAX_BURN, blin/devices.py): at the default pace a phone was refused for 10 minutes.
root AdminUtils.sudo_set_burn_half_life "{\"netuid\": $NETUID, \"burn_half_life\": 10}"
# Hidden weights are opened with public random draws (drand) that the chain reads on the internet, and gives up on a slow
# connection: they then never show. Nobody copies weights here, so they are written in clear. The testnet hides them.
root AdminUtils.sudo_set_commit_reveal_weights_enabled "{\"netuid\": $NETUID, \"enabled\": false}"

hotkey() { python3 -c "import json;print(json.load(open('$BT_WALLET_PATH/$1/hotkeys/$2'))['ss58Address'])"; }
registered() { btcli query metagraph --netuid "$NETUID" --json | grep -q "$(hotkey "$1" "$2")"; }
register() {
  for _ in $(seq 1 10); do  # a proof goes stale after a few fast blocks: retry
    registered "$1" "$2" && return 0
    py scripts/pow_register.py "$NETUID" "$1" "$2" || sleep 2
  done
  registered "$1" "$2" || { echo "ERROR: $1/$2 not registered" >&2; exit 1; }
}

register validator default
# Localnet only (fake TAO): no slippage guard.
staked() { btcli query metagraph --netuid "$NETUID" --json | python3 -c "import sys,json;m=json.load(sys.stdin);sys.exit(0 if m['total_stake'][m['hotkeys'].index(sys.argv[1])]>0 else 1)" "$(hotkey validator default)"; }
staked || tx add-stake --netuid "$NETUID" -w validator --amount-tao 50 --no-slippage-protection -y -q
for i in $(seq 1 "$N_MINERS"); do register miner "m$i"; done

echo "BLIN dev subnet: netuid=$NETUID"
btcli query metagraph --netuid "$NETUID" --json | python3 -c "
import sys,json; m=json.load(sys.stdin)
print({k:m[k] for k in ('hotkeys','validator_permit','total_stake') if k in m})"
