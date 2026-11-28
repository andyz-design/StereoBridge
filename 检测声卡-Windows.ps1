# List playback devices and channel counts; tells you whether real 4.0 is possible.
. (Join-Path $PSScriptRoot 'scripts\Common.ps1')
& (Join-Path $PSScriptRoot 'run-stereo.ps1') --probe @args
$code = $LASTEXITCODE
Wait-BeforeExit
exit $code
