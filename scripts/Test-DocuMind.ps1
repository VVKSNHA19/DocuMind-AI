$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$env:DOCUMIND_ALLOW_REMOTE_CALLS = "NO"
$env:AWS_MODE = "mock"
$env:DOCUMIND_EMBEDDINGS = "hash"
$env:DOCUMIND_DIMENSIONS = "1024"
$env:DOCUMIND_VECTORS = "local"
$env:DOCUMIND_GENERATION = "extractive"
$env:DOCUMIND_OCR = "fixture"
$env:DOCUMIND_STORAGE = "local"
$env:DOCUMIND_RERANK = "lexical"
$env:DOCUMIND_VISION = "NO"
$env:DOCUMIND_TRACING = "NO"
$env:DOCUMIND_API_KEY = ""
$env:DOCUMIND_REQUIRE_API_KEY = "NO"
$env:ENABLE_CLOUD_SERVICES = "false"
$env:ENABLE_CLOUD_TESTS = "false"
$root = Join-Path $PWD.Path ".pytest-tmp"
New-Item -ItemType Directory -Path $root -Force | Out-Null
$run = Join-Path $root ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path ".\outputs" -Force | Out-Null
& ".\.venv\Scripts\python.exe" -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependency conflict" }
& ".\.venv\Scripts\python.exe" -m pytest -q --basetemp $run --junitxml ".\outputs\final_regression.xml"
if ($LASTEXITCODE -ne 0) { throw "Regression tests failed" }
