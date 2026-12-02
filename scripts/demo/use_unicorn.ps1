# Nối endpoint Unicorn-R3 trên Kaggle vào demo 8011 sau mỗi lần bật kernel.
# Dùng:  powershell -ExecutionPolicy Bypass -File scripts\demo\use_unicorn.ps1 -Line "LAWVN_ENDPOINT url=https://... key_sha256=xxxxxxxx"
# Dòng LAWVN_ENDPOINT lấy trong log kernel minhart/lawvn-unicorn-serve trên Kaggle (không chứa khoá).
param([Parameter(Mandatory = $true)][string]$Line)
$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$keyFile = Join-Path $repo 'data\demo\kaggle\keyds\lawvn_unicorn.key'
if (-not (Test-Path $keyFile)) { throw "Thiếu $keyFile (khoá chỉ nằm trên máy này)." }
# Khoá chỉ đi vào biến môi trường của tiến trình, không in ra màn hình.
$env:LAWVN_UNICORN_KEY = ([IO.File]::ReadAllText($keyFile)).Trim()
[IO.File]::WriteAllText((Join-Path $repo 'data\demo\kaggle\serve.log'), "$Line`n")
& (Join-Path $repo '.venv\Scripts\python.exe') -X utf8 (Join-Path $repo 'scripts\demo\kaggle_endpoint.py') --sync-neon
if ($LASTEXITCODE) { throw 'Không cập nhật được cấu hình endpoint; xem thông báo trên.' }
# Khởi động lại API 8011 để nhận khoá; tuyến: Kaggle Unicorn -> DAHL -> Space 1.7B.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'agentic_demo\.server.*8011' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Confirm:$false }
Start-Sleep 2
& (Join-Path $PSScriptRoot 'start_demo.ps1')
