$ErrorActionPreference = 'Stop'
Set-Location 'E:\Partition_Tools\DocuMind-AI'
$python = '.\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'DocuMind virtual environment missing' }
$env:DOCUMIND_ALLOW_REMOTE_CALLS = 'NO'
$env:ENABLE_CLOUD_SERVICES = 'false'
$env:ENABLE_CLOUD_TESTS = 'false'
$env:AWS_MODE = 'mock'
$env:DOCUMIND_EMBEDDINGS = 'hash'
$env:DOCUMIND_VECTORS = 'local'
$env:DOCUMIND_GENERATION = 'extractive'
$env:DOCUMIND_OCR = 'fixture'
$env:DOCUMIND_STORAGE = 'local'
$env:DOCUMIND_TRACING = 'NO'
$env:DOCUMIND_VISION = 'NO'
$env:DOCUMIND_RERANK = 'lexical'
$env:ENABLE_LANGFUSE = 'false'
if (Test-Path Env:DOCKER_CONFIG) { Remove-Item Env:DOCKER_CONFIG }
$composeArgs = @('--env-file','infrastructure/.env.local','-f','infrastructure/compose.local.yml','-f','infrastructure/compose.application.yml','-p','documind-ai')
& docker compose @composeArgs config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose configuration failed' }
& docker compose @composeArgs ps
if ($LASTEXITCODE -ne 0) { throw 'Compose status failed' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed' }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Test suite failed' }
$health = Invoke-RestMethod 'http://127.0.0.1:8002/health' -TimeoutSec 15
if ($health.status -ne 'healthy') { throw 'API unhealthy' }
$status = Invoke-RestMethod 'http://127.0.0.1:8002/api/v1/intelligence/status' -TimeoutSec 15
if ($status.cloud_permitted -ne $false) { throw 'Expected local mock mode' }
$dash = Invoke-WebRequest 'http://127.0.0.1:8503/_stcore/health' -UseBasicParsing -TimeoutSec 15
if ($dash.StatusCode -ne 200) { throw 'Dashboard unhealthy' }
& $python -m evaluation.documind_benchmark
if ($LASTEXITCODE -ne 0) { throw 'Local benchmark failed' }
$report = [ordered]@{
    checked_at = (Get-Date).ToString('o')
    regression = 'passed'
    dependencies = 'passed'
    api = $health.status
    dashboard = $dash.StatusCode
    local_provider_status = $status
    local_benchmark = (Get-Content '.\outputs\documind_benchmark_summary.json' -Raw | ConvertFrom-Json)
    live_services = $null
    ragas = $null
    ecs = 'not provisioned by this procedure'
    github_actions = 'verify separately on GitHub'
}
# Older Windows PowerShell has no ConvertFrom-Json -AsHashtable.
if (Test-Path '.\outputs\documind_live_checks.json') {
    $report.live_services = Get-Content '.\outputs\documind_live_checks.json' -Raw | ConvertFrom-Json
}
if (Test-Path '.\outputs\documind_ragas_live_summary.json') {
    $report.ragas = Get-Content '.\outputs\documind_ragas_live_summary.json' -Raw | ConvertFrom-Json
}
$report | ConvertTo-Json -Depth 15 | Set-Content '.\outputs\documind_final_verification.json' -Encoding UTF8
Get-Content '.\outputs\documind_final_verification.json'
git status --short
