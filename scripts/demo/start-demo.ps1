<#
.SYNOPSIS
  Start the ADORA Instructor Demonstration backend, email worker, and local Next.js fallback.
.DESCRIPTION
  Starts PostgreSQL, Redis, FastAPI (127.0.0.1:8160), email worker (local_sink default), and
  local Next.js fallback (127.0.0.1:3160). Enforces constant-time server-to-server origin
  authentication, hides FastAPI /docs & /openapi.json, sets ADORA_PUBLIC_WEB_ORIGIN to the
  trusted Vercel HTTPS origin, and explicitly activates bounded live Gemini (unless -OfflineOnly
  is passed). Never auto-activates closed Brevo or R2 campaigns.
#>
[CmdletBinding()]
param(
  [string]$RunDir = "F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime",
  [string]$SecretsDir = "F:\Coding\Adora System Mega Project\adora-local-secrets",
  [string]$PublicWebOrigin = "https://adora-system-five.vercel.app",
  [string[]]$ExtraTrustedOrigins = @(),
  [string]$GeminiEnvFile = "",
  [switch]$OfflineOnly,
  [switch]$DisableOriginAuth,
  [switch]$EnableR2ReadOnly,
  [string]$R2EnvFile = "F:\Coding\Adora System Mega Project\adora-local-secrets\r2.env"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "services\api\.venv\Scripts\python.exe"
$RuntimeScript = Join-Path $RepoRoot "scripts\v2_local_runtime.py"
$StateFile = Join-Path $RunDir "v2-runtime.json"

if (-not (Test-Path $StateFile)) {
  throw "Instructor demo runtime not prepared at $RunDir. Run scripts\demo\prepare-demo.ps1 first."
}
docker info 1>$null 2>$null
if ($LASTEXITCODE -ne 0) {
  throw "Docker daemon is not running. Start Docker Desktop first."
}

$startArgs = @(
  $RuntimeScript, "start",
  "--run", $RunDir,
  "--public-web-origin", $PublicWebOrigin,
  "--disable-api-docs"
)

foreach ($extra in $ExtraTrustedOrigins) {
  if ($extra -and $extra.Trim().Length -gt 0) {
    $startArgs += @("--extra-trusted-origin", $extra.Trim())
  }
}

if (-not $DisableOriginAuth) {
  $OriginAuthEnv = Join-Path $SecretsDir "demo-origin-auth.env"
  if (-not (Test-Path $OriginAuthEnv)) {
    throw "Origin auth secret file missing at $OriginAuthEnv. Run prepare-demo.ps1 first."
  }
  $startArgs += @("--origin-auth-env", $OriginAuthEnv, "--require-origin-auth")
}

if (-not $OfflineOnly) {
  $ActivePointer = Join-Path $RunDir "gemini-demo-auth\active-gemini-auth.json"
  if (-not (Test-Path $ActivePointer)) {
    throw "Active Gemini demo authorization missing at $ActivePointer. Run prepare-demo.ps1 first."
  }
  $ptr = Get-Content $ActivePointer -Raw | ConvertFrom-Json
  $startArgs += @(
    "--enable-demo-gemini",
    "--gemini-approval-file", [string]$ptr.approval_file,
    "--gemini-ledger-file", [string]$ptr.ledger_file
  )
  if ($GeminiEnvFile -and (Test-Path $GeminiEnvFile)) {
    $startArgs += @("--gemini-env", $GeminiEnvFile)
  }
}

if ($EnableR2ReadOnly) {
  if (-not (Test-Path $R2EnvFile)) {
    throw "External R2 env file not found at $R2EnvFile"
  }
  $startArgs += @("--media-storage-provider", "r2", "--enable-r2", "--r2-env", $R2EnvFile)
} else {
  $startArgs += @("--media-storage-provider", "local")
}

Write-Host "[start-demo] Launching ADORA instructor demo runtime (email=local_sink, media=$(if ($EnableR2ReadOnly) {'r2'} else {'local'}), gemini=$(if ($OfflineOnly) {'DISABLED'} else {'BOUNDED_LIVE'}), origin_auth=$(if ($DisableOriginAuth) {'DISABLED'} else {'REQUIRED'}))..."
& $PythonExe @startArgs
if ($LASTEXITCODE -ne 0) {
  throw "start-demo failed (exit $LASTEXITCODE). Inspect logs under $RunDir\logs"
}
