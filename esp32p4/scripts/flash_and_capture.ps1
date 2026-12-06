<#
.SYNOPSIS
    Flash the PSRAM test firmware to an ESP32-P4 board and capture UART output.

.DESCRIPTION
    Requires a real board connected over USB (native USB-JTAG/serial or a UART
    bridge).  The script refuses to run when the requested port is missing.
    It flashes with esptool, then captures 660 s of UART output (boot + the
    default 600 s PSRAM stress test) through capture_serial.py.

    Board wiring (per hardware/docs/baseline.md, hardware-level UNVERIFIED):
      UART0 TX = GPIO37, UART0 RX = GPIO38, GND common, 115200 8N1.
      The in-package PSRAM has no external pins.

    Logs are UTF-8 without BOM (Windows PowerShell 5.1 compatible).

.PARAMETER Port
    Serial port of the board, e.g. COM7.

.PARAMETER Seconds
    Capture duration.  Default 660 s.

.PARAMETER Output
    Capture log.  Default esp32p4/docs/evidence/psram_run_<timestamp>.txt.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/flash_and_capture.ps1 -Port COM7
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Port,
    [double]$Seconds = 660,
    [string]$Output,
    [string]$IdfPath = 'D:\espidf\Espressif\frameworks\esp-idf-v5.3.1'
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..\psram_test')).Path
$exportScript = Join-Path $IdfPath 'export.ps1'
if (-not (Test-Path $exportScript)) { throw "ESP-IDF export script not found: $exportScript" }

$availablePorts = [System.IO.Ports.SerialPort]::GetPortNames()
if ($availablePorts -notcontains $Port) {
    throw "Serial port $Port does not exist on this host; refusing to flash. Available: $($availablePorts -join ', ')"
}

chcp 65001 | Out-Null
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
. $exportScript | Out-Null

if (-not $Output) {
    $Output = Join-Path $project ('..\docs\evidence\psram_run_{0:yyyyMMdd_HHmmss}.txt' -f (Get-Date))
}
$Output = [System.IO.Path]::GetFullPath($Output)
New-Item -ItemType Directory -Force -Path (Split-Path $Output) | Out-Null

$flashLog = Join-Path (Split-Path $Output) ([System.IO.Path]::GetFileNameWithoutExtension($Output) + '_flash.txt')
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($flashLog, '', $utf8)

function Write-FlashLog {
    param([string]$Text)
    Write-Host $Text
    [System.IO.File]::AppendAllText($script:flashLog, $Text + "`r`n", $script:utf8)
}

Push-Location $project
try {
    Write-FlashLog "FLASH_START=$(Get-Date -Format o) PORT=$Port"
    & idf.py --no-ccache -p $Port flash 2>&1 | ForEach-Object { Write-FlashLog $_.ToString() }
    $flashExit = $LASTEXITCODE
    Write-FlashLog "FLASH_EXIT=$flashExit"
    if ($flashExit -ne 0) {
        throw "Flashing failed with exit code $flashExit; see $flashLog"
    }

    & python (Join-Path $PSScriptRoot 'capture_serial.py') `
        --port $Port --seconds $Seconds --reset --output $Output
    $capExit = $LASTEXITCODE
    if ($capExit -ne 0) { throw "Serial capture failed with exit code $capExit" }

    $logText = Get-Content $Output -Raw -Encoding UTF8
    @('PSRAM_TEST_DONE', 'PSRAM_STRESS_RESULT', 'PSRAM_SUMMARY') | ForEach-Object {
        $hit = $logText -match [regex]::Escape($_)
        Write-FlashLog ("{0}_FOUND={1}" -f $_, $hit)
    }
    Write-FlashLog "CAPTURE=$Output"
}
finally {
    Pop-Location
}