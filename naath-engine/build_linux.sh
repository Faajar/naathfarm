#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v cargo >/dev/null 2>&1; then
  echo "[naath-engine] Installing Rust (rustup)..."
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
  # shellcheck disable=SC1091
  source "$HOME/.cargo/env"
fi

if [[ "${1:-}" == "--static" ]]; then
  echo "[naath-engine] Building portable static Linux x86_64 (musl)..."
  if ! command -v musl-gcc >/dev/null 2>&1; then
    echo "Info: musl-gcc belum terinstall. Di Ubuntu/Debian/Colab jalankan: sudo apt-get update && sudo apt-get install -y musl-tools"
    exit 1
  fi
  export CC_x86_64_unknown_linux_musl=musl-gcc
  rustup target add x86_64-unknown-linux-musl >/dev/null
  cargo test --workspace
  cargo build --release --target x86_64-unknown-linux-musl
  BIN="target/x86_64-unknown-linux-musl/release/naath-engine"
else
  echo "[naath-engine] Building native Linux release (rustls-tls, zero OpenSSL)..."
  cargo test --workspace
  cargo build --release
  BIN="target/release/naath-engine"
fi

chmod +x "$BIN"
ls -lh "$BIN"
echo ""
echo "Build OK: $BIN"
echo "Test 1200 sessions:"
echo "  ./$BIN bench --sessions 1200 --seconds 6"
