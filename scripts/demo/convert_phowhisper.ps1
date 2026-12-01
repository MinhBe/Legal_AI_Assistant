param(
    [ValidateSet('tiny', 'base', 'small')]
    [string]$Size = 'small'
)

$ErrorActionPreference = 'Stop'
$Size = $Size.ToLowerInvariant()
$OutputDir = "E:\LawVN-Lab\models\phowhisper-$Size-ct2"
$Converter = Join-Path $PSScriptRoot '..\..\.venv\Scripts\ct2-transformers-converter.exe'
if (-not (Test-Path -LiteralPath $Converter -PathType Leaf)) {
    $Converter = (Get-Command ct2-transformers-converter -CommandType Application).Source
}
if (Test-Path -LiteralPath $OutputDir) {
    throw "Output directory already exists: $OutputDir"
}

$env:HF_HOME = 'E:\LawVN-Lab\cache\huggingface'
$env:HF_HUB_CACHE = Join-Path $env:HF_HOME 'hub'
$env:HUGGINGFACE_HUB_CACHE = $env:HF_HUB_CACHE
$env:TRANSFORMERS_CACHE = $env:HF_HUB_CACHE
& $Converter --model "vinai/PhoWhisper-$Size" --output_dir $OutputDir --quantization int8 `
    --copy_files tokenizer.json preprocessor_config.json
if ($LASTEXITCODE -ne 0) {
    throw "Conversion failed (exit $LASTEXITCODE): $OutputDir"
}
