# Play about 1 s on each physical channel of the Windows default output (FL, FR, BL, BR, ...).
. (Join-Path $PSScriptRoot 'scripts\Common.ps1')
& (Join-Path $PSScriptRoot 'run-stereo.ps1') --play-test @args
$code = $LASTEXITCODE
Wait-BeforeExit
exit $code
