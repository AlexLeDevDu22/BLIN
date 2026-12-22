#!/bin/sh
# Installs the BLIN test client on Linux (a PC, a Raspberry Pi) or macOS:
#   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
# Then:  blin            a live view of your computer on BLIN's test network
#        blin --plain    plain log lines, for a server or a Raspberry Pi over SSH
# It needs git, cmake and a C++ compiler; it installs uv (the Python tool) if it is missing.
# blin updates itself when it starts, and every few hours. Test version: the points have no value.
set -eu
REPO="${BLIN_REPO:-https://github.com/AlexLeDevDu22/BLIN}"
DIR="${BLIN_DIR:-$HOME/.local/share/blin}"
BIN="${BLIN_BIN:-$HOME/.local/bin}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "BLIN needs $1. $2" >&2; exit 1; }; }
if [ "$(uname)" = Darwin ]; then
  need c++ "Install it with: xcode-select --install"
  need cmake "Install it with: brew install cmake"
else
  need c++ "Install it with: sudo apt install build-essential (or your system's package)"
  need cmake "Install it with: sudo apt install cmake (or your system's package)"
fi
need git "Install git first."

LOG="$(mktemp "${TMPDIR:-/tmp}/blin-install.XXXXXX")"
job=""
stop() {  # the job has its own process group: the compilers stop with it
  [ -z "$job" ] || kill -- "-$job" 2>/dev/null || true
  printf '\r\033[K\033[?25hStopped. Run the same command again to go on.\n'
  rm -f "$LOG"
  exit 130
}
# step "what it does" command...: waits with an animation, the time and the progress; the output goes to the log
step() {
  what="$1"; shift
  : > "$LOG"
  if [ -t 1 ]; then
    start="$(date +%s)"; at=""
    trap stop INT TERM
    set -m
    "$@" > "$LOG" 2>&1 < /dev/null &
    job=$!
    set +m
    printf '\033[?25l'
    while kill -0 "$job" 2>/dev/null; do
      # the last "[12/345]" of ninja or "[ 12%]" of make
      at="$(tail -n 5 "$LOG" | sed -n 's/^\[ *\([0-9]*\)\([/%]\)\([0-9]*\)\].*/\1 \2 \3/p' | tail -n 1 | awk '{ printf " %d%%", ($2 == "/" ? 100 * $1 / $3 : $1) }')" || at=""
      for frame in ⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏; do
        t=$(($(date +%s) - start))
        printf '\r\033[K  \033[33m%s\033[0m %s\033[2m%s  %d:%02d\033[0m' "$frame" "$what" "$at" $((t / 60)) $((t % 60))
        sleep 0.1
      done
    done
    ok=0; wait "$job" || ok=$?
    job=""
    trap - INT TERM
    printf '\r\033[K\033[?25h'
    [ "$ok" -ne 0 ] || printf '  \033[32m✓\033[0m %s\n' "$what"
  else
    echo "$what"
    ok=0; "$@" > "$LOG" 2>&1 < /dev/null || ok=$?
  fi
  if [ "$ok" -ne 0 ]; then
    echo "This step failed: $what" >&2
    tail -n 20 "$LOG" >&2
    echo "The whole log: $LOG" >&2
    exit 1
  fi
}

[ -n "${BLIN_UPDATE:-}" ] || echo "Installing the BLIN test client"
if ! command -v uv >/dev/null 2>&1; then
  step "Installing uv, the Python tool BLIN runs with (https://docs.astral.sh/uv)" sh -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
  PATH="$HOME/.local/bin:$PATH"
fi
UV="$(command -v uv)" || { echo "uv did not install: see $LOG" >&2; exit 1; }

if [ -d "$DIR/.git" ]; then
  step "Updating BLIN in $DIR" git -C "$DIR" pull -q --ff-only
else
  step "Downloading BLIN into $DIR" git clone -q --depth 1 "$REPO" "$DIR"
fi
cd "$DIR"
step "Building the engine (a few minutes, once)" scripts/build_engine.sh
step "Installing the Python packages" "$UV" sync -q
rm -f "$LOG"
sed -n 's/^version = "\([^"]*\)".*/\1/p' pyproject.toml > .git/blin-version  # complete: from now on, blin updates itself
[ -z "${BLIN_UPDATE:-}" ] || exit 0  # started by blin itself

mkdir -p "$BIN"
cat > "$BIN/blin" <<EOF
#!/bin/sh
UV="$UV" exec "$DIR/.venv/bin/blin" "\$@"
EOF
chmod +x "$BIN/blin"
echo
echo "The BLIN test client $(cat .git/blin-version) is installed. Start it with: blin   (on a server or a Raspberry Pi: blin --plain)"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "First add $BIN to your PATH: export PATH=\"$BIN:\$PATH\"";;
esac
