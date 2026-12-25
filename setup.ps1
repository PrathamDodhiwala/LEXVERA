param([switch]$SkipDownload)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Check-Exit([string]$Step) { if ($LASTEXITCODE -ne 0) { throw "$Step failed (exit $LASTEXITCODE)." } }
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    py -3.12 -m venv .venv
    Check-Exit 'Python 3.12 virtual environment creation'
}
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $Python -m pip install -r requirements.txt
Check-Exit 'Dependency installation'
& $Python -m pip check
Check-Exit 'Dependency validation'
& $Python -m lexvera setup
Check-Exit 'Account creation'
& $Python -m lexvera demo
Check-Exit 'Fictional smoke-test corpus'
& $Python -m lexvera ingest-official
Check-Exit 'Bundled legal corpus import'
Write-Host 'Opening LEXVERA at http://127.0.0.1:8765'
Start-Process 'http://127.0.0.1:8765'
& $Python -m lexvera serve
