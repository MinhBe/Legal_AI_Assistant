# Start the single-operator local preview; never touches production.
$ErrorActionPreference = 'Stop'
$Repo = Split-Path $PSScriptRoot -Parent
$LabRoot = Split-Path (Split-Path $Repo -Parent) -Parent
$Backend = Join-Path $Repo 'backend'
$Service = Join-Path $LabRoot 'services\local-p0-b01'
$env:LAWVN_LOCAL_LAB='1'
$env:LAWVN_LAB_DB_ENV=Join-Path $Service 'postgres.env'
$env:LAWVN_LAB_TEST_REPORT=Join-Path $LabRoot 'artifacts\local-p0-b01-tests.json'
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:TEMP=Join-Path $LabRoot 'temp'
$env:TMP=$env:TEMP
if(!(Test-Path $env:LAWVN_LAB_DB_ENV)){throw 'Lab database credentials missing'}
try {
    $h=Invoke-RestMethod 'http://127.0.0.1:8765/api/health' -TimeoutSec 2
    if($h.database -eq 'lawvn_lab') {Write-Output 'Already running: http://127.0.0.1:8765';exit 0}
} catch {}
if(Get-NetTCPConnection -State Listen -LocalPort 8765 -ErrorAction SilentlyContinue){throw 'Port 8765 occupied'}
docker start lawvn-local-p0-db | Out-Null
if($LASTEXITCODE -ne 0){throw 'Lab database not available'}
for($i=0;$i -lt 20;$i++){
    docker exec lawvn-local-p0-db pg_isready -U lawvn_lab -d lawvn_lab | Out-Null
    if($LASTEXITCODE -eq 0){break}
    Start-Sleep -Seconds 1
}
$p=Start-Process -FilePath (Get-Command python).Source -ArgumentList @('-m','uvicorn','app.legal_b.local_preview:app','--host','127.0.0.1','--port','8765','--no-access-log') -WorkingDirectory $Backend -RedirectStandardOutput (Join-Path $LabRoot 'logs\local-p0-b01-server.out.log') -RedirectStandardError (Join-Path $LabRoot 'logs\local-p0-b01-server.err.log') -PassThru
$p.Id | Set-Content (Join-Path $Service 'server.pid')
for($i=0;$i -lt 15;$i++){
    try{$h=Invoke-RestMethod 'http://127.0.0.1:8765/api/health' -TimeoutSec 2; if($h.database -eq 'lawvn_lab'){Write-Output 'Ready: http://127.0.0.1:8765';exit 0}}catch{}
    Start-Sleep -Seconds 1
}
throw 'Preview startup failed; inspect logs on E:'
