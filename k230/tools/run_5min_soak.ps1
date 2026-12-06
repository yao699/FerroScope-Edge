$ErrorActionPreference = 'Continue'
$log = 'E:\Industrial monitoring\k230\docs\evidence\t13_5min_soak_20261204.log'
"START $(Get-Date -Format o)" | Set-Content -LiteralPath $log -Encoding utf8
$cmd = "import sys;sys.path.insert(0,'/sdcard');import t13_640 as t;t.run(['--trigger','software_bench','--upload','--transport','uart','--uart-id','2','--tx','44','--rx','45','--retries','0'])"
for ($i = 1; $i -le 30; $i++) {
    "--- SOAK $i $(Get-Date -Format o) ---" | Add-Content -LiteralPath $log -Encoding utf8
    $out = & python -m mpremote connect COM16 exec $cmd 2>&1
    $out | Add-Content -LiteralPath $log -Encoding utf8
    if ($i -lt 30) { Start-Sleep -Seconds 8 }
}
"END $(Get-Date -Format o)" | Add-Content -LiteralPath $log -Encoding utf8