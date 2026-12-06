param(
    [string]$BrokerHost = "127.0.0.1",
    [int]$BrokerPort = 1883,
    [string]$WebHost = "127.0.0.1",
    [int]$WebPort = 8000,
    [string]$Db = "pc_host/storage/host.db",
    [switch]$NoBroker,
    [switch]$NoAuth,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Root

$Python = Join-Path $Root "pc_host\.venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "PC host venv not found: $Python"
}

function Test-Port([string]$HostName, [int]$PortNumber) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $PortNumber, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne(800)) { return $false }
        $client.EndConnect($iar)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

if (Test-Port $WebHost $WebPort) {
    Write-Host "Web host already listening on http://${WebHost}:${WebPort}/login"
    if (-not $NoBrowser) { Start-Process "http://${WebHost}:${WebPort}/login" }
    return
}

$brokerProcess = $null
if (-not $NoBroker -and -not (Test-Port $BrokerHost $BrokerPort)) {
    $aedes = Get-Command aedes.cmd -ErrorAction SilentlyContinue
    if (-not $aedes) {
        $aedes = Get-Command aedes -ErrorAction SilentlyContinue
    }
    if (-not $aedes) {
        throw "aedes not found. Install: npm install -g aedes-cli"
    }
    Write-Host "Starting aedes broker on ${BrokerHost}:${BrokerPort} ..."
    $brokerProcess = Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", "aedes start --host $BrokerHost --port $BrokerPort" `
        -PassThru -WindowStyle Hidden
    $ready = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Port $BrokerHost $BrokerPort) { $ready = $true; break }
    }
    if (-not $ready) {
        if ($brokerProcess -and -not $brokerProcess.HasExited) {
            Stop-Process -Id $brokerProcess.Id -Force
        }
        throw "aedes did not open ${BrokerHost}:${BrokerPort}"
    }
}

$storage = Join-Path $Root "pc_host\storage"
New-Item -ItemType Directory -Force -Path $storage | Out-Null
$outLog = Join-Path $storage "web_demo.out.log"
$errLog = Join-Path $storage "web_demo.err.log"

$webArgs = @(
    "pc_host/web/server.py",
    "--host", $WebHost,
    "--port", "$WebPort",
    "--broker", $BrokerHost,
    "--mqtt-port", "$BrokerPort",
    "--db", $Db
)
if (-not $NoAuth) { $webArgs += "--auth" }

$webProcess = Start-Process -FilePath $Python `
    -ArgumentList $webArgs `
    -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $outLog `
    -RedirectStandardError $errLog

try {
    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Port $WebHost $WebPort) { $ready = $true; break }
        if ($webProcess.HasExited) { break }
    }
    if (-not $ready) {
        throw "Web host did not open http://${WebHost}:${WebPort} (see $errLog)"
    }

    $url = "http://${WebHost}:${WebPort}/login"
    Write-Host "FerroScope Edge Web host: $url"
    Write-Host "Logs: $outLog / $errLog"
    if (-not $NoBrowser) { Start-Process $url }

    Wait-Process -Id $webProcess.Id
} finally {
    if ($webProcess -and -not $webProcess.HasExited) {
        Write-Host "Stopping Web host (PID $($webProcess.Id))"
        Stop-Process -Id $webProcess.Id -Force
    }
    if ($brokerProcess -and -not $brokerProcess.HasExited) {
        Write-Host "Stopping broker started by this script (PID $($brokerProcess.Id))"
        Stop-Process -Id $brokerProcess.Id -Force
    }
}