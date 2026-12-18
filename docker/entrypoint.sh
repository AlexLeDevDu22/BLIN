#!/bin/sh
# RTT_MS: delay added to every round trip between this simulated device and the rest of the network
# (a phone on 4G, a laptop on Wi-Fi...). UP_MBIT: its upload speed, the slow side of a home connection.
# Both need cap_add NET_ADMIN.
set -e
if [ -n "${RTT_MS:-}" ]; then
  engine=$(getent ahostsv4 "${BLIN_ENGINE%%:*}" | awk 'NR == 1 {print $1}')  # its own GPU, lent by the host: no delay
  if tc qdisc replace dev eth0 root handle 1: prio priomap 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 &&
     tc qdisc replace dev eth0 parent 1:2 netem delay "${RTT_MS}ms" ${UP_MBIT:+rate "${UP_MBIT}mbit"} &&
     { [ -z "$engine" ] || tc filter replace dev eth0 parent 1: protocol ip prio 1 u32 match ip dst "$engine/32" flowid 1:1; }; then
    echo "network: ${RTT_MS} ms added to every round trip${UP_MBIT:+, upload ${UP_MBIT} Mbit/s}"
  else
    echo "network: delay not simulated (the container needs cap_add NET_ADMIN)"
  fi
fi
exec "$@"
