# Chạy riêng bản voice; không khởi động lại hay lập chỉ mục dịch vụ dùng chung.
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$py = Join-Path $repo '.venv\Scripts\python.exe'
$env:AGENTIC_DEMO_LOCAL = '1'
$env:DEMO_MODE = 'true'
$env:DEMO_VARIANT = 'voice'
$env:DEMO_LANGFUSE_LOCAL = 'true'
# Dùng cùng Settings.cloud_route() và môi trường như start_demo.ps1 (8011).
# Chỉ dùng Ollama nếu người chạy đặt $env:DEMO_LLM_LOCAL_ONLY = 'true'.
$env:QDRANT_URL = 'http://127.0.0.1:6333'
$env:HF_HOME = 'E:\LawVN-Lab\cache\huggingface'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
$env:OMP_NUM_THREADS = '4'
$env:OPENBLAS_NUM_THREADS = '4'
$env:TOKENIZERS_PARALLELISM = 'false'
Remove-Item Env:QDRANT_PATH -ErrorAction SilentlyContinue
Push-Location (Join-Path $repo 'backend')
try {
    Write-Host 'Voice demo: http://127.0.0.1:9000/ (Ctrl+C to stop)'
    & $py -X utf8 -m uvicorn app.agentic_demo.server:app --host 127.0.0.1 --port 9000 --no-proxy-headers
    if ($LASTEXITCODE -ne 0) { throw "Voice demo exited with code $LASTEXITCODE" }
} finally { Pop-Location }
