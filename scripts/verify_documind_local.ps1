$ErrorActionPreference = "Stop"
Set-Location "E:\Partition_Tools\DocuMind-AI"
$Python = ".\.venv\Scripts\python.exe"
& $Python -m pip check
if ($LASTEXITCODE -ne 0) { throw "Dependency check failed" }
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
$h = Invoke-RestMethod "http://127.0.0.1:8002/health"
if ($h.status -ne "healthy") { throw "API health not healthy" }
Invoke-RestMethod "http://127.0.0.1:8002/api/v1/intelligence/status" | ConvertTo-Json
docker ps --format "table {{.Names}}	{{.Status}}	{{.Ports}}"
git status --short
