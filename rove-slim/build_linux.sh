#!/usr/bin/env bash
# Build `rove-slim` on Linux VPS or Google Colab Pro (8 vCPU takes ~3-4 minutes)
set -euo pipefail

WORKDIR="${1:-/content/rove-slim-build}"
OUT_BIN="${2:-/content/rove}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== 1. Checking Rust 1.88+ & C++17 / CMake ==="
if ! command -v cargo >/dev/null 2>&1; then
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain stable
  source "$HOME/.cargo/env"
fi
export PATH="$HOME/.cargo/bin:$PATH"
rustc --version
cmake --version || (apt-get update -qq && apt-get install -y -qq cmake build-essential pkg-config libssl-dev)

echo "=== 1b. Ensuring OpenSSL 3.5+ static libs for rbx-rtcio ==="
OSSL_DIR="${RBX_OPENSSL_DIR:-/opt/openssl-3.5-static}"
if [ ! -f "$OSSL_DIR/lib/libssl.a" ] && [ ! -f "$OSSL_DIR/lib64/libssl.a" ]; then
  echo "Building OpenSSL 3.5.0 static into $OSSL_DIR..."
  apt-get update -qq && apt-get install -y -qq perl make gcc curl ca-certificates
  OSSL_TMP="$(mktemp -d)"
  curl -fSL https://github.com/openssl/openssl/releases/download/openssl-3.5.0/openssl-3.5.0.tar.gz | tar -xz -C "$OSSL_TMP"
  (
    cd "$OSSL_TMP/openssl-3.5.0"
    ./Configure --prefix="$OSSL_DIR" --libdir=lib no-shared no-tests no-docs no-apps no-comp no-zlib no-zstd no-brotli
    make -j"$(nproc)" build_libs
    make install_dev
  )
  rm -rf "$OSSL_TMP"
fi
export RBX_OPENSSL_DIR="$OSSL_DIR"

echo "=== 2. Cloning alexkkork/rove ==="
if [ ! -d "$WORKDIR/.git" ]; then
  git clone --depth=1 https://github.com/alexkkork/rove.git "$WORKDIR"
fi

echo "=== 3. Applying rove-slim ultra-low RAM + proxy patches ==="
python3 "$SCRIPT_DIR/patch_rove.py" "$WORKDIR"

echo "=== 4. Building release binary (rust-host + mimalloc) ==="
cargo build --release --locked --manifest-path "$WORKDIR/rust-client/Cargo.toml" --bin rove

cp "$WORKDIR/rust-client/target/release/rove" "$OUT_BIN"
chmod +x "$OUT_BIN"
echo "=== DONE! Built ultra-slim binary at: $OUT_BIN ==="
ls -lh "$OUT_BIN"
