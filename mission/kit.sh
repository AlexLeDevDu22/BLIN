#!/usr/bin/env bash
# Makes the kit of a mission for this kind of Linux computer: Python, BLIN, its engine and cloudflared in one archive that needs nothing else.
# Run by .github/workflows/mission.yml, in a container whose C library is older than that of the computers it is for. Needs uv, git, cmake, a compiler.
set -euo pipefail
cd "$(dirname "$0")/.."
arch=$(uname -m) out=${1:-dist}
# nothing asked of the computer but its C library
export CMAKE_ARGS="-DGGML_OPENMP=OFF" LDFLAGS="-static-libstdc++ -static-libgcc"
case $arch in x86_64) other=amd64;; aarch64) other=arm64 CMAKE_ARGS="$CMAKE_ARGS -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod";; esac
work=$(mktemp -d)
BLIN_CPU=1 BLIN_PORTABLE=1 scripts/build_engine.sh
strip engines/llamacpp/build/blin-shard
ldd engines/llamacpp/build/blin-shard
uv python install 3.12 --install-dir "$work/py" --no-bin
mv "$(dirname "$(dirname "$(readlink -f "$(find "$work/py" -path '*/bin/python3.12' | head -1)")")")" "$work/python"
uv export -q --frozen --no-dev --no-emit-project --no-hashes > "$work/needs.txt"
uv pip install -q --python "$work/python/bin/python3" --break-system-packages --link-mode copy -r "$work/needs.txt"
lib=$(echo "$work"/python/lib/python3.12)
rm -rf "$lib"/{test,idlelib,tkinter,ensurepip,lib2to3,turtledemo} "$lib"/site-packages/pip* "$work"/python/lib/{tcl,tk,itcl,thread}* "$work"/python/{include,share}
find "$work/python" -name __pycache__ -prune -exec rm -rf {} +
mkdir -p "$work/app/engines/llamacpp/build" "$work/app/bin"
cp -r blin mission "$work/app/"
cp engines/llamacpp/build/blin-shard "$work/app/engines/llamacpp/build/"
curl -fsSL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$other" -o "$work/app/bin/cloudflared"
chmod +x "$work/app/bin/cloudflared"
# compiled once here: the computers write nothing more, and start faster
"$work/python/bin/python3" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$lib" "$work/app" || true
mkdir -p "$out"
tar -C "$work" -czf "$out/kit-linux-$arch.tar.gz" python app
(cd "$out" && sha256sum "kit-linux-$arch.tar.gz" > "kit-linux-$arch.tar.gz.sha256")
ls -la "$out"; du -sh "$work/python" "$work/app"
