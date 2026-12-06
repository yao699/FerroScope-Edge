# T04 host environment probe.  Records the actual Windows host state used for
# the offline verification (no board attached at the time of writing).
#
#   pwsh -File probe_host.ps1
#   pwsh -File probe_host.ps1 -OutFile C:\temp\probe.txt

[CmdletBinding()]
param(
    [string]$OutFile = ""
)

$ErrorActionPreference = "Continue"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
if (-not $OutFile) {
    $stamp = Get-Date -Format "yyyyMMdd"
    $OutFile = Join-Path $repo "k230\docs\evidence\host_env_probe_$stamp.txt"
}
$outDir = Split-Path -Parent $OutFile
if ($outDir) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }

$lines = New-Object System.Collections.Generic.List[string]
function W([string]$text) { $script:lines.Add($text) }
function Capture([string]$label, [scriptblock]$block) {
    W ""
    W "## $label"
    try {
        $text = (& $block 2>&1 | Out-String -Width 240).TrimEnd()
        $text = $text -replace "`0", ""
        if ($text) { W $text } else { W "(no output)" }
    } catch {
        W ("ERROR: " + $_.Exception.Message)
    }
}

W "# T04 host environment probe"
W ("generated_at=" + (Get-Date -Format "yyyy-MM-dd HH:mm:ss K"))
W ("repo=" + $repo)

Capture "host" {
    Get-CimInstance Win32_OperatingSystem |
        Select-Object Caption, Version, BuildNumber, OSArchitecture |
        Format-List
    Get-CimInstance Win32_ComputerSystem |
        Select-Object Manufacturer, Model, TotalPhysicalMemory |
        Format-List
    hostname
}

Capture "git" {
    git -C $repo rev-parse --abbrev-ref HEAD
    git -C $repo rev-parse HEAD
    git -C $repo status --short
}

Capture "python" {
    (Get-Command python -ErrorAction SilentlyContinue).Source
    python --version
    python -c "import sys; print('executable=' + sys.executable); import PIL; print('Pillow=' + PIL.__version__)"
    py -0p
}

Capture "serial ports (Win32_SerialPort)" {
    Get-CimInstance Win32_SerialPort |
        Select-Object DeviceID, Description, PNPDeviceID |
        Format-Table -AutoSize
}

Capture "serial ports (PnP class Ports)" {
    Get-PnpDevice -PresentOnly -Class Ports -ErrorAction SilentlyContinue |
        Select-Object Status, FriendlyName, InstanceId |
        Format-Table -AutoSize
}

Capture "K230/CanMV/USB-serial candidates" {
    Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
        Where-Object { $_.FriendlyName -match 'K230|CanMV|CH34|USB Serial|CDC|Espressif' } |
        Select-Object Status, Class, FriendlyName, InstanceId |
        Format-Table -AutoSize
}

Capture "volumes (looking for the CanMV virtual U disk)" {
    Get-Volume |
        Select-Object DriveLetter, FileSystemLabel, FileSystem, Size, SizeRemaining |
        Format-Table -AutoSize
}

Capture "docker" {
    docker --version
}

Capture "wsl" {
    wsl.exe -l -v > $null 2>&1
    "wsl -l -v exit=$LASTEXITCODE (non-UTF-8 console output omitted)"
    wsl.exe --status > $null 2>&1
    "wsl --status exit=$LASTEXITCODE"
    "If exit is non-zero, WSL is not provisioned on this host; use Docker on Windows or a Linux VM for SDK builds."
}

Capture "tool versions" {
    git --version
    curl.exe --version | Select-Object -First 1
}

Capture "k230 workspace files" {
    Get-ChildItem (Join-Path $repo "k230") -Recurse -File |
        Where-Object { $_.FullName -notmatch '__pycache__|\\_out\\' } |
        Select-Object FullName, Length |
        Format-Table -AutoSize
}

W ""
W "## interpretation"
W "Absence of a K230 CDC/UART port and a CanMV volume means no board was attached."
W "Nothing in this probe is a substitute for the on-board T04 acceptance run."

$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText($OutFile, ($lines -join [Environment]::NewLine), $utf8NoBom)
Write-Output ("Wrote " + $OutFile)