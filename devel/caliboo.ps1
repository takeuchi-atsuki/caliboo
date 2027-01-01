# Windows PowerShell 5.1 / PowerShell 7. Docker Desktop.
param(
    [ValidateSet('start', 'db', 'test', 'check', 'status', 'down', 'shared-start', 'shared-status', 'shared-down')]
    [string]$Action = 'start'
)
$ErrorActionPreference = 'Stop'

function Invoke-CalibooCompose {
    & docker compose --env-file deploy/docker/compose-vars -f $file @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed ($LASTEXITCODE)." }
}

$file = 'deploy/docker/compose.yaml'
$variable = 'PGPASSWORD'
$prompt = 'Local PostgreSQL password'
if ($Action -like 'shared-*') {
    $file = 'deploy/docker/compose.shared.yaml'
    $variable = 'CALIBOO_DATABASE_URL'
    $prompt = 'Shared application PostgreSQL URL'
    $Action = $Action.Substring(7)
}
$previous = [Environment]::GetEnvironmentVariable($variable)
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    if ($Action -notin 'status', 'down' -and -not $previous) {
        $secret = Read-Host $prompt -AsSecureString
        try {
            $credential = [System.Net.NetworkCredential]::new('', $secret)
            if (-not $credential.Password) { throw 'Empty input.' }
            [Environment]::SetEnvironmentVariable($variable, $credential.Password)
        } finally {
            $secret.Dispose()
        }
    }
    switch ($Action) {
        'start' { Invoke-CalibooCompose up -d --build --wait --wait-timeout 180 }
        'db' {
            Invoke-CalibooCompose up -d --wait db
            Invoke-CalibooCompose run --rm --build migrate
        }
        'test' { Invoke-CalibooCompose run --rm --build test }
        'check' { Invoke-CalibooCompose run --rm --build migrate python -m caliboo_api.migrate check }
        'status' { Invoke-CalibooCompose --profile test ps -a }
        'down' { Invoke-CalibooCompose --profile test down }
    }
} finally {
    [Environment]::SetEnvironmentVariable($variable, $previous)
    Pop-Location
}
