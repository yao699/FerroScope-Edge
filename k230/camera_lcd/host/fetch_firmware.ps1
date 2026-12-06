# T04 helper: fetch the pinned CanMV K230 MicroPython image and verify its size/hash.
#
#   pwsh -File fetch_firmware.ps1 -CheckOnly     # HEAD only, no 240 MB download
#   pwsh -File fetch_firmware.ps1                # download + SHA256 + decompress
#
# The .img.gz is written to $env:TEMP\k230_firmware by default and is NOT part of
# the git repository.  Pin the printed SHA256 in k230/docs/env_report.md after a
# verified download.

[CmdletBinding()]
param(
    [string]$Dest = (Join-Path $env:TEMP "k230_firmware"),
    [string]$Url = "https://github.com/kendryte/k230_canmv/releases/download/v1.0/k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz",
    [long]$ExpectedBytes = 240399459,
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $Dest | Out-Null

$name = "k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz"
$gz = Join-Path $Dest $name
$img = Join-Path $Dest ($name -replace '\.gz$', '')

if ($CheckOnly) {
    Write-Output "URL=$Url"
    $headers = & curl.exe -sIL --max-time 60 $Url
    if ($LASTEXITCODE -ne 0) { throw "curl HEAD failed with $LASTEXITCODE" }
    $status = @($headers | Where-Object { $_ -match '^HTTP/' } | Select-Object -Last 1)
    $length = @($headers | Where-Object { $_ -match '^content-length:' } | Select-Object -Last 1)
    $final = @($headers | Where-Object { $_ -match '^location:' } | Select-Object -Last 1)
    Write-Output ("STATUS=" + ($status -join ""))
    Write-Output ("CONTENT_LENGTH=" + (($length -join "") -replace '^content-length:\s*', ''))
    Write-Output ("LAST_LOCATION=" + (($final -join "") -replace '^location:\s*', ''))
    Write-Output "EXPECTED_BYTES=$ExpectedBytes"
    return
}

if (-not (Test-Path $gz) -or (Get-Item $gz).Length -ne $ExpectedBytes) {
    Write-Output "Downloading $Url"
    & curl.exe -L --fail --retry 3 --connect-timeout 30 -o $gz $Url
    if ($LASTEXITCODE -ne 0) { throw "curl download failed with $LASTEXITCODE" }
}

$size = (Get-Item $gz).Length
$hash = (Get-FileHash -Algorithm SHA256 -Path $gz).Hash
Write-Output "ARCHIVE=$gz"
Write-Output "BYTES=$size"
Write-Output "EXPECTED_BYTES=$ExpectedBytes"
Write-Output "SHA256=$hash"
if ($size -ne $ExpectedBytes) {
    throw "size mismatch: got $size, expected $ExpectedBytes"
}

Write-Output "Decompressing to $img"
$inStream = [System.IO.File]::OpenRead($gz)
$outStream = [System.IO.File]::Create($img)
$gzip = New-Object System.IO.Compression.GZipStream($inStream, [System.IO.Compression.CompressionMode]::Decompress)
try {
    $gzip.CopyTo($outStream)
} finally {
    $gzip.Dispose()
    $outStream.Dispose()
    $inStream.Dispose()
}
$image = Get-Item $img
$imageHash = (Get-FileHash -Algorithm SHA256 -Path $img).Hash
Write-Output "IMAGE=$img"
Write-Output "IMAGE_BYTES=$($image.Length)"
Write-Output "IMAGE_SHA256=$imageHash"
Write-Output "DONE"