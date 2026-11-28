<#
.SYNOPSIS
    Builds the Windows release: release\StereoBridge-v<version>-windows-x64.zip (+ .sha256).

.DESCRIPTION
    1. Uses the project's .venv (created when missing) and installs requirements-build.txt (PyInstaller).
    2. Runs the unit tests (skip with -SkipTests).
    3. Builds a single-file StereoBridge.exe with PyInstaller (web page, icon and version info embedded).
    4. Smoke-tests the executable: --version, then a short --demo4 run checking /health and the web page.
    5. Packs the exe, launchers, usage notes, LICENSE and third-party licences into the zip.

.EXAMPLE
    .\build-release.ps1
.EXAMPLE
    .\build-release.ps1 -SkipTests
#>
param([switch]$SkipTests)

. (Join-Path $PSScriptRoot 'scripts\Common.ps1')
$root = $script:ProjectRoot

try { $py = Initialize-StereoPython } catch { Write-SB $_.Exception.Message 'Red'; exit 1 }

& $py -B -c 'import PyInstaller' *> $null
if ($LASTEXITCODE -ne 0) {
    Write-SB 'Installing build dependencies from requirements-build.txt ...'
    & $py -m pip install -r (Join-Path $root 'requirements-build.txt')
    if ($LASTEXITCODE -ne 0) { Write-SB 'pip install failed.' 'Red'; exit 1 }
}

$version = (& $py -B (Join-Path $root 'scripts\release.py') version).Trim()
Write-SB "Building StereoBridge $version" 'Cyan'

if (-not $SkipTests) {
    & (Join-Path $root 'run-tests.ps1')
    if ($LASTEXITCODE -ne 0) { Write-SB 'Tests failed - release not built.' 'Red'; exit 1 }
}

$build = Join-Path $root 'build'
$dist = Join-Path $root 'dist'
foreach ($d in $build, $dist) { if (Test-Path $d) { Remove-Item $d -Recurse -Force } }
New-Item -ItemType Directory -Force $build | Out-Null
$versionFile = Join-Path $build 'version-info.txt'
& $py -B (Join-Path $root 'scripts\release.py') version-info $versionFile

Push-Location $root
try {
    & $py -m PyInstaller --noconfirm --clean --onefile --console --name StereoBridge `
        --icon (Join-Path $root 'packaging\windows\StereoBridge.ico') `
        --version-file $versionFile `
        --add-data "$(Join-Path $root 'web');web" `
        --collect-data soundcard `
        --distpath $dist --workpath (Join-Path $build 'work') --specpath $build `
        (Join-Path $root 'server.py')
    if ($LASTEXITCODE -ne 0) { Write-SB 'PyInstaller failed.' 'Red'; exit 1 }
} finally { Pop-Location }

$exe = Join-Path $dist 'StereoBridge.exe'

# ---- smoke test: the packaged program starts, serves the page and produces audio packets ----
$reported = (& $exe --version 2>&1 | Out-String).Trim()
if ($reported -ne "StereoBridge $version") { Write-SB "Unexpected --version output: $reported" 'Red'; exit 1 }
$port = 18799
$proc = Start-Process -FilePath $exe -ArgumentList '--demo4', '--host', '127.0.0.1', '--port', $port, '--no-persist', '--pin', '123456' `
    -PassThru -WindowStyle Hidden
$ok = $false
try {
    for ($i = 0; $i -lt 40 -and -not $ok; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $h = Invoke-RestMethod "http://127.0.0.1:$port/health" -TimeoutSec 2
            $page = Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing -TimeoutSec 2
            $ok = $h.ok -and $h.version -eq $version -and $h.packets_captured -gt 0 -and $page.Content -match 'StereoBridge'
        } catch { }
    }
} finally {
    Get-CimInstance Win32_Process -Filter "Name = 'StereoBridge.exe'" | Where-Object { $_.ExecutablePath -eq $exe } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}
if (-not $ok) { Write-SB 'Smoke test failed: the packaged server did not answer /health and /.' 'Red'; exit 1 }
Write-SB 'Smoke test passed (--version, /health, web page, audio packets).' 'Green'

& $py -B (Join-Path $root 'scripts\release.py') package $exe (Join-Path $root 'release')
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-SB "Release ready in $(Join-Path $root 'release')" 'Green'
