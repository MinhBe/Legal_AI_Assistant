# Chạy Studio local từ môi trường đã cài langgraph-cli[inmem].
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$env:PYTHONPATH = Join-Path $repo 'backend'
$env:DEMO_MODE = 'true'
$env:DEMO_LANGFUSE_LOCAL = 'true'
$env:QDRANT_URL = 'http://127.0.0.1:6333'
$env:LANGSMITH_TRACING = 'false'
Remove-Item Env:QDRANT_PATH -ErrorAction SilentlyContinue
Write-Host 'API   : http://127.0.0.1:2024/docs'
Write-Host 'Studio: https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024'
Push-Location $repo
try {
  & (Join-Path $repo '.venv\Scripts\langgraph.exe') dev --host 127.0.0.1 --port 2024 --no-browser
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally { Pop-Location }
