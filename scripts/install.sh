#!/bin/sh
# Installs the BLIN test client on Linux (a PC, a Raspberry Pi) or macOS:
#   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
# Then:  blin            a live view of your computer on BLIN's test network
#        blin --plain    plain log lines, for a server or a Raspberry Pi over SSH
# It needs git, cmake and a C++ compiler; it installs uv (the Python tool) if it is missing.
# Run it again to update. Test version: the points have no value.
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
if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv, the Python tool BLIN runs with (https://docs.astral.sh/uv)"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  PATH="$HOME/.local/bin:$PATH"
fi
UV="$(command -v uv)"

if [ -d "$DIR/.git" ]; then
  echo "Updating BLIN in $DIR"
  git -C "$DIR" pull -q --ff-only
else
  echo "Downloading BLIN into $DIR"
  git clone -q --depth 1 "$REPO" "$DIR"
fi
cd "$DIR"
echo "Building the engine (llama.cpp with BLIN's layer ranges): a few minutes, once"
scripts/build_engine.sh > "$DIR/build.log" 2>&1 || { tail -20 "$DIR/build.log" >&2; echo "The engine did not build: see $DIR/build.log" >&2; exit 1; }
echo "Installing the Python packages"
"$UV" sync -q

mkdir -p "$BIN"
cat > "$BIN/blin" <<EOF
#!/bin/sh
exec "$UV" run -q --project "$DIR" blin "\$@"
EOF
chmod +x "$BIN/blin"
echo
echo "The BLIN test client is installed. Start it with: blin   (on a server or a Raspberry Pi: blin --plain)"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "First add $BIN to your PATH: export PATH=\"$BIN:\$PATH\"";;
esac
