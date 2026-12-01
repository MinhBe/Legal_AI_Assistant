# Demo Forms rieng tren loopback; dung lai Qdrant va Langfuse dang chay.
# powershell -ExecutionPolicy Bypass -File scripts\demo\start_forms_demo.ps1
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$py = Join-Path $repo '.venv\Scripts\python.exe'
$logs = Join-Path $repo 'data\demo'
New-Item -ItemType Directory -Path $logs -Force | Out-Null

$env:DEMO_MODE = 'true'; $env:AGENTIC_DEMO_LOCAL = '1'; $env:DEMO_LANGFUSE_LOCAL = 'true'
if (-not $env:DEMO_LLM_KEYS_DIR -and -not $env:DAHL_API_KEY) {
  $env:DEMO_LLM_KEYS_DIR = 'C:\Users\Admin\Documents\RAG\RAG\keys'
}
if (-not $env:CLOUD_LLM_MODEL) { $env:CLOUD_LLM_MODEL = 'zai-org/GLM-5.3-Flash' }
if (-not $env:CLOUD_LLM_FALLBACK_MODELS) { $env:CLOUD_LLM_FALLBACK_MODELS = 'MiniMaxAI/MiniMax-M2.7' }
if (-not $env:CLOUD_LLM_TIMEOUT) { $env:CLOUD_LLM_TIMEOUT = '90' }
if (-not $env:QDRANT_URL) { $env:QDRANT_URL = 'http://127.0.0.1:6333' }
Remove-Item Env:QDRANT_PATH -ErrorAction SilentlyContinue

if (Get-NetTCPConnection -LocalPort 9100 -State Listen -ErrorAction SilentlyContinue) {
  throw 'Cong 9100 dang duoc su dung; dung server cu truoc khi khoi dong lai.'
}
$server = Start-Process -PassThru -FilePath $py -WorkingDirectory (Join-Path $repo 'backend') -WindowStyle Hidden `
  -ArgumentList '-X', 'utf8', '-m', 'uvicorn', 'app.agentic_demo.server:app', '--host', '127.0.0.1', '--port', '9100', '--no-access-log' `
  -RedirectStandardOutput (Join-Path $logs 'forms-server.out') `
  -RedirectStandardError (Join-Path $logs 'forms-server.err')
for ($i = 0; $i -lt 30; $i++) {
  if ($server.HasExited) { break }
  try {
    Invoke-RestMethod 'http://127.0.0.1:9100/api/demo/forms/templates' -Headers @{'X-Demo-Role' = 'admin'} -TimeoutSec 2 | Out-Null
    Write-Host 'Forms: http://127.0.0.1:9100/forms  |  API: http://127.0.0.1:9100/docs'
    return
  } catch { Start-Sleep 1 }
}
throw 'Forms khong len; xem data\demo\forms-server.err'
