$ErrorActionPreference = 'Continue'
$log = 'E:\Industrial monitoring\k230\docs\evidence\t13_gpio_20_20261204.log'
"START $(Get-Date -Format o)" | Set-Content -LiteralPath $log -Encoding utf8
$cmd = "import sys;sys.path.insert(0,'/sdcard');import t13_640 as t;t.run(['--trigger','gpio','--upload','--transport','uart','--uart-id','2','--tx','44','--rx','45','--retries','0','--timeout-s','20'])"
for ($i = 1; $i -le 20; $i++) {
    "--- RUN $i $(Get-Date -Format o) ---" | Add-Content -LiteralPath $log -Encoding utf8
    $out = & python -m mpremote connect COM16 exec $cmd 2>&1
    $out | Add-Content -LiteralPath $log -Encoding utf8
    Start-Sleep -Milliseconds 200
}
"END $(Get-Date -Format o)" | Add-Content -LiteralPath $log -Encoding utf8