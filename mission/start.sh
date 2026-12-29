#!/bin/sh
# Lends this computer to a mission of BLIN, until the pilot, Ctrl-C or the end of the session removes everything from it.
#   sh /run/media/*/*/start.sh        from the USB key, which can leave as soon as the script says so (Fedora; on Ubuntu: /media/*/*/start.sh)
#   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/mission/start.sh | sh -s CODE     without the key
#   sh start.sh clean                 deletes what a computer that was switched off may have kept
# Nothing to install, no administrator, nothing in the home folder: all is in one folder of the computer's own disk.
set -eu

main() {
  key=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || key=/nowhere
  me=$(id -un) mark=blin-mission-$(id -u)
  clean=; [ "${1:-}" != clean ] || clean=1

  # the folders of this computer where one can write: not the home folder, small and shared, nor a disk of the network, nor the memory
  disk='' most=0
  link=; [ ! -L "$HOME/goinfre" ] || link=$HOME/goinfre  # a shortcut to the disk, in some schools
  for d in ${BLIN_DISK:-"/goinfre/$me" $link /goinfre /var/tmp /tmp "/scratch/$me" /scratch}; do
    [ -d "$d" ] && [ -w "$d" ] || continue
    d=$(cd "$d" && pwd -P)
    if [ -d "$d/$mark" ] && [ -O "$d/$mark" ]; then  # of a mission that ended badly, or one that runs
      if pid=$(cat "$d/$mark/pid" 2>/dev/null) && kill -0 "$pid" 2>/dev/null && [ -z "$clean" ]; then
        echo "BLIN already runs on this computer."; exit 0
      fi
      if [ -n "${pid:-}" ] && kill "$pid" 2>/dev/null; then  # it cleans behind itself
        for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do ! kill -0 "$pid" 2>/dev/null || sleep 1; done
      fi
      rm -rf "${d:?}/$mark"; echo "Removed an older folder: $d/$mark"
    fi
    case $(stat -f -c %T "$d" 2>/dev/null || echo unknown) in tmpfs|ramfs|nfs*|cifs|smb*|fuse*) continue;; esac
    room=$(df -Pk "$d" | awk 'NR == 2 { print int($4 / 1024) }')
    [ "$room" -gt "$most" ] || continue
    try=$d/$mark.sh  # some disks refuse to run programs
    { printf '#!/bin/sh\n' > "$try" && chmod 700 "$try" && "$try"; } 2>/dev/null && most=$room disk=$d
    rm -f "$try"
  done
  [ -z "$clean" ] || { echo "Nothing of BLIN is left on this computer."; exit 0; }
  [ -n "$disk" ] && [ "$most" -gt 3000 ] || { echo "No folder with 3 GB free on this computer's own disk. Give one: BLIN_DISK=/some/folder sh start.sh" >&2; exit 1; }

  [ "$(uname -s)" = Linux ] || { echo "This kit is for Linux. On a Mac, from the project: uv run python -m mission.agent --code CODE" >&2; exit 1; }
  arch=$(uname -m)
  [ "$arch" != x86_64 ] || grep -q avx2 /proc/cpuinfo || { echo "This processor is too old for this kit (no AVX2)." >&2; exit 1; }
  code=${1:-$(cat "$key/code" 2>/dev/null || true)}
  [ -n "$code" ] || { echo "The code of the mission is missing: the file \`code\`, next to this script." >&2; exit 1; }

  home=$disk/$mark kit=kit-linux-$arch.tar.gz
  (umask 077; mkdir "$home")
  trap 'rm -rf "$home"' EXIT INT TERM HUP
  if [ -f "$key/$kit" ]; then
    echo "Copying BLIN to $home ..."
    tar -xzf "$key/$kit" -C "$home"
  else
    url=${BLIN_KIT:-https://github.com/AlexLeDevDu22/BLIN/releases/download/mission-kit}/$kit
    echo "Downloading BLIN to $home ..."
    if command -v curl >/dev/null; then curl -fsSL "$url" | tar -xz -C "$home"; else wget -qO- "$url" | tar -xz -C "$home"; fi
    [ -d "$home/app" ] || { echo "The download failed: $url" >&2; exit 1; }
  fi
  cd "$home"  # nothing holds the key any more
  mkdir -p models tmp home
  echo $$ > pid
  # whatever ends the program, even by force, its folder goes: the end of a session kills everything it can
  # shellcheck disable=SC2016  # its folder comes by the environment: a command line that names it is a program to stop
  watch='trap "" HUP INT TERM; cd /
    while kill -0 "$BLIN_PID" 2>/dev/null; do sleep 1; done
    for p in /proc/[0-9]*; do ! grep -qs "$BLIN_HOME/" "$p/cmdline" || kill -9 "${p#/proc/}" 2>/dev/null; done
    sleep 1; rm -rf "$BLIN_HOME"'
  BLIN_PID=$$ BLIN_HOME=$home setsid sh -c "$watch" >/dev/null 2>&1 </dev/null &
  trap - EXIT INT TERM HUP
  printf '\n  \033[1;32mYou can take the key out.\033[0m\n\n'
  sleep "${BLIN_PAUSE:-3}"
  export BLIN_MODELS="$home/models" TMPDIR="$home/tmp" XDG_CACHE_HOME="$home/home/.cache" HF_HOME="$home/home/.hf" BT_WALLET_PATH="$home/home/wallets" \
    PYTHONPATH="$home/app" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_DISABLE_TELEMETRY=1 BLIN_NETUID=733 BLIN_CODE="$code"
  SSL_CERT_FILE=$(ls "$home"/python/lib/python3*/site-packages/certifi/cacert.pem); export SSL_CERT_FILE
  export XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"  # to ask the desktop not to fall asleep; nothing else of the home folder is used
  HOME=$home/home exec "$home/python/bin/python3" -m mission.agent --home "$home"
}
main "$@"
exit
