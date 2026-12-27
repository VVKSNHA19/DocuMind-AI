# Normal PowerShell. Launches only the isolated DocuMind API on 8002.
$ErrorActionPreference = "Stop"
Set-Location "E:\Partition_Tools\DocuMind-AI"
$python = ".\.venv\Scripts\python.exe"
$db = @'
from dotenv import dotenv_values
from sqlalchemy.engine import URL
config = dotenv_values("infrastructure/.env.local")
print(URL.create("postgresql+psycopg",username=config["POSTGRES_USER"],
    password=config["POSTGRES_PASSWORD"],host="127.0.0.1",port=5434,
    database=config["POSTGRES_DB"]).render_as_string(hide_password=False))
'@ | & $python -
if ($LASTEXITCODE -ne 0 -or -not $db) { throw "Local database configuration failed" }
$env:DATABASE_URL = $db.Trim()
Remove-Variable db
$env:REDIS_URL = "redis://127.0.0.1:6381/0"
$env:DOCUMIND_ALLOW_REMOTE_CALLS = "NO"
$env:DOCUMIND_EMBEDDINGS = "hash"
$env:DOCUMIND_VECTORS = "local"
$env:DOCUMIND_GENERATION = "extractive"
$env:DOCUMIND_OCR = "fixture"
$env:DOCUMIND_STORAGE = "local"
$env:DOCUMIND_RERANK = "lexical"
$env:DOCUMIND_DIMENSIONS = "1024"
$env:DOCUMIND_VISION = "NO"
$env:DOCUMIND_TRACING = "NO"
$env:DOCUMIND_REQUIRE_API_KEY = "NO"
$env:DOCUMIND_API_KEY = ""
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
