$ErrorActionPreference = 'Stop'
$services = Get-Content "$PSScriptRoot/../data/monitor/services.json" -Raw | ConvertFrom-Json
foreach ($svc in $services) {
    $p = Get-Process -Id $svc.id -ErrorAction SilentlyContinue
    if ($p -and $p.Path -eq $svc.path -and $p.StartTime.ToFileTimeUtc() -eq $svc.started) {
        Stop-Process -InputObject $p
    }
}
