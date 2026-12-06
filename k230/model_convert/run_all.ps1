<#
.SYNOPSIS
  Reproduce the T45 YOLO11n ONNX -> K230 kmodel feasibility pipeline.

.DESCRIPTION
  Stage 1 uses the existing algorithm/.venv because T05's export recipe lives
  there (ultralytics 8.4.218 + torch).  Stages 2-4 use the isolated NNCase
  venv created by setup_env.ps1.

  The exported ONNX is explicitly a T05-EQUIVALENT random-initialized model:
  the original T05 ONNX artifact was git-ignored and is absent.  This pipeline
  proves graph/operator conversion feasibility only; it is not model accuracy
  and it is NOT K230 board inference.
#>
param(
    [string]$ExportPython = "algorithm\.venv\Scripts\python.exe",
    [switch]$SkipExport,
    [switch]$SkipSetupCheck
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = (Resolve-Path (Join-Path $root "..\..")).Path
$venvPath = Join-Path $repo "k230\model_convert\.venv"
$python = Join-Path $venvPath "Scripts\python.exe"
$site = Join-Path $venvPath "Lib\site-packages"
$plugin = Join-Path $site "nncase\modules\kpu"
$artifacts = Join-Path $repo "k230\model_convert\artifacts"
$logs = Join-Path $repo "k230\model_convert\logs"
$onnx = Join-Path $artifacts "yolo11n_320_t05_equivalent.onnx"
$kmodel = Join-Path $artifacts "yolo11n_320_t05_equivalent.kmodel"

New-Item -ItemType Directory -Force -Path $artifacts, $logs | Out-Null

if (-not $SkipSetupCheck) {
    if (-not (Test-Path $python)) {
        throw "NNCase venv missing: $python. Run k230/model_convert/setup_env.ps1 first."
    }
    if (-not (Test-Path (Join-Path $plugin "Nncase.Modules.K230.dll"))) {
        throw "K230 plugin missing: $plugin. Run setup_env.ps1 first."
    }
}

if (-not $SkipExport) {
    if (-not (Test-Path (Join-Path $repo $ExportPython))) {
        throw "Export Python not found: $ExportPython. T05 used algorithm/.venv with ultralytics 8.4.218."
    }
    Write-Host "[1/4] export T05-equivalent ONNX"
    & (Join-Path $repo $ExportPython) (Join-Path $root "export_t05_equivalent.py") `
        --out $onnx `
        --json (Join-Path $logs "export_t05_equivalent.json") 2>&1 |
        Tee-Object -FilePath (Join-Path $logs "export_stdout.log")
    if ($LASTEXITCODE -ne 0) { throw "export failed with exit $LASTEXITCODE" }
}

if (-not (Test-Path $onnx)) { throw "ONNX missing: $onnx" }

$env:DOTNET_ROLL_FORWARD = "LatestMajor"
$env:NNCASE_PLUGIN_PATH = $plugin

Write-Host "[2/4] inspect ONNX graph"
& $python (Join-Path $root "inspect_onnx.py") $onnx `
    --json (Join-Path $logs "onnx_inspection.json") 2>&1 |
    Tee-Object -FilePath (Join-Path $logs "inspect_stdout.log")
if ($LASTEXITCODE -ne 0) { throw "inspect failed with exit $LASTEXITCODE" }

Write-Host "[3/4] compile K230 kmodel with nncase 2.11.0"
& $python (Join-Path $root "convert_nncase.py") `
    --onnx $onnx `
    --kmodel $kmodel `
    --target k230 `
    --json (Join-Path $logs "nncase_compile.json") 2>&1 |
    Tee-Object -FilePath (Join-Path $logs "nncase_compile_stdout.log")
if ($LASTEXITCODE -ne 0) { throw "nncase compile failed with exit $LASTEXITCODE" }

Write-Host "[4/4] PC simulator parity check (NOT board inference)"
& $python (Join-Path $root "validate_kmodel.py") `
    --onnx $onnx `
    --kmodel $kmodel `
    --json (Join-Path $logs "kmodel_validation.json") 2>&1 |
    Tee-Object -FilePath (Join-Path $logs "validate_stdout.log")
if ($LASTEXITCODE -ne 0) { throw "kmodel validation failed with exit $LASTEXITCODE" }

Write-Host ""
Write-Host "T45 pipeline: BUILD_PASSED / PC simulator parity OK; K230 board NOT tested."
Write-Host "ONNX:   $onnx"
Write-Host "kmodel: $kmodel"
Write-Host "Logs:   $logs"