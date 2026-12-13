# Build `rove-slim.exe` on Windows (requires Rust 1.88+ MSVC, CMake, and Visual Studio C++ Build Tools)
$ErrorActionPreference = "Stop"

$WorkDir = Join-Path $PSScriptRoot "rove-src"
$OutBin  = Join-Path (Split-Path $PSScriptRoot -Parent) "data\bin\rove.exe"

foreach ($tool in @("git", "cargo", "cmake")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Error "Missing required build tool: $tool. Install Rust (MSVC), CMake, and Visual Studio C++ Build Tools, or build on Linux/Colab with build_linux.sh."
    }
}

if (-not (Test-Path (Join-Path $WorkDir ".git"))) {
    git clone --depth=1 https://github.com/alexkkork/rove.git $WorkDir
}

python (Join-Path $PSScriptRoot "patch_rove.py") $WorkDir
cargo build --release --locked --manifest-path (Join-Path $WorkDir "rust-client\Cargo.toml") --bin rove

New-Item -ItemType Directory -Force (Split-Path $OutBin -Parent) | Out-Null
Copy-Item -Force (Join-Path $WorkDir "rust-client\target\release\rove.exe") $OutBin
Write-Host "DONE! Ultra-slim rove.exe installed at $OutBin" -ForegroundColor Green
