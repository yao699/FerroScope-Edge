#Requires -Version 5.1
<#
.SYNOPSIS
    一键创建 algorithm 训练虚拟环境并安装锁定依赖（T05）。

.DESCRIPTION
    默认安装 CUDA 12.4 版本 PyTorch（RTX 4060 等 sm_89 GPU 可用）；
    -CpuOnly 安装纯 CPU 版本用于无 GPU 机器或回退验证。
    优先使用 uv（快、可复现）；没有 uv 时回退到 python -m venv + pip。
    安装完成后自动运行 smoke test（-NoSmoke 可跳过）。
    脚本可重复执行：已存在的环境会被复用，缺失/版本不符的包会被补齐。

.PARAMETER CpuOnly
    使用 requirements-cpu-lock.txt 与 CPU 版 PyTorch，venv 默认 .venv-cpu。

.PARAMETER Recreate
    删除并重建虚拟环境（仅允许删除 algorithm 目录内的路径）。

.PARAMETER NoSmoke
    安装后不运行 smoke test。

.EXAMPLE
    pwsh -File algorithm/scripts/setup_env.ps1
    pwsh -File algorithm/scripts/setup_env.ps1 -CpuOnly
    pwsh -File algorithm/scripts/setup_env.ps1 -Recreate
#>
[CmdletBinding()]
param(
    [string]$PythonVersion = "3.12",
    [switch]$CpuOnly,
    [switch]$Recreate,
    [switch]$NoSmoke,
    [string]$VenvName = ""
)

$ErrorActionPreference = "Stop"
$AlgorithmDir = Split-Path -Parent $PSScriptRoot
if (-not $VenvName) {
    $VenvName = if ($CpuOnly) { ".venv-cpu" } else { ".venv" }
}
$VenvDir = Join-Path $AlgorithmDir $VenvName
$LockName = if ($CpuOnly) { "requirements-cpu-lock.txt" } else { "requirements-lock.txt" }
$LockPath = Join-Path $AlgorithmDir "requirements\$LockName"
$IndexUrl = if ($CpuOnly) {
    "https://download.pytorch.org/whl/cpu"
} else {
    "https://download.pytorch.org/whl/cu124"
}

# uv/pip write progress information to stderr; with ErrorActionPreference=Stop
# PowerShell would turn that into a terminating NativeCommandError. Run native
# tools with stderr tolerated and judge success by the exit code instead.
function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$Description,
        [Parameter(Mandatory = $true)][scriptblock]$Action
    )
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Action
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE"
    }
}

if (-not (Test-Path $LockPath)) {
    throw "lock file not found: $LockPath"
}

Write-Host "== algorithm training environment ==" -ForegroundColor Cyan
Write-Host "python : $PythonVersion"
Write-Host "venv   : $VenvDir"
Write-Host "lock   : $LockPath"
Write-Host "torch  : $(if ($CpuOnly) { 'CPU fallback' } else { 'CUDA 12.4' })"

if ($Recreate -and (Test-Path $VenvDir)) {
    $resolved = (Resolve-Path -LiteralPath $VenvDir).Path
    if (-not $resolved.StartsWith($AlgorithmDir, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "refusing to remove a directory outside $AlgorithmDir : $resolved"
    }
    Write-Host "removing existing venv: $resolved"
    Remove-Item -LiteralPath $resolved -Recurse -Force
}

$uv = Get-Command uv -ErrorAction SilentlyContinue
if ($uv) {
    Write-Host "using uv: $($uv.Source)"
    if (Test-Path $VenvDir) {
        Invoke-Native "uv venv" { & $uv.Source venv $VenvDir --python $PythonVersion --seed --allow-existing }
    } else {
        Invoke-Native "uv venv" { & $uv.Source venv $VenvDir --python $PythonVersion --seed }
    }
    $python = Join-Path $VenvDir "Scripts\python.exe"
    Invoke-Native "uv pip install" {
        & $uv.Source pip install --python $python --link-mode=copy --extra-index-url $IndexUrl -r $LockPath
    }
} else {
    Write-Host "uv not found, falling back to python -m venv + pip" -ForegroundColor Yellow
    if (Test-Path $VenvDir) {
        Write-Host "reusing existing venv (pass -Recreate to rebuild)"
    } else {
        if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
            throw "neither uv nor the py launcher is available; install uv (recommended) or Python $PythonVersion"
        }
        try {
            Invoke-Native "python -m venv" { py "-$PythonVersion" -m venv $VenvDir }
        } catch {
            throw ("python -m venv failed: {0}. Install uv (recommended, https://docs.astral.sh/uv/) " +
                "or repair the py launcher so that 'py -{1}' resolves to a real interpreter.") -f $_.Exception.Message, $PythonVersion
        }
    }
    $python = Join-Path $VenvDir "Scripts\python.exe"
    Invoke-Native "pip upgrade" { & $python -m pip install --upgrade pip }
    Invoke-Native "pip install" { & $python -m pip install --extra-index-url $IndexUrl -r $LockPath }
}

Write-Host "`n== verifying ==" -ForegroundColor Cyan
Invoke-Native "import check" {
    & $python -c "import sys, torch, torchvision; print('python', sys.version.split()[0]); print('torch', torch.__version__, 'cuda_available', torch.cuda.is_available()); print('torchvision', torchvision.__version__)"
}

if (-not $NoSmoke) {
    Invoke-Native "smoke test" { & $python (Join-Path $PSScriptRoot "smoke_test.py") }
}

Write-Host "`nEnvironment ready. Activate with:" -ForegroundColor Green
Write-Host "  $VenvDir\Scripts\Activate.ps1"