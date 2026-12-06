<#
.SYNOPSIS
    Build an ESP-IDF project for ESP32-P4 with deterministic UTF-8 logging.

.DESCRIPTION
    Imports the ESP-IDF environment, optionally runs `idf.py fullclean`, then
    runs `idf.py --no-ccache build`.  --no-ccache is intentional: on this host
    the Windows user name contains non-ASCII characters; ccache resolves its
    cache directory through a GBK-misdecoded path and fails with
    "Permission denied".

    Logs are written as UTF-8 (no BOM) with .NET APIs.  Windows PowerShell 5.1
    Tee-Object/Set-Content would otherwise mix UTF-16 and ANSI in one file.

.PARAMETER ProjectPath
    ESP-IDF project directory.  Default: esp32p4/psram_test next to this script.

.PARAMETER IdfPath
    ESP-IDF checkout that contains export.ps1.
    Default: D:\espidf\Espressif\frameworks\esp-idf-v5.3.1

.PARAMETER Clean
    Run `idf.py fullclean` before building.

.PARAMETER LogPath
    Optional path of the build log.  Default: <project>\build_logs\build_<utc>.txt

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/build.ps1 -Clean
#>
[CmdletBinding()]
param(
    [string]$ProjectPath,
    [string]$IdfPath = 'D:\espidf\Espressif\frameworks\esp-idf-v5.3.1',
    [switch]$Clean,
    [string]$LogPath
)

$ErrorActionPreference = 'Stop'

# $PSScriptRoot is not available while parameter defaults are evaluated in
# Windows PowerShell 5.1, so resolve the default project path here.
if (-not $ProjectPath) {
    $ProjectPath = Join-Path $PSScriptRoot '..\psram_test'
}
$ProjectPath = (Resolve-Path $ProjectPath).Path

$exportScript = Join-Path $IdfPath 'export.ps1'
if (-not (Test-Path $exportScript)) {
    throw "ESP-IDF export script not found: $exportScript"
}

if (-not $LogPath) {
    $logDir = Join-Path $ProjectPath 'build_logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $LogPath = Join-Path $logDir ("build_{0:yyyyMMdd_HHmmss}.txt" -f (Get-Date))
}
$LogPath = [System.IO.Path]::GetFullPath($LogPath)
New-Item -ItemType Directory -Force -Path (Split-Path $LogPath) | Out-Null

$script:utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($LogPath, '', $script:utf8)

function Write-LogLine {
    param([string]$Text)
    [System.IO.File]::AppendAllText($script:LogPath, $Text + "`r`n", $script:utf8)
}

function Invoke-Idf {
    param([string[]]$Arguments)
    & idf.py @Arguments 2>&1 | ForEach-Object {
        $line = $_.ToString()
        Write-Host $line
        Write-LogLine $line
    }
    return $LASTEXITCODE
}

# idf.py uses the console code page for Python stdout; UTF-8 avoids
# UnicodeEncodeError on non-GBK characters.
chcp 65001 | Out-Null
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

. $exportScript | Out-Null

Push-Location $ProjectPath
try {
    Write-LogLine "BUILD_START=$(Get-Date -Format o)"
    Write-LogLine "PROJECT=$ProjectPath"
    Write-LogLine "IDF_PATH=$env:IDF_PATH"
    Write-LogLine "IDF_TOOLS_PATH=$env:IDF_TOOLS_PATH"

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    if ($Clean) {
        $cleanExit = Invoke-Idf -Arguments @('--no-ccache', 'fullclean')
        Write-LogLine "FULLCLEAN_EXIT=$cleanExit"
        if ($cleanExit -ne 0) { exit $cleanExit }
    }

    $buildExit = Invoke-Idf -Arguments @('--no-ccache', 'build')
    $sw.Stop()
    Write-LogLine "BUILD_EXIT=$buildExit"
    Write-LogLine "BUILD_SECONDS=$([math]::Round($sw.Elapsed.TotalSeconds, 1))"

    $bin = Join-Path $ProjectPath 'build\psram_test.bin'
    if (Test-Path $bin) {
        $item = Get-Item $bin
        $hash = (Get-FileHash $bin -Algorithm SHA256).Hash
        Write-LogLine "BIN=$($item.FullName)"
        Write-LogLine "BIN_BYTES=$($item.Length)"
        Write-LogLine "BIN_SHA256=$hash"
        Write-Host "BIN_SHA256=$hash"
    }
    Write-LogLine "LOG=$LogPath"
    exit $buildExit
}
finally {
    Pop-Location
}