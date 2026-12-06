<#
.SYNOPSIS
  Create the isolated NNCase 2.11 environment used by the T45 feasibility study.

.DESCRIPTION
  The PyPI "nncase" wheel is the generic compiler and does NOT contain the
  K230 target.  The K230 target is shipped in a separate "nncase_kpu" wheel
  which, for version 2.11.0, is only published as a Windows wheel on GitHub.
  This script creates a Python 3.12 venv, installs the generic compiler, then
  extracts the K230 plugin from that wheel.

  Requirements:
    * Windows x64
    * Python 3.12 available to uv
    * uv on PATH
    * .NET 8 or 9 runtime installed (the nncase compiler targets .NET 7;
      DOTNET_ROLL_FORWARD=LatestMajor lets it run on .NET 8/9)

  This is a research environment, not a supported production toolchain.
#>
param(
    [string]$Venv = "k230\model_convert\.venv",
    [string]$Wheel = "k230\model_convert\artifacts\nncase_kpu-2.11.0-py2.py3-none-win_amd64.whl",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = (Resolve-Path (Join-Path $root "..\..")).Path
$venvPath = Join-Path $repo $Venv
$wheelPath = Join-Path $repo $Wheel
$python = Join-Path $venvPath "Scripts\python.exe"
$site = Join-Path $venvPath "Lib\site-packages"
$plugin = Join-Path $site "nncase\modules\kpu"
$wheelUrl = "https://github.com/kendryte/nncase/releases/download/v2.11.0/nncase_kpu-2.11.0-py2.py3-none-win_amd64.whl"
$wheelSha256 = "D62AFE4EF25A5C0046C9F06A5165E7AA97F14B3F64180005E4C2B58D182A88F8"

Write-Host "T45 setup: repo=$repo"
Write-Host "T45 setup: venv=$venvPath"

if ($Force -and (Test-Path $venvPath)) {
    Write-Host "T45 setup: removing existing venv (Force)"
    Remove-Item -Recurse -Force $venvPath
}

if (-not (Test-Path $python)) {
    Write-Host "T45 setup: creating Python 3.12 venv with uv"
    & uv venv $venvPath --python 3.12
    if ($LASTEXITCODE -ne 0) { throw "uv venv failed with exit $LASTEXITCODE" }
}

Write-Host "T45 setup: installing generic nncase + onnx + onnxruntime"
& uv pip install --python $python "nncase==2.11.0" "onnx==1.23.2" "onnxruntime==1.32.0"
if ($LASTEXITCODE -ne 0) { throw "uv pip install failed with exit $LASTEXITCODE" }

if (-not (Test-Path $wheelPath)) {
    Write-Host "T45 setup: downloading nncase-kpu wheel"
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $wheelPath) | Out-Null
    & curl.exe -L --fail --retry 3 --output $wheelPath $wheelUrl
    if ($LASTEXITCODE -ne 0) { throw "curl failed with exit $LASTEXITCODE" }
}

$actualSha = (Get-FileHash -Algorithm SHA256 $wheelPath).Hash
if ($actualSha -ne $wheelSha256) {
    throw "nncase-kpu wheel SHA-256 mismatch: expected $wheelSha256, got $actualSha"
}
Write-Host "T45 setup: nncase-kpu wheel SHA-256 OK"

Write-Host "T45 setup: extracting K230 plugin into $site"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($wheelPath)
try {
    foreach ($entry in $zip.Entries) {
        if ($entry.FullName.EndsWith("/")) { continue }
        if ($entry.FullName -like "nncase_kpu-*.dist-info/*") { continue }
        if ($entry.FullName -like "nncase_kpu-*.data/*") { continue }
        $dest = Join-Path $site $entry.FullName
        $destDir = Split-Path -Parent $dest
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
        [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $dest, $true)
    }
}
finally {
    $zip.Dispose()
}

if (-not (Test-Path (Join-Path $plugin "Nncase.Modules.K230.dll"))) {
    throw "K230 plugin DLL missing after extraction: $plugin"
}

$env:DOTNET_ROLL_FORWARD = "LatestMajor"
$env:NNCASE_PLUGIN_PATH = $plugin
& $python -c "import nncase, importlib.metadata as m; print('nncase', m.version('nncase'), 'k230_target', nncase.check_target('k230'))"
if ($LASTEXITCODE -ne 0) { throw "K230 target check failed with exit $LASTEXITCODE" }

Write-Host ""
Write-Host "T45 setup: OK"
Write-Host "For this shell:"
Write-Host "  `$env:DOTNET_ROLL_FORWARD='LatestMajor'"
Write-Host "  `$env:NNCASE_PLUGIN_PATH='$plugin'"
Write-Host "Then run: powershell -NoProfile -ExecutionPolicy Bypass -File k230/model_convert/run_all.ps1"