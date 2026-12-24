#!/bin/bash
# Compile the existing .wasm guests for Wasmtime 47, the version of the detach fork's runtime.
# Only the last step of each app's build.sh: run those first if a .wasm changed.
# usage: build-aots-wt47.sh [app ...]     (default: every *_guest-wasip1.wasm; e.g. dna_s3)
# Output: $ARGO_HOME/tmp/apps-wt47/<app>_guest.aot (override with OUT_DIR)
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/../../.." && pwd)"
WASM_DIR="$DIR/x64/debug"
OUT_DIR="${OUT_DIR:-$ROOT/tmp/apps-wt47}"
AOT_TARGET="$ROOT/herac/target-detach/aot"
AOT="$AOT_TARGET/release/hyperlight-wasm-aot"
JOBS="${JOBS:-4}"

cargo build --quiet --release --manifest-path "$ROOT/hyperlight-wasm-detach/Cargo.toml" \
    -p hyperlight-wasm-aot --target-dir "$AOT_TARGET"
mkdir -p "$OUT_DIR"

if [ $# -gt 0 ]; then
    apps=("$@")
else
    apps=()
    for wasm in "$WASM_DIR"/*_guest-wasip1.wasm; do
        apps+=("$(basename "$wasm" _guest-wasip1.wasm)")
    done
fi

function compile {
    local wasm="$WASM_DIR/$1_guest-wasip1.wasm" out="$OUT_DIR/$1_guest.aot"
    # Through a temporary file, so that a failed compile never leaves a partial .aot.
    "$AOT" compile --wasmtime-version latest "$wasm" "$out.tmp" > /dev/null || { rm -f "$out.tmp"; echo "$1: FAILED" >&2; return 1; }
    mv "$out.tmp" "$out"
    echo "$1: $(stat -c %s "$out") bytes"
}
export -f compile
export WASM_DIR OUT_DIR AOT

printf '%s\n' "${apps[@]}" | xargs -P "$JOBS" -I{} bash -c 'compile "$1"' _ {}
