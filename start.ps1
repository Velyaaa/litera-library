$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
& .\setup.ps1
$sqlImage = docker image ls --quiet online-library-mssql:2022-fts
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and retry.' }
if (-not $sqlImage) {
    docker compose build mssql_db
    if ($LASTEXITCODE -ne 0) { throw 'SQL Server image build failed.' }
}
docker compose build web
if ($LASTEXITCODE -ne 0) { throw 'Application image build failed.' }
docker compose up -d --wait --wait-timeout 240
if ($LASTEXITCODE -ne 0) { throw 'Docker services failed to start. Start Docker Desktop and retry.' }
Write-Host 'Library ready: http://127.0.0.1:8000 . Stop with: docker compose stop'
