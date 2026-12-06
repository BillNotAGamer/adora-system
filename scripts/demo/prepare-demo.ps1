<#
.SYNOPSIS
  Prepare the dedicated ADORA Instructor Demonstration runtime outside the Git repository.
.DESCRIPTION
  Provisions disposable PostgreSQL (15490), Redis (16410), FastAPI (8160), and local Next.js
  fallback (3160), applies all Alembic migrations through 0010_cloud_media_assets, audits the
  schema, dataset manifest, commerce catalog (ADORA-PLANNING-DEMO / 100000 VND), and PDF engine,
  generates an external high-entropy origin-auth secret outside Git if absent, and initializes a
  fresh time-bounded Gemini instructor-demo authorization + ledger.
#>
[CmdletBinding()]
param(
  [string]$RunDir = "F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime",
  [string]$WorkspaceDir = "F:\Coding\Adora System Mega Project\adora-data-workspace",
  [string]$SecretsDir = "F:\Coding\Adora System Mega Project\adora-local-secrets",
  [int]$PostgresPort = 15490,
  [int]$RedisPort = 16410,
  [int]$ApiPort = 8160,
  [int]$WebPort = 3160,
  [string]$GeminiModel = "gemini-3.5-flash-lite",
  [int]$GeminiMaxCalls = 24,
  [int]$GeminiMaxHours = 6,
  [double]$GeminiMaxCostUsd = 1.50,
  [switch]$UseExistingBuild,
  [switch]$ForceNewGeminiAuth
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "services\api\.venv\Scripts\python.exe"
$RuntimeScript = Join-Path $RepoRoot "scripts\v2_local_runtime.py"

if (-not (Test-Path $PythonExe)) {
  throw "Backend virtual environment not found at $PythonExe"
}
if (-not (Test-Path $WorkspaceDir)) {
  throw "External ADORA data workspace not found at $WorkspaceDir"
}

# Verify Docker daemon is reachable
docker info 1>$null 2>$null
if ($LASTEXITCODE -ne 0) {
  throw "Docker daemon is not running. Start Docker Desktop first, then re-run prepare-demo.ps1."
}

# Ensure external secrets directory exists and generate high-entropy origin-auth secret outside Git
New-Item -ItemType Directory -Force -Path $SecretsDir | Out-Null
$OriginAuthEnv = Join-Path $SecretsDir "demo-origin-auth.env"
if (-not (Test-Path $OriginAuthEnv)) {
  $bytes = New-Object byte[] 36
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
  $hex = ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLowerInvariant()
  @(
    "# ADORA Instructor Demo Server-to-Server Origin Secret (outside Git - NEVER commit)"
    "ADORA_ORIGIN_AUTH_SECRET=$hex"
  ) | Set-Content -Path $OriginAuthEnv -Encoding UTF8
  Write-Host "[prepare-demo] Generated new external origin-auth secret file: $OriginAuthEnv"
} else {
  Write-Host "[prepare-demo] Reusing existing external origin-auth secret file: $OriginAuthEnv"
}

$StateFile = Join-Path $RunDir "v2-runtime.json"
if (-not (Test-Path $StateFile)) {
  # Verify preferred ports are free before provisioning fresh runtime
  foreach ($port in @($PostgresPort, $RedisPort, $ApiPort, $WebPort)) {
    $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($busy) {
      throw "Port 127.0.0.1:$port is already in use. Free the port or pass custom port parameters."
    }
  }
  Write-Host "[prepare-demo] Provisioning fresh instructor demo runtime at $RunDir ..."
  $prepArgs = @(
    $RuntimeScript, "prepare",
    "--run", $RunDir,
    "--ports", "$PostgresPort", "$RedisPort", "$ApiPort", "$WebPort",
    "--workspace", $WorkspaceDir
  )
  if ($UseExistingBuild) { $prepArgs += "--use-existing-build" }
  & $PythonExe @prepArgs
  if ($LASTEXITCODE -ne 0) { throw "Runtime prepare failed (exit $LASTEXITCODE)" }
} else {
  Write-Host "[prepare-demo] Existing runtime detected at $RunDir - running safe migration & verification..."
  & $PythonExe $RuntimeScript migrate --run $RunDir
  if ($LASTEXITCODE -ne 0) { throw "Runtime migrate failed (exit $LASTEXITCODE)" }
}

# Verify migration head, dataset manifest, commerce catalog, and PDF renderer
& $PythonExe $RuntimeScript migrate --run $RunDir
if ($LASTEXITCODE -ne 0) { throw "Post-prepare verification failed (exit $LASTEXITCODE)" }

# Create a fresh time-bounded Gemini authorization + ledger outside Git (never reuse expired ledgers)
$AuthDir = Join-Path $RunDir "gemini-demo-auth"
$ActivePointer = Join-Path $AuthDir "active-gemini-auth.json"
$NeedNewAuth = $ForceNewGeminiAuth -or (-not (Test-Path $ActivePointer))
if (-not $NeedNewAuth) {
  try {
    $ptr = Get-Content $ActivePointer -Raw | ConvertFrom-Json
    $appr = Get-Content $ptr.approval_file -Raw | ConvertFrom-Json
    $nowUnix = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if ([long]$appr.expires_unix -le ($nowUnix + 300)) {
      Write-Host "[prepare-demo] Previous Gemini demo authorization expired or expiring soon; creating fresh window..."
      $NeedNewAuth = $true
    }
  } catch {
    $NeedNewAuth = $true
  }
}

if ($NeedNewAuth) {
  Write-Host "[prepare-demo] Initializing fresh bounded Gemini demo authorization ($GeminiModel, max $GeminiMaxCalls calls, $GeminiMaxHours h, max `$$GeminiMaxCostUsd USD)..."
  $authOut = & $PythonExe $RuntimeScript init-gemini-demo-auth `
    --run $RunDir `
    --model $GeminiModel `
    --max-calls $GeminiMaxCalls `
    --max-hours $GeminiMaxHours `
    --max-cost-usd $GeminiMaxCostUsd
  if ($LASTEXITCODE -ne 0) { throw "Gemini demo auth initialization failed (exit $LASTEXITCODE)" }
  $authOut | Set-Content -Path $ActivePointer -Encoding UTF8
  Write-Output $authOut
} else {
  Write-Host "[prepare-demo] Active unexpired Gemini demo authorization preserved: $ActivePointer"
  Get-Content $ActivePointer -Raw | Write-Output
}

Write-Host ""
Write-Host "[prepare-demo] READY. Next steps:"
Write-Host "  1. Provision synthetic demo accounts (set passwords in env vars first, never hardcoded):"
Write-Host "     `$env:DEMO_ADMIN_PW = '<strong-password-12+>'; & '$PythonExe' '$RuntimeScript' bootstrap-admin --run '$RunDir' --email 'admin.demo@adora-demo.dev' --display-name 'ADORA Demo Admin' --role super_admin --password-env DEMO_ADMIN_PW"
Write-Host "     `$env:DEMO_CUST_PW  = '<strong-password-12+>'; & '$PythonExe' '$RuntimeScript' bootstrap-customer --run '$RunDir' --email 'traveler.demo@adora-demo.dev' --display-name 'Minh Anh (Demo)' --password-env DEMO_CUST_PW"
Write-Host "  2. Start the demo backend + local fallback: powershell -ExecutionPolicy Bypass -File scripts\demo\start-demo.ps1"
