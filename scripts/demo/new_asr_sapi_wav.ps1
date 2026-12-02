# Tạo fixture benchmark tổng hợp; không chấm chất lượng ASR tiếng Việt.
param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference = 'Stop'
$folder = (New-Item -ItemType Directory -Path $Directory -Force).FullName
$voice = New-Object -ComObject SAPI.SpVoice
$english = $voice.GetVoices('Language=409')
if ($english.Count -lt 1) { throw 'Không có SAPI English (US) trên máy.' }
$voice.Voice = $english.Item(0)
$samples = @(
    'Can I ask a question about the probation period at work?',
    'I work for a small company and need to know how to request time off. Should I speak to my manager or write an email first?',
    'This recording is a synthetic example for measuring speech recognition speed only. It does not contain any personal information. We will compare the load time and the memory usage of two models on the same audio, then replay one recording at its original speed.'
)
for ($i = 0; $i -lt $samples.Count; $i++) {
    $stream = New-Object -ComObject SAPI.SpFileStream
    $format = $stream.Format
    $format.Type = 18  # SAFT16kHz16BitMono
    $stream.Format = $format
    $path = Join-Path $folder "sapi-$($i+1).wav"
    $stream.Open($path, 3, $false) # SSFMCreateForWrite
    try {
        $voice.AudioOutputStream = $stream
        [void]$voice.Speak($samples[$i])
    } finally { $stream.Close() }
    Write-Output $path
}
