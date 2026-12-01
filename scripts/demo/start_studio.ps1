# Chạy Studio local từ môi trường đã cài langgraph-cli[inmem].
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$env:PYTHONPATH = Join-Path $repo 'backend'
$env:DEMO_MODE = 'true'
$env:DEMO_LANGFUSE_LOCAL = 'true'
# Cùng mặc định gateway DAHL với start_demo.ps1; không đọc/in khoá ở đây.
if (-not $env:DEMO_LLM_KEYS_DIR) { $env:DEMO_LLM_KEYS_DIR = 'C:\Users\Admin\Documents\RAG\RAG\keys' }
if (-not $env:CLOUD_LLM_MODEL) { $env:CLOUD_LLM_MODEL = 'zai-org/GLM-5.3-Flash' }
if (-not $env:CLOUD_LLM_FALLBACK_MODELS) { $env:CLOUD_LLM_FALLBACK_MODELS = 'MiniMaxAI/MiniMax-M2.7' }
if (-not $env:CLOUD_LLM_TIMEOUT) { $env:CLOUD_LLM_TIMEOUT = '90' }
$env:QDRANT_URL = 'http://127.0.0.1:6333'
$env:LANGSMITH_TRACING = 'false'
Remove-Item Env:QDRANT_PATH -ErrorAction SilentlyContinue
Write-Host 'API   : http://127.0.0.1:2024/docs'
Write-Host 'Studio: https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024'
Push-Location $repo
try {
  & (Join-Path $repo '.venv\Scripts\langgraph.exe') dev --host 127.0.0.1 --port 2024 --no-browser --no-reload
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally { Pop-Location }
