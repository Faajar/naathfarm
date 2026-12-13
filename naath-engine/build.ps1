# Build & test naath-engine using Rust windows-gnullvm + 64-bit LLVM-MinGW
$ErrorActionPreference = "Stop"
$LlvmBin = Get-ChildItem -Recurse "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\MartinStorsjo.LLVM-MinGW*" -Filter "llvm-dlltool.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty DirectoryName
$CleanPath = ($env:PATH -split ';' | Where-Object { $_ -and ($_ -notmatch '^C:\\MinGW') }) -join ';'
$env:PATH = "$env:USERPROFILE\.cargo\bin;$LlvmBin;$CleanPath"

Push-Location $PSScriptRoot
try {
    cargo test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    cargo build --release
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "`nBuild OK: .\target\release\naath-engine.exe" -ForegroundColor Green
} finally {
    Pop-Location
}
