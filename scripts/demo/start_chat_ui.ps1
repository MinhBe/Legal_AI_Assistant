# Agent Chat UI chính thức, checkout ngoài repo. Chạy Studio 2024 trước.
param(
  [ValidateSet('chat', 'draft')][string]$Assistant = 'chat',
  [switch]$Install
)
$ErrorActionPreference = 'Stop'
$app = 'E:\LawVN-Lab\apps\agent-chat-ui'
$upstream = 'https://github.com/langchain-ai/agent-chat-ui.git'
if (-not (Test-Path (Join-Path $app '.git'))) {
  if (-not $Install) { throw 'Chưa có checkout Agent Chat UI. Chạy lại với -Install.' }
  & git clone $upstream $app
  if ($LASTEXITCODE) { throw 'Không clone được Agent Chat UI.' }
}

Push-Location $app
try {
  $origin = & git remote get-url origin
  if ($LASTEXITCODE -or $origin -ne $upstream) { throw 'Checkout không trỏ tới repo Agent Chat UI chính thức.' }
  $commit = & git rev-parse HEAD
  if ($LASTEXITCODE) { throw 'Không xác định được commit Agent Chat UI.' }
  Write-Host "Agent Chat UI commit: $commit"
  if (-not (Test-Path 'pnpm-lock.yaml')) { throw 'Thiếu pnpm-lock.yaml của upstream.' }

  $env:NEXT_PUBLIC_API_URL = 'http://127.0.0.1:2024'
  $env:NEXT_PUBLIC_ASSISTANT_ID = $Assistant
  $env:NEXT_PUBLIC_AUTH_SCHEME = ''
  $env:NEXT_TELEMETRY_DISABLED = '1'
  $env:DO_NOT_TRACK = '1'
  $env:LANGSMITH_TRACING = 'false'
  if (Get-Command pnpm.cmd -ErrorAction SilentlyContinue) {
    $pnpmCommand = 'pnpm.cmd'; $pnpmArgs = @()
  } elseif (Get-Command corepack.cmd -ErrorAction SilentlyContinue) {
    $pnpmCommand = 'corepack.cmd'; $pnpmArgs = @('pnpm')
  } else { throw 'Cần pnpm hoặc Corepack có sẵn; script không cài package toàn cục.' }

  if ($Install) {
    & $pnpmCommand @pnpmArgs install --frozen-lockfile
    if ($LASTEXITCODE) { throw 'Không cài được dependency theo lockfile upstream.' }
  }
  Write-Host "Chat UI : http://127.0.0.1:3005/?assistantId=$Assistant"
  & $pnpmCommand @pnpmArgs dev --hostname 127.0.0.1 --port 3005
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally { Pop-Location }
