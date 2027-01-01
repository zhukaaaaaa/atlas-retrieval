param([switch]$Rerank, [switch]$Cache)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$root = (Resolve-Path data/monitor).Path
$grafana = "$root/grafana-13.4.1"
$prom = "$root/prometheus-3.17.0.windows-amd64"
$python = (Get-Command python.exe).Source
$ports = @(8765,9876,9090,3000)
if ($Cache) { $ports += 16379 }
foreach ($port in $ports) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$port)
    try { $listener.Start() } finally { $listener.Stop() }
}
$env:HOST = '127.0.0.1'
$env:PORT = '8765'
$env:ATLAS_METRICS_PORT = '9876'
$env:ATLAS_RERANK = [string][int]$Rerank.IsPresent
$env:ATLAS_REDIS_PORT = if ($Cache) { '16379' } else { '0' }
$env:ATLAS_DASHBOARDS = "$PSScriptRoot/dashboards"
$env:GF_PATHS_PROVISIONING = "$PSScriptRoot/provisioning"
$env:GF_SERVER_HTTP_ADDR = '127.0.0.1'
$env:GF_SERVER_HTTP_PORT = '3000'
$env:GF_AUTH_ANONYMOUS_ENABLED = 'true'
$env:GF_AUTH_ANONYMOUS_ORG_ROLE = 'Viewer'
$env:GF_AUTH_DISABLE_LOGIN_FORM = 'true'
$env:GF_SECURITY_ADMIN_PASSWORD = [guid]::NewGuid().ToString('N')
$env:GF_ANALYTICS_REPORTING_ENABLED = 'false'
$env:GF_ANALYTICS_CHECK_FOR_UPDATES = 'false'
$env:GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES = 'false'
$env:GF_PLUGINS_PREINSTALL_DISABLED = 'true'
$env:GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH = "$env:ATLAS_DASHBOARDS/search.json"
function Start-AtlasComponent($label,$exe,$dir,$arguments) {
    $p = Start-Process -FilePath $exe -WindowStyle Hidden -WorkingDirectory $dir -ArgumentList $arguments -PassThru -RedirectStandardOutput "$root/$label.log" -RedirectStandardError "$root/$label.err"
    [pscustomobject]@{component=$label; id=$p.Id; path=(Resolve-Path $exe).Path; started=$p.StartTime.ToFileTimeUtc()}
}
$services = @()
try {
    if ($Cache) {
        $services += Start-AtlasComponent 'redis' "$root/Redis-8.12.2-Windows-x64-msys2/redis-server.exe" $root 'redis-local.conf'
    }
    $services += Start-AtlasComponent 'atlas' $python (Get-Location).Path 'app.py'
    $services += Start-AtlasComponent 'prom' "$prom/prometheus.exe" (Get-Location).Path '--config.file=monitoring/prometheus.yml --storage.tsdb.path=data/monitor/tsdb --storage.tsdb.retention.time=1d --web.listen-address=127.0.0.1:9090'
    $services += Start-AtlasComponent 'grafana' "$grafana/bin/grafana.exe" $grafana 'server'
    $services | ConvertTo-Json | Set-Content "$root/services.json"
    $services | Format-Table component,id
    Write-Output 'http://127.0.0.1:3000/d/atlas-search'
} catch {
    foreach ($svc in $services) { Stop-Process -Id $svc.id -ErrorAction SilentlyContinue }
    throw
}
