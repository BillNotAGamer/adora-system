<#
.SYNOPSIS
  Run Alembic migrations and schema/dataset/commerce verification on an existing ADORA demo runtime.
.DESCRIPTION
  Creates a validated pg_dump backup inside <RunDir>\backups before running migrations unless
  -SkipBackup is specified, then executes `alembic upgrade head`,
  `alembic check`, `scripts/audit_schema.py`, dataset manifest check, commerce catalog check,
  and PDF renderer check.
#>
[CmdletBinding()]
param(
  [string]$RunDir = "F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime",
  [switch]$SkipBackup
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "services\api\.venv\Scripts\python.exe"
$RuntimeScript = Join-Path $RepoRoot "scripts\v2_local_runtime.py"
$StateFile = Join-Path $RunDir "v2-runtime.json"

if (-not (Test-Path $StateFile)) {
  throw "Runtime metadata not found at $StateFile. Run prepare-demo.ps1 first."
}
docker info 1>$null 2>$null
if ($LASTEXITCODE -ne 0) {
  throw "Docker daemon is not running. Start Docker Desktop first."
}

$state = Get-Content $StateFile -Raw | ConvertFrom-Json
$pgContainer = [string]$state.containers.postgres
$dbName = [string]$state.database

if (-not $SkipBackup) {
  docker start $pgContainer 1>$null 2>$null
  for ($i = 0; $i -lt 30; $i++) {
    docker exec $pgContainer pg_isready -U adora -d $dbName 1>$null 2>$null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Milliseconds 500
  }
  $backupDir = Join-Path $RunDir "backups"
  New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
  $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
  $dumpPath = Join-Path $backupDir "pre-migrate-$stamp.sql"
  Write-Host "[migrate-demo] Creating validated pre-migration backup: $dumpPath"
  docker exec $pgContainer pg_dump -U adora -d $dbName > $dumpPath
  if ($LASTEXITCODE -ne 0 -or (Get-Item $dumpPath).Length -lt 256) {
    throw "Pre-migration pg_dump backup failed or produced an empty file."
  }
  $hash = (Get-FileHash $dumpPath -Algorithm SHA256).Hash.ToLowerInvariant()
  Write-Host "[migrate-demo] Backup verified ($((Get-Item $dumpPath).Length) bytes, sha256=$hash)"
}

& $PythonExe $RuntimeScript migrate --run $RunDir
if ($LASTEXITCODE -ne 0) {
  throw "Database migration/verification failed (exit $LASTEXITCODE)"
}
