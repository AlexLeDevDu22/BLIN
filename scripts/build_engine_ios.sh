#!/usr/bin/env bash
# Builds the BLIN engine for the app: ios/BlinEngine.xcframework (iPhone, simulator and Mac, static).
# Same sources, same patch and same llama.cpp commit as the miners on computers.
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/build_engine.sh >/dev/null  # fetches and patches llama.cpp

OUT=ios/BlinEngine.xcframework
B=engines/llamacpp/build
HEADERS=$B/ios-headers
rm -rf "$HEADERS" "$OUT"
mkdir -p "$HEADERS"
cp engines/llamacpp/blin_engine.h "$HEADERS/"
printf 'module BlinEngine {\n  header "blin_engine.h"\n  link "c++"\n  export *\n}\n' > "$HEADERS/module.modulemap"

ARGS=()
for sdk in iphoneos iphonesimulator macosx; do
  dir=$B/ios-$sdk
  # Metal only on a real device: the simulator's lacks what the engine needs, it computes on the CPU there
  metal=ON; [ $sdk = iphonesimulator ] && metal=OFF
  system=iOS target=18.0; [ $sdk = macosx ] && system=Darwin target=15.0
  cmake -S engines/llamacpp -B "$dir" -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=$system -DCMAKE_OSX_SYSROOT=$sdk \
    -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=$target -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF \
    -DGGML_METAL=$metal -DGGML_METAL_EMBED_LIBRARY=ON -DGGML_BLAS=OFF -DLLAMA_BUILD_COMMON=OFF -DLLAMA_BUILD_APP=OFF >/dev/null
  cmake --build "$dir" --target blin-engine -j "$(getconf _NPROCESSORS_ONLN)" | grep -E "error|warning: unused" || true
  find "$dir" -name '*.a' ! -name libBlinEngine.a -print0 | xargs -0 libtool -static -no_warning_for_no_symbols -o "$dir/libBlinEngine.a"
  ARGS+=(-library "$dir/libBlinEngine.a" -headers "$HEADERS")
done
xcodebuild -create-xcframework "${ARGS[@]}" -output "$OUT" | tail -1
du -sh "$OUT"
