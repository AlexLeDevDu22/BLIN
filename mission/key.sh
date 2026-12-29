#!/usr/bin/env bash
# Prepares the USB key of a mission, from the Mac:  mission/key.sh /Volumes/NAME
# The key needs 1 GB free, in ExFAT or MS-DOS (FAT32): a Linux computer does not read the format of the Mac. Its other files stay.
set -euo pipefail
cd "$(dirname "$0")/.."
to=${1:?the key, such as /Volumes/BLIN}
home=${BLIN_MISSION:-.localnet/mission} from=${BLIN_KIT:-https://github.com/AlexLeDevDu22/BLIN/releases/download/mission-kit}
[ -d "$to" ] || { echo "$to is not there" >&2; exit 1; }
if [ "$(uname)" = Darwin ] && kind=$(diskutil info "$to" 2>/dev/null | sed -n 's/.*Type (Bundle): *//p') && [ -n "$kind" ]; then
  case $kind in exfat|msdos) ;; *) echo "$to is in the format \"$kind\", which Linux does not read. In Disk Utility, erase the key in ExFAT (this deletes what is on it), then run this again." >&2; exit 1;; esac
fi
mkdir -p "$home"
[ -f "$home/code" ] || (umask 077; .venv/bin/python -c "import secrets; print(secrets.token_hex(10))" > "$home/code")
for arch in x86_64 aarch64; do
  kit=kit-linux-$arch.tar.gz
  echo "$kit"
  case $from in http*) curl -fL --progress-bar "$from/$kit" -o "$home/$kit.new" && curl -fsSL "$from/$kit.sha256" -o "$home/$kit.sha256";; *) cp "$from/$kit" "$home/$kit.new"; cp "$from/$kit.sha256" "$home/";; esac
  [ "$(shasum -a 256 "$home/$kit.new" | cut -d' ' -f1)" = "$(cut -d' ' -f1 "$home/$kit.sha256")" ] || { echo "$kit arrived damaged: run this again" >&2; exit 1; }
  mv "$home/$kit.new" "$home/$kit"
  cp "$home/$kit" "$to/$kit"
  cmp "$home/$kit" "$to/$kit"
done
cp mission/start.sh "$home/code" "$to/"
sync
echo
echo "The key is ready. On each computer, in a terminal:   sh /run/media/*/*/start.sh      (Ubuntu, Raspberry Pi: sh /media/*/*/start.sh)"
echo "Without the key:   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/mission/start.sh | sh -s $(cat "$home/code")"
