#!/bin/sh
# Publishes the website:  site/deploy.sh user@server docker_network
#
# It lives in /opt/blin there, in its own container. The Caddy that holds the certificates of the server needs this, once:
#
#   blin.garinio.com {
#       encode zstd gzip
#       reverse_proxy blin-site:80
#   }
set -eu
cd "$(dirname "$0")"
host=${1:?user@server} network=${2:?docker network}
ssh "$host" 'sudo install -d -o "$(id -un)" /opt/blin /opt/blin/public'
rsync -rtLz --delete --exclude /blin.mp4 --exclude /blin-phone.mp4 --exclude /m public/ "$host:/opt/blin/public/"
# the long film is not in the repository (demo-video/)
[ ! -f ../demo-video/blin-pitch-light.mp4 ] || rsync -t --partial ../demo-video/blin-pitch-light.mp4 "$host:/opt/blin/public/blin.mp4"
[ ! -f ../demo-video/blin-pitch-phone.mp4 ] || rsync -t --partial ../demo-video/blin-pitch-phone.mp4 "$host:/opt/blin/public/blin-phone.mp4"
rsync -t Caddyfile compose.yml "$host:/opt/blin/"
ssh "$host" "cd /opt/blin && echo FRONT_NETWORK=$network > .env && sudo docker compose up -d --force-recreate && sudo docker ps --filter name=blin-site"
