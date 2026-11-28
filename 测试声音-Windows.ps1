# Stereo test tones: L 440 Hz / R 660 Hz (rear channels silent).
. (Join-Path $PSScriptRoot 'scripts\Common.ps1')
& (Join-Path $PSScriptRoot 'run-stereo.ps1') --demo @args
$code = $LASTEXITCODE
if ($code -ne 0) { Wait-BeforeExit }
exit $code
