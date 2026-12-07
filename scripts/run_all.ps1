# One-command replay: migrate -> seed 50k -> pytest -> bench -> (optional) AC spot checks.
# Prereqs: Python 3.11+, a reachable PostgreSQL 16 (pg_trgm is created by the migration).
# Required env: CRM_DATABASE_URL, CRM_TEST_DATABASE_URL. Optional: CRM_BASE_URL.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

foreach ($name in @("CRM_DATABASE_URL", "CRM_TEST_DATABASE_URL")) {
    if (-not [Environment]::GetEnvironmentVariable($name)) {
        throw "missing environment variable: $name"
    }
}

$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } elseif (Test-Path ".venv/bin/python") { ".venv/bin/python" } else { "python" }
$env:PYTHONPATH = Join-Path $root "src"
$env:PYTHONIOENCODING = "utf-8"

Write-Host "== 1/5 alembic upgrade head"
& $py -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "alembic failed" }

Write-Host "== 2/5 seed 50000 fictional companies"
& $py scripts/seed.py --rows 50000 --reset
if ($LASTEXITCODE -ne 0) { throw "seed failed" }

Write-Host "== 3/5 pytest"
& $py -m pytest -q --junitxml=artifacts/pytest.xml
if ($LASTEXITCODE -ne 0) { throw "pytest failed" }

Write-Host "== 4/5 bench (AC2: p95 must stay under 200 ms)"
& $py scripts/bench.py --iterations 300 --warmup 50
if ($LASTEXITCODE -ne 0) { throw "bench failed" }

Write-Host "== 5/5 AC spot checks (in-process ASGI, same routes as the service)"
& $py scripts/ac_check.py
if ($LASTEXITCODE -ne 0) { throw "ac_check failed" }

if ([Environment]::GetEnvironmentVariable("CRM_BASE_URL")) {
    Write-Host "== extra: AC spot checks over real HTTP at CRM_BASE_URL"
    & $py scripts/ac_check.py --base $env:CRM_BASE_URL
    if ($LASTEXITCODE -ne 0) { throw "ac_check (http) failed" }
}

Write-Host "ALL STEPS PASSED"