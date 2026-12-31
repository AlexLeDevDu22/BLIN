#!/usr/bin/env bash
# A mission on one Linux computer with Docker: each container is a computer of the school (IMAGE, no tool, no administrator, a home folder of 5 MB, a disk of
# its own; the last one in another network), started from its own copy of the USB key, which is taken out at once. At the end nothing may be left in any of them.
# With CLOSED=1, a firewall lets nobody call any of them, not even the pilot.
#   IMAGE=fedora mission/rehearse.sh DIR_WITH_THE_KITS [options of the pilot]
set -euo pipefail
cd "$(dirname "$0")/.."
kits=$(cd "$1" && pwd); shift
n=${COMPUTERS:-7} mem=${MEMORY:-3200m} t=$(mktemp -d) image=${IMAGE:-ubuntu:22.04} usb=/media
case $image in fedora*) usb=/run/media;; esac  # where the desktop shows a key
export BLIN_MISSION=$t/mission PYTHONPATH=.
mkdir -p "$BLIN_MISSION" "$t/key"
BLIN_KIT=$kits mission/key.sh "$t/key" >/dev/null
for net in blin-mission blin-far; do  # the second: a computer that is elsewhere
  docker network create -o com.docker.network.bridge.name=$net -o com.docker.network.bridge.enable_icc=$([ -n "${CLOSED:-}" ] && echo false || echo true) $net >/dev/null
  [ -z "${CLOSED:-}" ] || sudo iptables -I OUTPUT -o $net -m conntrack --ctstate NEW -j DROP
done
end() { docker rm -fv $(docker ps -aqf name=blin-pc) >/dev/null 2>&1 || true; docker network rm blin-mission blin-far >/dev/null 2>&1 || true; kill "$pilot" 2>/dev/null || true; }
trap end EXIT
uv run python -m mission.pilot --plain --yes --local --expect "$n" "$@" > "$t/pilot.log" 2>&1 & pilot=$!
c=0  # each has a core of its own: programs that share one wait for each other
computer() {  # NUMBER COMMAND: its folder of the key is its own, so that it can be taken out. The first has a terminal, where it draws its screen
  local net=blin-mission gate; [ "$1" != "$n" ] || net=blin-far
  gate=$(docker network inspect $net -f '{{(index .IPAM.Config 0).Gateway}}')
  mkdir -p "$t/key-$1"; cp "$t"/key/* "$t/key-$1/"; chmod -R a+rX "$t/key-$1"
  docker run -d $([ "$1" != 1 ] || echo -t) --name "blin-pc$1" --hostname "pc$1" --network $net --init --memory "$mem" --cpuset-cpus $((c++ % $(nproc))) --user 1234:1234 -e HOME=/home/me --tmpfs /home/me:size=5m,mode=777 \
    --tmpfs /tmp:size=5m,mode=1777 --tmpfs /var/tmp:size=5m,mode=1777 -v /goinfre -v "$t/key-$1:$usb/me/BLIN:ro" -e BLIN_AT="http://$gate:8790" "$image" sh -c "$2" >/dev/null
}
docker run --rm "$image" true  # the image is here before the clock starts
docker build -q -t blin-pc - >/dev/null <<EOF
FROM $image
RUN mkdir -p /goinfre $usb/me && chmod 1777 /goinfre
EOF
image=blin-pc
for i in $(seq "$n"); do computer "$i" "sh $usb/*/*/start.sh"'; echo "exit $?"; ls -A /goinfre /home/me; sleep 600'; done
computer lost "sh $usb/*/*/start.sh; sleep 600" # its session ends by force, below
for i in $(seq "$n") lost; do
  until grep -q "take the key out" <<< "$(docker logs "blin-pc$i" 2>&1)"; do  # not a pipe: grep stops at once, and a long log would then count as an error
    sleep 0.5; docker inspect -f '{{.State.Running}}' "blin-pc$i" | grep -q true || { docker logs "blin-pc$i"; exit 1; }; done
  rm -rf "$t/key-$i"/*
done
echo "all the keys are out"
sleep 5
docker exec blin-pclost sh -c 'kill -9 $(cat /goinfre/blin-mission-1234/pid)'
for s in $(seq 30); do
  sleep 1
  left=$(docker exec blin-pclost sh -c 'ls -A /goinfre; ls /proc | grep -E "^[0-9]+$" | while read p; do cat /proc/$p/cmdline 2>/dev/null | tr "\0" " " | grep "goinfre/blin-[m]ission"; done; true')
  [ -n "$left" ] || break
done
[ -z "$left" ] || { echo "WRONG: 30 s after a session killed by force: $left"; exit 1; }
echo "ok    a session killed by force: the program and its files are gone in $s s"
tail -f "$t/pilot.log" & look=$!
wait "$pilot" || true
sleep 3; kill $look
grep "did not join" "$t/pilot.log" && docker logs "blin-pc$n" 2>&1 | tail -15
bad=0
drawn=$(docker logs blin-pc1 2>&1)
for words in "What these computers can run together" "checks passed\|tokens per second"; do
  grep -q "$words" <<< "$drawn" || { echo "WRONG: the screen of pc1 never shows: $words"; bad=1; }
done
[ "$bad" = 1 ] || echo "ok    the screen of a computer is drawn by the kit"
for i in $(seq "$n"); do
  said=$(docker logs "blin-pc$i" 2>&1 | tail -4)
  grep -q "exit 0" <<< "$said" || { echo "WRONG: pc$i: $said"; bad=1; }
  left=$(docker exec "blin-pc$i" sh -c 'ls -A /goinfre /home/me /tmp /var/tmp | grep -v ":$" | grep . ; true')
  [ -z "$left" ] || { echo "WRONG: pc$i keeps $left"; bad=1; }
  files=$(docker diff "blin-pc$i" | grep -vE '^C |/media|^A /home/me$|/docker-init$' || true)
  [ -z "$files" ] || { echo "WRONG: pc$i was changed: $files"; bad=1; }
done
[ "$bad" = 0 ] && echo "ok    $n computers: every one says it is clean, and is"
cat "$BLIN_MISSION"/*/report.md
[ -z "${RESULTS:-}" ] || cp -r "$BLIN_MISSION"/20* "$RESULTS"
uv run python - "$BLIN_MISSION" "$n" "$@" <<'EOF'
import json, os, pathlib, sys
d = json.loads(next(pathlib.Path(sys.argv[1]).glob("20*/results.json")).read_text())
m = d["models"][0]
for x in d["models"]:
    assert x["ok"] and not x.get("errors"), x
    assert x["audits"]["passed"] == x["audits"]["machines"] >= sum(x["lines"]) - 1 and not x["audits"]["failed"], (x["lines"], x["audits"])
    assert x["receipt"]["passed"] == x["receipt"]["machines"] in x["lines"], x["receipt"]
assert "--small" in sys.argv or len(d["models"]) > 1, "no larger model was tried"
assert len(m["lines"]) > 1 and m["cut"].get("moved") and m["cut"]["right_next_word"], (m["lines"], m["cut"])
assert m["cheat"]["caught"] and not m["cheat"]["others_accused"], m["cheat"]
assert d["links"]["open"] < d["links"]["tried"] and m["machines"] == int(sys.argv[2]) - 1, "the computer that is elsewhere did not come in through the pilot"
assert "CLOSED" not in os.environ or not d["links"]["open"], "the firewall of the rehearsal lets somebody in"
assert d["cleaned"]["to_check"] <= 1, d["cleaned"]  # the one that was killed
print("ok    answers, a machine unplugged, every machine checked, an answer with its receipt, the cheater caught")
EOF
exit $bad
