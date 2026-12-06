param(
    [string]$BrokerHost = "127.0.0.1",
    [int]$Port = 1883,
    [string]$Db = "pc_host/storage/host.db",
    [string]$Python = "",
    [switch]$NoBroker
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $Root

if (-not $Python) {
    $venvPy = Join-Path $Root "algorithm\.venv\Scripts\python.exe"
    $Python = if (Test-Path $venvPy) { $venvPy } else { "python" }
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

$brokerProcess = $null
if (-not (Test-Port $BrokerHost $Port) -and -not $NoBroker) {
    $aedes = Get-Command aedes -ErrorAction SilentlyContinue
    if (-not $aedes) {
        throw "aedes not found. Install: npm install -g aedes-cli"
    }
    Write-Host "Starting aedes broker on ${BrokerHost}:${Port} ..."
    $brokerProcess = Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", "aedes start --host $BrokerHost --port $Port" `
        -PassThru -WindowStyle Hidden
    $ready = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-Port $BrokerHost $Port) { $ready = $true; break }
    }
    if (-not $ready) {
        if ($brokerProcess -and -not $brokerProcess.HasExited) {
            Stop-Process -Id $brokerProcess.Id -Force
        }
        throw "aedes did not open ${BrokerHost}:${Port}"
    }
}

try {
    & $Python "pc_host/app/preflight.py" --broker $BrokerHost --port $Port --db $Db
    if ($LASTEXITCODE -ne 0) {
        throw "preflight failed; fix the checks above before demo"
    }
    & $Python "pc_host/app/host.py" --mqtt --broker $BrokerHost --port $Port --db $Db
} finally {
    if ($brokerProcess -and -not $brokerProcess.HasExited) {
        Write-Host "Stopping broker started by this script (PID $($brokerProcess.Id))"
        Stop-Process -Id $brokerProcess.Id -Force
    }
}