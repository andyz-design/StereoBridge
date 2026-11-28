# Four-channel test tones: FL 440 / FR 660 / SL 880 / SR 1320 Hz.
. (Join-Path $PSScriptRoot 'scripts\Common.ps1')
& (Join-Path $PSScriptRoot 'run-stereo.ps1') --demo4 @args
$code = $LASTEXITCODE
if ($code -ne 0) { Wait-BeforeExit }
exit $code
