[CmdletBinding()]
param(
    [string]$OutDir = "$PSScriptRoot/../../build/sr20g6",
    # Cargo's build folder. Defaults to CARGO_TARGET_DIR, then the workspace's target folder.
    [string]$TargetDir = $env:CARGO_TARGET_DIR,
    [string]$Cargo
)
$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path -LiteralPath "$PSScriptRoot/../..").Path
if (-not $Cargo) {
    $found = Get-Command cargo.exe -ErrorAction SilentlyContinue
    $Cargo = if ($found) { $found.Source } else { "$env:USERPROFILE/.cargo/bin/cargo.exe" }
}
if (-not $TargetDir) { $TargetDir = Join-Path $workspace 'target' }
$null = New-Item -ItemType Directory -Force -Path $OutDir
$OutDir = (Resolve-Path -LiteralPath $OutDir).Path
Push-Location $workspace
try {
    # The handbook tables in the model crate are generated from poh/*.csv. Refuse a stale copy.
    & python "$PSScriptRoot/generate.py" "$OutDir/book_data.rs"
    if ($LASTEXITCODE) { throw 'POH generation failed' }
    $tables = Join-Path $workspace 'crates/sr20g6-core/src/book_data.rs'
    if ((Get-FileHash -LiteralPath "$OutDir/book_data.rs").Hash -ne (Get-FileHash -LiteralPath $tables).Hash) {
        throw "$tables is stale. Write it again with generate.py."
    }
    & $Cargo test --locked --target-dir $TargetDir -p sr20g6-core -p sr20g6-ui -p sr20g6-field
    if ($LASTEXITCODE) { throw 'Model or plugin tests failed' }
    & $Cargo build --release --locked --target-dir $TargetDir -p sr20g6-field
    if ($LASTEXITCODE) { throw 'Plugin build failed' }
    Copy-Item -LiteralPath (Join-Path $TargetDir 'release/sr20g6_field.dll') -Destination "$OutDir/win.xpl" -Force
    Get-FileHash -LiteralPath "$OutDir/win.xpl"
} finally { Pop-Location }
