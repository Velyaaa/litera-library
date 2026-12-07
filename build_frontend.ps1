$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pnpmCommand = Get-Command pnpm -ErrorAction SilentlyContinue
if (-not $pnpmCommand) {
    throw 'Install Node.js 22.12+ and pnpm, then retry.'
}
$pnpmPath = $pnpmCommand.Source
if (-not (Test-Path -LiteralPath 'frontend\node_modules')) {
    & $pnpmPath --dir frontend install --frozen-lockfile --ignore-scripts
    if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
}
& $pnpmPath --dir frontend build
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
