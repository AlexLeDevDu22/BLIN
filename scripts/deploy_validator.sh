#!/bin/sh
# Puts the validator of the testnet on a rented server, next to the website (site/deploy.sh first):
#   scripts/deploy_validator.sh user@server docker_network https://address.of.the.site
# The wallets are never copied by this script. In /opt/blin-validator/wallets there: the hotkey of blin-owner with its two
# coldkeypub/hotkey public files, never its coldkey, and blin-devices, which holds test tokens only.
set -eu
cd "$(dirname "$0")/.."
host=${1:?user@server} network=${2:?docker network} url=${3:?https address}
ssh "$host" 'sudo install -d -o "$(id -un)" /opt/blin-validator /opt/blin-validator/source && sudo install -d -m 700 -o "$(id -un)" /opt/blin-validator/wallets /opt/blin-validator/state /opt/blin-validator/models'
git ls-files -z blin docker engines scripts pyproject.toml uv.lock README.md .dockerignore | rsync -tLz --from0 --files-from=- . "$host:/opt/blin-validator/source/"
rsync -t docker/validator.yml "$host:/opt/blin-validator/compose.yml"
# the build takes what the other services leave
ssh "$host" "cd /opt/blin-validator && printf 'FRONT_NETWORK=%s\nPUBLIC_URL=%s\n' '$network' '$url' > .env &&
  { sudo docker buildx inspect blin >/dev/null 2>&1 || sudo docker buildx create --name blin --driver docker-container --driver-opt cpu-shares=128,memory=1800m >/dev/null; } &&
  sudo docker buildx build --builder blin --load -q -t blin:server -f source/docker/Dockerfile source && sudo docker buildx rm blin &&
  if [ -d wallets/blin-owner/hotkeys ]; then sudo docker compose up -d; else echo 'Now the wallets, then: docker compose up -d'; fi"
