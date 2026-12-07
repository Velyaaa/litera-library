$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$webId = docker compose ps --status running --quiet web
if ($LASTEXITCODE -ne 0 -or -not $webId) { throw 'Start the Docker application with .\start.ps1 before backing up.' }
$backupName = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$folder = Join-Path $PSScriptRoot ('backups\' + $backupName)
New-Item -ItemType Directory -Path $folder -ErrorAction Stop | Out-Null
$sqlFile = '/var/opt/mssql/data/library_backup_' + [guid]::NewGuid().ToString('N') + '.bak'
$mount = $folder + ':/backup'
try {
    docker compose stop web
    if ($LASTEXITCODE -ne 0) { throw 'Could not pause the application.' }
    docker compose run --rm --no-deps --user 0 --volume $mount --entrypoint python web tools/backup_library.py create /backup --sql-file $sqlFile
    if ($LASTEXITCODE -ne 0) { throw 'Backup failed. The incomplete folder is retained for diagnosis.' }
    docker compose cp "mssql_db:$sqlFile" (Join-Path $folder 'database.bak')
    if ($LASTEXITCODE -ne 0) { throw 'Could not copy the SQL backup.' }
    docker compose run --rm --no-deps --user 0 --volume $mount --entrypoint python web tools/backup_library.py finalize /backup
    if ($LASTEXITCODE -ne 0) { throw 'Could not finalize backup checksums.' }
} finally {
    # Only this run's exact, generated temporary file is removed.
    if ($sqlFile -match '^/var/opt/mssql/data/library_backup_[a-f0-9]{32}\.bak$') {
        docker compose exec -T mssql_db rm -f -- $sqlFile
    }
    docker compose up -d --no-deps --wait --wait-timeout 120 web
    if ($LASTEXITCODE -ne 0) { throw 'The application did not restart. Run .\start.ps1.' }
}
& (Join-Path $PSScriptRoot 'verify-backup.ps1') -BackupFolder $folder
Write-Host "Backup and restore check completed: $folder"
