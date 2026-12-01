# Run from PowerShell on Windows; see convert_gguf.md for the Kaggle CPU commands.
param(
    [Parameter(Mandatory)] [string] $LlamaSource,
    [Parameter(Mandatory)] [string] $LlamaBin,
    [string] $Python = (Join-Path $PSScriptRoot '../../.venv/Scripts/python.exe'),
    [string] $ModelDir = 'E:\LawVN-Lab\models\qwen3-1.7b-vietnamese-legal-grpo-phase-2'
)
$ErrorActionPreference = 'Stop'
$repo = 'thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2'
$revision = 'b270ee9f3c8ea72cea9ff0f82ece6b40bb8b67a8'
$converter = Join-Path $LlamaSource 'convert_hf_to_gguf.py'
$quantizer = Join-Path $LlamaBin 'llama-quantize.exe'
foreach ($path in @($converter, $quantizer, $Python)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing required file: $path" }
}

function Invoke-Checked([string] $Exe, [string[]] $Argv) {
    & $Exe @Argv
    if ($LASTEXITCODE -ne 0) { throw "$(Split-Path $Exe -Leaf) exited with code $LASTEXITCODE" }
}

function Assert-Memory {
    $os = Get-CimInstance Win32_OperatingSystem
    if (1 - ($os.FreePhysicalMemory / $os.TotalVisibleMemorySize) -ge 0.85) {
        throw 'RAM use is at least 85%; close other workloads before continuing.'
    }
}

Assert-Memory
$Python = (Resolve-Path -LiteralPath $Python).Path
$converter = (Resolve-Path -LiteralPath $converter).Path
$quantizer = (Resolve-Path -LiteralPath $quantizer).Path
$ModelDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ModelDir)
$source = Join-Path $ModelDir 'hf'
$f16 = Join-Path $ModelDir 'model-f16.gguf'
$partial = Join-Path $ModelDir 'model-Q4_K_M.partial.gguf'
$output = Join-Path $ModelDir 'model-Q4_K_M.gguf'
if (Test-Path -LiteralPath $output) { throw 'Output already exists. Check it or move it before reconverting.' }

$download = @'
import sys
from huggingface_hub import snapshot_download
snapshot_download(sys.argv[1], revision=sys.argv[2], local_dir=sys.argv[3], token=False,
                  allow_patterns=['*.json', '*.jinja', '*.txt', 'model.safetensors'])
'@
Invoke-Checked $Python @('-c', $download, $repo, $revision, $source)
Assert-Memory
Push-Location $ModelDir
try {
    Invoke-Checked $Python @($converter, $source, '--outfile', $f16, '--outtype', 'f16', '--use-temp-file')
    Assert-Memory
    Invoke-Checked $quantizer @($f16, $partial, 'Q4_K_M', '2')
    Move-Item -LiteralPath $partial -Destination $output
    Get-FileHash -Algorithm SHA256 -LiteralPath $output
    Get-Item -LiteralPath $output | Select-Object Name, Length
} finally {
    Pop-Location
}
