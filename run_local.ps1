# One-command local launcher for VeriKnow AI (Backend + Built React UI)
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

if (-not (Test-Path "venv\Scripts\python.exe")) {
    Write-Error "Virtual environment not found at $RootDir\venv. Create it with Python 3.11 and run pip install -r requirements.txt."
}

$env:DATABASE_URL = "sqlite+pysqlite:///./veriknow_local.db"
$env:USE_IN_MEMORY_QDRANT = "true"
$env:USE_LOCAL_HASH_EMBEDDINGS = "true"
$env:ALLOW_DEV_AUTH_BYPASS = "true"

Write-Host "Starting VeriKnow AI locally at http://127.0.0.1:8000" -ForegroundColor Green
Write-Host "Swagger API Docs: http://127.0.0.1:8000/docs" -ForegroundColor Cyan

& ".\venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
