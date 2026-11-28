# Shared helpers for the StereoBridge PowerShell scripts (dot-source this file).
# Windows PowerShell 5.1 compatible. Keep this file ASCII-only: 5.1 reads BOM-less scripts as ANSI.

$script:ProjectRoot = Split-Path -Parent $PSScriptRoot
$script:VenvPython  = Join-Path $script:ProjectRoot '.venv\Scripts\python.exe'

function Write-SB([string]$Message, [string]$Color = 'Gray') {
    Write-Host "[StereoBridge] $Message" -ForegroundColor $Color
}

function Find-BasePython {
    # Returns the full path of a Python 3.11-3.13 interpreter, or $null.
    # Order: the "py" launcher (3.12, 3.13, 3.11), python on PATH, python.org per-user installs.
    $probe = 'import sys;v=sys.version_info;print(sys.executable) if v[0]==3 and 11<=v[1]<=13 else None'
    $candidates = New-Object System.Collections.Generic.List[object]
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.12', '3.13', '3.11') { $candidates.Add(@('py', "-$v")) }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) { $candidates.Add(@('python')) }
    foreach ($v in '312', '313', '311') {
        $p = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
        if (Test-Path -LiteralPath $p) { $candidates.Add(@($p)) }
    }
    foreach ($c in $candidates) {
        $exe  = $c[0]
        $rest = @($c | Select-Object -Skip 1)
        try { $out = & $exe @rest -c $probe 2>$null } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $out) {
            $path = "$(@($out)[-1])".Trim()
            if ($path -and (Test-Path -LiteralPath $path)) { return $path }
        }
    }
    return $null
}

function Initialize-StereoPython {
    # Makes sure .venv exists and has the runtime dependencies; returns the venv python path.
    # Throws on failure.
    if (-not (Test-Path -LiteralPath $script:VenvPython)) {
        $base = Find-BasePython
        if (-not $base) {
            throw 'Python 3.11, 3.12 or 3.13 was not found. Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".'
        }
        Write-SB "Creating virtual environment with: $base"
        & $base -m venv (Join-Path $script:ProjectRoot '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Creating the virtual environment failed.' }
    }
    & $script:VenvPython -B -c 'import aiohttp, numpy, soundcard' *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-SB 'Installing dependencies from requirements.txt ...'
        & $script:VenvPython -m ensurepip --upgrade
        if ($LASTEXITCODE -ne 0) { throw 'ensurepip failed.' }
        & $script:VenvPython -m pip install -r (Join-Path $script:ProjectRoot 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'pip install -r requirements.txt failed.' }
    }
    return $script:VenvPython
}

function Wait-BeforeExit {
    # Keeps the window open when the script was started by "Run with PowerShell";
    # does nothing when input is redirected (CI, automation).
    if ([Console]::IsInputRedirected) { return }
    Write-Host ''
    Write-Host 'Press any key to close this window...'
    try { [void][Console]::ReadKey($true) } catch { }
}
