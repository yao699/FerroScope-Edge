<#
.SYNOPSIS
    Build an ESP-IDF project with deterministic UTF-8 logs.

.DESCRIPTION
    This host has a non-ASCII Windows user name.  ESP-IDF's ccache and some
    Python subprocesses fail when they resolve that name through a GBK code
    page.  The script therefore:
      * points USERPROFILE/HOME/CCACHE_DIR at an ASCII directory;
      * exports a selected ESP-IDF checkout;
      * invokes idf.py through the exported Python interpreter;
      * writes every line to a UTF-8 (no BOM) log.

    C5 support in ESP-IDF 5.4.4 is a preview target and needs --preview.

.PARAMETER ProjectPath
    ESP-IDF project directory.

.PARAMETER IdfPath
    ESP-IDF checkout root containing export.ps1.

.PARAMETER Target
    Optional target.  When set, run "set-target <target>" before building.

.PARAMETER Preview
    Pass --preview to idf.py (required for esp32c5 on IDF 5.4.x).

.PARAMETER Clean
    Run fullclean before building.

.PARAMETER LogPath
    Output log path (UTF-8, no BOM).

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/comm/tools/idf_build_capture.ps1 `
      -ProjectPath esp32p4/comm/p4_uart_smoke -IdfPath D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4 `
      -Target esp32p4 -LogPath esp32p4/comm/docs/evidence/01_p4_build.txt
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ProjectPath,
    [Parameter(Mandatory = $true)][string]$IdfPath,
    [string]$Target,
    [switch]$Preview,
    [switch]$Clean,
    [Parameter(Mandatory = $true)][string]$LogPath
)

$ErrorActionPreference = 'Stop'
$ProjectPath = (Resolve-Path $ProjectPath).Path
$LogPath = [System.IO.Path]::GetFullPath($LogPath)
New-Item -ItemType Directory -Force -Path (Split-Path $LogPath) | Out-Null

$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($LogPath, '', $utf8)

function Write-LogLine {
    param([string]$Text)
    [System.IO.File]::AppendAllText($LogPath, $Text + "`r`n", $utf8)
}

function Invoke-Idf {
    param([string[]]$Arguments)
    $old = $ErrorActionPreference
    # Native stderr (git warnings, cmake notices) is not a PowerShell failure.
    # The process exit code is the authoritative result.
    $ErrorActionPreference = 'Continue'
    & $script:py $script:idfPy @Arguments 2>&1 | ForEach-Object {
        $line = $_.ToString()
        Write-Host $line
        Write-LogLine $line
    }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    return $code
}

# Keep ccache and the IDF Python environment on an ASCII path.
$env:USERPROFILE = 'D:\ccache_home'
$env:HOME = 'D:\ccache_home'
$env:CCACHE_DIR = 'D:\ccache_home\cache'
$env:IDF_TOOLS_PATH = 'D:\espidf\Espressif5.4'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
chcp 65001 | Out-Null

$exportScript = Join-Path $IdfPath 'export.ps1'
if (-not (Test-Path $exportScript)) {
    throw "ESP-IDF export script not found: $exportScript"
}
$ErrorActionPreference = 'Continue'
. $exportScript 2>&1 | ForEach-Object { Write-LogLine $_.ToString() }
$ErrorActionPreference = 'Stop'

$script:py = Join-Path $env:IDF_PYTHON_ENV_PATH 'Scripts\python.exe'
$script:idfPy = Join-Path $env:IDF_PATH 'tools\idf.py'
if (-not (Test-Path $script:py)) { throw "IDF python not found: $script:py" }
if (-not (Test-Path $script:idfPy)) { throw "idf.py not found: $script:idfPy" }

$prefix = @()
if ($Preview) { $prefix += '--preview' }
$prefix += '--no-ccache'

Push-Location $ProjectPath
try {
    Write-LogLine "BUILD_START=$(Get-Date -Format o)"
    Write-LogLine "PROJECT=$ProjectPath"
    Write-LogLine "IDF_PATH=$env:IDF_PATH"
    Write-LogLine "IDF_TOOLS_PATH=$env:IDF_TOOLS_PATH"
    Write-LogLine "IDF_PYTHON=$script:py"
    $ver = & $script:py $script:idfPy --version 2>&1
    Write-LogLine "IDF_VERSION=$ver"

    if ($Clean) {
        $cleanExit = Invoke-Idf -Arguments ($prefix + @('fullclean'))
        Write-LogLine "FULLCLEAN_EXIT=$cleanExit"
        if ($cleanExit -ne 0) { exit $cleanExit }
    }

    if ($Target) {
        $setExit = Invoke-Idf -Arguments ($prefix + @('set-target', $Target))
        Write-LogLine "SET_TARGET_EXIT=$setExit"
        if ($setExit -ne 0) { exit $setExit }
    }

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $buildExit = Invoke-Idf -Arguments ($prefix + @('build'))
    $sw.Stop()
    Write-LogLine "BUILD_EXIT=$buildExit"
    Write-LogLine "BUILD_SECONDS=$([math]::Round($sw.Elapsed.TotalSeconds, 1))"

    $sdk = Join-Path $ProjectPath 'sdkconfig'
    if (Test-Path $sdk) {
        Write-LogLine "SDKCONFIG_SHA256=$((Get-FileHash $sdk -Algorithm SHA256).Hash)"
    }
    $apps = Get-ChildItem (Join-Path $ProjectPath 'build') -Filter '*.bin' -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notmatch 'bootloader|partition' }
    foreach ($app in $apps) {
        Write-LogLine "BIN=$($app.FullName)"
        Write-LogLine "BIN_BYTES=$($app.Length)"
        Write-LogLine "BIN_SHA256=$((Get-FileHash $app.FullName -Algorithm SHA256).Hash)"
    }
    $boot = Join-Path $ProjectPath 'build\bootloader\bootloader.bin'
    if (Test-Path $boot) {
        Write-LogLine "BOOTLOADER_BYTES=$((Get-Item $boot).Length)"
        Write-LogLine "BOOTLOADER_SHA256=$((Get-FileHash $boot -Algorithm SHA256).Hash)"
    }
    Write-LogLine "LOG=$LogPath"
    exit $buildExit
}
finally {
    Pop-Location
}