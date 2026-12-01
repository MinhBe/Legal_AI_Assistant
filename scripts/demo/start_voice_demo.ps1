# Chạy riêng bản voice; không khởi động lại hay lập chỉ mục dịch vụ dùng chung.
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$py = Join-Path $repo '.venv\Scripts\python.exe'
$env:AGENTIC_DEMO_LOCAL = '1'
$env:DEMO_MODE = 'true'
$env:DEMO_VARIANT = 'voice'
if (-not (Test-Path Env:DEMO_ASR_MODEL_VI)) {
    $pho = 'E:\LawVN-Lab\models\phowhisper-small-ct2'
    $env:DEMO_ASR_MODEL_VI = if (Test-Path -LiteralPath $pho -PathType Container) { $pho } else { 'small' }
}
if (-not (Test-Path Env:DEMO_ASR_MODEL_OTHER)) { $env:DEMO_ASR_MODEL_OTHER = 'small' }
$env:DEMO_LANGFUSE_LOCAL = 'true'
# Dùng cùng Settings.cloud_route() và môi trường như start_demo.ps1 (8011).
# Chỉ dùng Ollama nếu người chạy đặt $env:DEMO_LLM_LOCAL_ONLY = 'true'.
# LLM: gateway DAHL với thư mục key ngoài repo (router xoay key); GLM-5.3-Flash nhanh nhất khi đo.
if (-not $env:DEMO_LLM_KEYS_DIR) { $env:DEMO_LLM_KEYS_DIR = 'C:\Users\Admin\Documents\RAG\RAG\keys' }
if (-not $env:CLOUD_LLM_MODEL) { $env:CLOUD_LLM_MODEL = 'zai-org/GLM-5.3-Flash' }
if (-not $env:CLOUD_LLM_FALLBACK_MODELS) { $env:CLOUD_LLM_FALLBACK_MODELS = 'MiniMaxAI/MiniMax-M2.7' }
if (-not $env:CLOUD_LLM_TIMEOUT) { $env:CLOUD_LLM_TIMEOUT = '90' }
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
    & $py -X utf8 -m uvicorn app.agentic_demo.server:app --host 127.0.0.1 --port 9000 --no-proxy-headers --ws-max-size 6400 --ws-max-queue 16
    if ($LASTEXITCODE -ne 0) { throw "Voice demo exited with code $LASTEXITCODE" }
} finally { Pop-Location }
