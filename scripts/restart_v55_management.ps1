# Restart only the two local LawVN services. Keep all case/agent rows.
$ErrorActionPreference='Stop'
$root='E:\LawVN-Lab'
$repo="$root\source\lawvn-integrated"
Set-Location "$repo\backend"
$env:PYTHONUTF8='1';$env:PYTHONDONTWRITEBYTECODE='1';$env:TEMP="$root\temp";$env:TMP=$env:TEMP
$env:LAWVN_LOCAL_LAB='1'
$env:LAWVN_LAB_DB_ENV="$root\services\local-p0-b01\postgres.env"
$env:LAWVN_LAB_TEST_REPORT="$root\artifacts\local-p0-b01-tests.json"
$headers=@{'X-LawVN-Demo-Account'='admin'}
$cases=Invoke-RestMethod 'http://127.0.0.1:8766/api/desk/cases' -Headers $headers -TimeoutSec 5
if(@($cases|Where-Object {$_.status -in @('RUNNING','QUEUED')}).Count){throw 'Active inference; do not stop'}
$s=Invoke-RestMethod 'http://127.0.0.1:8765/api/state' -TimeoutSec 5
if($s.worker_auto -or @($s.tasks|Where-Object {$_.run.status -in @('RUNNING','QUEUED')}).Count){throw 'Active legacy jobs; do not stop'}
$dump="$root\backups\local-lab-before-management-$(Get-Date -Format yyyyMMdd-HHmmss).dump"
docker exec lawvn-local-p0-db pg_dump -U lawvn_lab -d lawvn_lab -Fc -f /tmp/lawvn-management-backup.dump
if($LASTEXITCODE -ne 0){throw 'Database backup failed'}
docker cp lawvn-local-p0-db:/tmp/lawvn-management-backup.dump $dump
if($LASTEXITCODE -ne 0){throw 'Backup copy failed'}
docker exec lawvn-local-p0-db rm /tmp/lawvn-management-backup.dump
Get-FileHash -Algorithm SHA256 $dump | Format-List
$oldProcs=@()
foreach($spec in @(@(8766,'local_v55'),@(8765,'local_preview'))){
 $port=[int]$spec[0];$module=$spec[1]
 $old=Get-NetTCPConnection -State Listen -LocalPort $port | Select-Object -First 1
 $pr=Get-CimInstance Win32_Process -Filter "ProcessId=$($old.OwningProcess)"
 if($pr.CommandLine -notmatch [regex]::Escape("uvicorn app.legal_b."+$module+":app")){throw "Unexpected process on port $port"}
 $oldProcs+=$old.OwningProcess
}
foreach($oldPid in $oldProcs){Stop-Process -Id $oldPid}
Start-Sleep -Milliseconds 800
foreach($spec in @(@(8765,'local_preview','local-p0-b01','server.pid'),@(8766,'local_v55','local-v55','v55-server.pid'))){
 $port=$spec[0];$module=$spec[1];$log=$spec[2];$pf=$spec[3]
 $p=Start-Process -FilePath (Get-Command python).Source -ArgumentList @('-m','uvicorn',('app.legal_b.'+$module+':app'),'--host','127.0.0.1','--port',"$port",'--no-access-log') -WorkingDirectory "$repo\backend" -RedirectStandardOutput "$root\logs\$log-server.out.log" -RedirectStandardError "$root\logs\$log-server.err.log" -PassThru
 $p.Id|Set-Content "$root\services\local-p0-b01\$pf"
 $ok=$false
 for($i=0;$i -lt 18;$i++){
  try{$h=Invoke-RestMethod "http://127.0.0.1:$port/api/health" -TimeoutSec 2;$h|ConvertTo-Json -Compress;$ok=$true;break}catch{Start-Sleep -Seconds 1}
 }
 if(!$ok){Get-Content "$root\logs\$log-server.err.log" -Tail 25;throw "Service $port failed"}
}
Write-Output "READY DB_BACKUP=$dump"
