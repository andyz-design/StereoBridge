# StereoBridge launcher (PowerShell port of run-stereo.cmd).
# Finds Python 3.11-3.13, creates .venv, installs requirements.txt when needed, then starts server.py.
# Every argument is passed through to server.py, e.g.:
#   .\run-stereo.ps1 --demo4 --host 192.168.1.55
# Listens on 127.0.0.1 unless you pass --host (the last --host wins).

. (Join-Path $PSScriptRoot 'scripts\Common.ps1')

try {
    $py = Initialize-StereoPython
} catch {
    Write-SB $_.Exception.Message 'Red'
    exit 1
}

& $py -B -u (Join-Path $script:ProjectRoot 'server.py') --host 127.0.0.1 @args
exit $LASTEXITCODE
