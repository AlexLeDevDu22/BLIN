#!/bin/sh
# RTT_MS: delay added to every round trip between this simulated device and the rest of the network
# (a phone on 4G, a laptop on Wi-Fi...). Needs cap_add NET_ADMIN.
set -e
if [ -n "${RTT_MS:-}" ]; then
  if tc qdisc replace dev eth0 root netem delay "${RTT_MS}ms"; then
    echo "network: ${RTT_MS} ms added to every round trip"
  else
    echo "network: delay not simulated (the container needs cap_add NET_ADMIN)"
  fi
fi
exec "$@"
