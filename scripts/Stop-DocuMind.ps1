$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$composeArgs = @("--env-file","infrastructure/.env.local","-p","documind-ai",
  "-f","infrastructure/compose.local.yml","-f","infrastructure/compose.application.yml",
  "-f","infrastructure/compose.ollama.yml","-f","infrastructure/compose.ocr.yml")
docker compose @composeArgs stop
if ($LASTEXITCODE -ne 0) { throw "Shutdown failed" }
