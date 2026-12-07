$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.env')) {
    function New-LocalSecret {
        $bytes = New-Object byte[] 48
        $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
        return [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
    }
    $template = [IO.File]::ReadAllText((Join-Path $PSScriptRoot '.env.example'))
    $template = $template.Replace('JWT_SECRET=', ('JWT_SECRET=' + (New-LocalSecret)))
    $template = $template.Replace('DB_PASSWORD=', ('DB_PASSWORD=Lib1!' + (New-LocalSecret)))
    $template = $template.Replace('MINIO_ROOT_PASSWORD=', ('MINIO_ROOT_PASSWORD=' + (New-LocalSecret)))
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot '.env'), $template, (New-Object System.Text.UTF8Encoding $false))
    Write-Host '.env created with random local credentials. For existing Docker volumes, retain their original credentials.'
} else {
    Write-Host '.env already exists; not overwritten.'
}
