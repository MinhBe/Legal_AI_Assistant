# Khởi động bộ demo agentic: Qdrant server + Langfuse local + API /api/demo (cổng 8011).
# Chạy từ gốc repo:  powershell -ExecutionPolicy Bypass -File scripts\demo\start_demo.ps1
# Không in khoá; khoá Langfuse local nằm trong data\demo\langfuse_local.keys (gitignore).
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$py = Join-Path $repo '.venv\Scripts\python.exe'

function Wait-Url($url, $tries = 30) {
  for ($i = 0; $i -lt $tries; $i++) {
    try { Invoke-RestMethod $url -TimeoutSec 2 | Out-Null; return $true } catch { Start-Sleep 2 }
  }
  return $false
}

# 1. Qdrant server (container tạo sẵn; nếu chưa có thì tạo bằng compose profile rag)
if (-not (docker ps -a --format '{{.Names}}' | Select-String -SimpleMatch 'lawvn-qdrant')) {
  docker compose -f (Join-Path $repo 'docker-compose.yml') --profile rag up -d qdrant
} else { docker start lawvn-qdrant | Out-Null }
if (-not (Wait-Url 'http://127.0.0.1:6333/')) { throw 'Qdrant không lên ở 127.0.0.1:6333' }
Write-Host 'Qdrant  : http://127.0.0.1:6333/dashboard'

# 2. Langfuse local (container do scripts/demo/start_langfuse.py tạo)
$lf = docker ps -a --format '{{.Names}}' | Select-String 'langfuse' | Select-Object -First 1
if ($lf) { docker start $lf.ToString().Trim() | Out-Null }
if (Wait-Url 'http://127.0.0.1:3002/api/public/health') { Write-Host 'Langfuse: http://127.0.0.1:3002' }
else { Write-Warning 'Langfuse chưa lên; demo vẫn chạy, trace chỉ ghi JSON local.' }

# 3. API demo
$env:DEMO_MODE = 'true'; $env:AGENTIC_DEMO_LOCAL = '1'; $env:DEMO_LANGFUSE_LOCAL = 'true'
# LLM: gateway DAHL với thư mục key ngoài repo (router xoay key); GLM-5.3-Flash nhanh nhất khi đo.
if (-not $env:DEMO_LLM_KEYS_DIR) { $env:DEMO_LLM_KEYS_DIR = 'C:\Users\Admin\Documents\RAG\RAG\keys' }
if (-not $env:CLOUD_LLM_MODEL) { $env:CLOUD_LLM_MODEL = 'zai-org/GLM-5.3-Flash' }
if (-not $env:CLOUD_LLM_FALLBACK_MODELS) { $env:CLOUD_LLM_FALLBACK_MODELS = 'MiniMaxAI/MiniMax-M2.7' }
if (-not $env:CLOUD_LLM_TIMEOUT) { $env:CLOUD_LLM_TIMEOUT = '90' }
$env:QDRANT_URL = 'http://127.0.0.1:6333'; Remove-Item Env:QDRANT_PATH -ErrorAction SilentlyContinue
$backend = Join-Path $repo 'backend'
Start-Process -FilePath $py -WorkingDirectory $backend -WindowStyle Hidden `
  -ArgumentList '-X', 'utf8', '-m', 'uvicorn', 'app.agentic_demo.server:app', '--host', '127.0.0.1', '--port', '8011', '--no-access-log' `
  -RedirectStandardOutput (Join-Path $repo 'data\demo\demo-server.out') `
  -RedirectStandardError (Join-Path $repo 'data\demo\demo-server.err')
if (-not (Wait-Url 'http://127.0.0.1:8011/health')) { throw 'API demo không lên; xem data\demo\demo-server.err' }
Write-Host 'Runner  : http://127.0.0.1:8011/runner'
Write-Host 'API     : http://127.0.0.1:8011/docs  (header X-Demo-Role: user|lawyer|developer|admin)'
Write-Host 'Kịch bản: .venv\Scripts\python.exe -X utf8 scripts\demo\run_showcase.py  (cần QDRANT_URL như trên)'
