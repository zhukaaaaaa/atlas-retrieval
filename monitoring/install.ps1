param([switch]$Cache)
$ErrorActionPreference = 'Stop'
$root = Join-Path (Split-Path $PSScriptRoot) 'data/monitor'
New-Item -ItemType Directory -Path $root -Force | Out-Null
function Install-AtlasTool($url, $digest, $directory) {
    $archive = Join-Path $root ($url.Split('/')[-1])
    if (Test-Path (Join-Path $root $directory)) {
        Write-Output "Keeping existing $directory"
        return
    }
    if (!(Test-Path $archive)) {
        Invoke-WebRequest -Uri $url -OutFile $archive
    }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash -ne $digest) {
        throw "Checksum mismatch for $archive"
    }
    tar.exe -xf $archive -C $root
    if ($LASTEXITCODE -ne 0) { throw "Extraction failed for $archive" }
}
if ($Cache) {
    Install-AtlasTool 'https://github.com/redis-windows/redis-windows/releases/download/8.12.2/Redis-8.12.2-Windows-x64-msys2.zip' '885bbe7c561448d65b7330a74b173a215a9003ef6299eaf765d6e0f9f775c16a' 'Redis-8.12.2-Windows-x64-msys2'
    Copy-Item -LiteralPath "$PSScriptRoot/redis-local.conf" -Destination $root
}
Install-AtlasTool 'https://github.com/prometheus/prometheus/releases/download/v3.17.0/prometheus-3.17.0.windows-amd64.zip' '855e5b8faef5b332da9ee49dd18cb14eaa8e215cdccf0a7e54c3f24cec39f3d9' 'prometheus-3.17.0.windows-amd64'
Install-AtlasTool 'https://github.com/grafana/k6/releases/download/v2.4.0/k6-v2.4.0-windows-amd64.zip' 'aaa90b3afc336faf90172c7addf45c4f41305f6f188e3d564f79466e80ac68e3' 'k6-v2.4.0-windows-amd64'
Install-AtlasTool 'https://dl.grafana.com/grafana/release/13.4.1/grafana_13.4.1_50820429376_windows_amd64.tar.gz' '01e7d5df278d1da4d50d26c22dc32d384723cdde177685500e3e2d8fe56a5dbc' 'grafana-13.4.1'
