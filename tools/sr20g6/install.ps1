[CmdletBinding()]
param([Parameter(Mandatory)][string]$XPlaneRoot, [string]$TargetDir = $env:CARGO_TARGET_DIR)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $XPlaneRoot).Path
$dest = Join-Path $root 'Aircraft/SR20 G6 Field Edition'
if (-not (Test-Path -LiteralPath "$root/X-Plane.exe")) { throw 'Specify an X-Plane 12 installation' }
if (Test-Path -LiteralPath $dest) { throw 'Field Edition exists. Preserve your existing aircraft and condition file before upgrading.' }
if (Get-Process X-Plane -ErrorAction SilentlyContinue) { throw 'Close X-Plane first.' }
$id = [guid]::NewGuid().ToString('N')
$work = Join-Path $root "Output/sr20g6-build/$id"
$stage = Join-Path $work 'stage'
& "$PSScriptRoot/build.ps1" -TargetDir $TargetDir -OutDir "$work/bin"
& python "$PSScriptRoot/package.py" $root $stage --plugin "$work/bin/win.xpl"
if ($LASTEXITCODE) { throw "Packaging failed. See $work" }
if (Get-Process X-Plane -ErrorAction SilentlyContinue) { throw "X-Plane started. Staged in $stage" }
if ((Resolve-Path $stage).Path -ne $stage -or
    (Get-Item -LiteralPath $stage).LinkType -or
    -not (Test-Path -LiteralPath "$stage/field-build.json")) { throw 'Unexpected staging path' }
[IO.Directory]::Move($stage, $dest)
Write-Output "Installed $dest"
