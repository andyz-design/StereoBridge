<#
.SYNOPSIS
    Runs the StereoBridge automated tests with the project's .venv.

.DESCRIPTION
    Creates .venv / installs requirements-dev.txt (pytest) when needed, then runs pytest on tests\.
    -E2E additionally runs the browser end-to-end test (tests\e2e_browser.py), which needs
    Playwright + Chromium:  .venv\Scripts\python.exe -m pip install "playwright==1.58.0"
                            (newer releases renamed the private module tests\e2e_browser.py patches)
                            .venv\Scripts\python.exe -m playwright install chromium

.EXAMPLE
    .\run-tests.ps1
.EXAMPLE
    .\run-tests.ps1 -E2E -ScreenshotDir .\shots
.EXAMPLE
    .\run-tests.ps1 -k surround          # extra arguments go to pytest
#>
param(
    [switch]$E2E,
    [string]$ScreenshotDir,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$PytestArgs
)

. (Join-Path $PSScriptRoot 'scripts\Common.ps1')

try {
    $py = Initialize-StereoPython
} catch {
    Write-SB $_.Exception.Message 'Red'
    exit 1
}

& $py -B -c 'import pytest' *> $null
if ($LASTEXITCODE -ne 0) {
    Write-SB 'Installing test dependencies from requirements-dev.txt ...'
    & $py -m pip install -r (Join-Path $script:ProjectRoot 'requirements-dev.txt')
    if ($LASTEXITCODE -ne 0) { Write-SB 'pip install -r requirements-dev.txt failed.' 'Red'; exit 1 }
}

Push-Location $script:ProjectRoot
try {
    Write-SB 'Unit tests (pytest) ...' 'Cyan'
    & $py -B -m pytest -q -p no:cacheprovider tests @PytestArgs
    $unitCode = $LASTEXITCODE

    $browserCode = 0
    if ($E2E) {
        Write-SB 'Browser end-to-end test ...' 'Cyan'
        & $py -B -c 'import playwright' *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-SB 'Playwright is not installed. Run:' 'Red'
            Write-SB '  .venv\Scripts\python.exe -m pip install "playwright==1.58.0"' 'Red'
            Write-SB '  .venv\Scripts\python.exe -m playwright install chromium' 'Red'
            $browserCode = 1
        } else {
            $browserArgs = @()
            if ($ScreenshotDir) { $browserArgs += $ScreenshotDir }
            & $py -B tests\e2e_browser.py @browserArgs
            $browserCode = $LASTEXITCODE
        }
    }
} finally {
    Pop-Location
}

if ($unitCode -eq 0 -and $browserCode -eq 0) {
    Write-SB 'All requested tests passed.' 'Green'
    exit 0
}
Write-SB "Tests failed (pytest exit $unitCode, e2e exit $browserCode)." 'Red'
exit 1
