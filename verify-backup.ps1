param([Parameter(Mandatory = $true)][string]$BackupFolder)
$ErrorActionPreference = 'Stop'
$folder = (Resolve-Path -LiteralPath $BackupFolder -ErrorAction Stop).Path
Set-Location -LiteralPath $PSScriptRoot
$mount = $folder + ':/backup'
$sqlFile = '/var/opt/mssql/data/library_restore_' + [guid]::NewGuid().ToString('N') + '.bak'
docker compose run --rm --no-deps --user 0 --volume $mount --entrypoint python web tools/backup_library.py check /backup
if ($LASTEXITCODE -ne 0) { throw 'Backup is incomplete or its checksums do not match.' }
try {
    docker compose cp (Join-Path $folder 'database.bak') "mssql_db:$sqlFile"
    if ($LASTEXITCODE -ne 0) { throw 'Could not stage the backup for restore verification.' }
    docker compose run --rm --no-deps --user 0 --volume $mount --entrypoint python web tools/backup_library.py verify /backup --sql-file $sqlFile
    if ($LASTEXITCODE -ne 0) { throw 'Restore verification failed. The existing library has not been replaced.' }
} finally {
    if ($sqlFile -match '^/var/opt/mssql/data/library_restore_[a-f0-9]{32}\.bak$') {
        docker compose exec -T mssql_db rm -f -- $sqlFile
    }
}
