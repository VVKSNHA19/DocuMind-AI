# Start the existing project, never other compose projects.
param([switch]$Build)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repo
$null = Invoke-RestMethod "http://127.0.0.1:11434/api/version" -TimeoutSec 5
$composeArgs = @("--env-file","infrastructure/.env.local","-p","documind-ai",
  "-f","infrastructure/compose.local.yml","-f","infrastructure/compose.application.yml",
  "-f","infrastructure/compose.ollama.yml","-f","infrastructure/compose.ocr.yml")
docker compose @composeArgs config --quiet
if ($LASTEXITCODE -ne 0) { throw "Invalid compose configuration" }
if ($Build) {
    docker compose @composeArgs build api
    if ($LASTEXITCODE -ne 0) { throw "Build failed" }
}
docker compose @composeArgs up -d --no-build --wait --wait-timeout 180
if ($LASTEXITCODE -ne 0) { throw "Container startup failed" }
$status = Invoke-RestMethod "http://127.0.0.1:8002/api/v1/intelligence/status" -TimeoutSec 30
$status | ConvertTo-Json
if ($status.embedding -ne "nomic-embed-text" -or $status.dimension -ne 768 -or
    $status.generation -ne "ollama" -or $status.ocr -ne "tesseract" -or $status.cloud_permitted) {
    throw "Unexpected provider configuration"
}
$dashboardReady = $false

for ($attempt = 1; $attempt -le 8; $attempt++) {

    $healthBody = curl.exe `
        --noproxy "*" `
        --fail `
        --silent `
        --max-time 10 `
        "http://127.0.0.1:8503/_stcore/health"

    if (
        $LASTEXITCODE -eq 0 -and
        ($healthBody -join "").Trim() -eq "ok"
    ) {
        $dashboardReady = $true
        break
    }

    Start-Sleep -Seconds 3
}

if (-not $dashboardReady) {
    throw "Streamlit dashboard health check failed."
}

Write-Host "Streamlit dashboard healthy" -ForegroundColor Green
Write-Host "Dashboard: http://127.0.0.1:8503" -ForegroundColor Green

