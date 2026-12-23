<#
.SYNOPSIS
  Verify health, migrations, origin authentication, API-docs hiding, and Gemini budget on the demo runtime.
#>
[CmdletBinding()]
param(
  [string]$RunDir = "F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime",
  [string]$SecretsDir = "F:\Coding\Adora System Mega Project\adora-local-secrets"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "services\api\.venv\Scripts\python.exe"
$RuntimeScript = Join-Path $RepoRoot "scripts\v2_local_runtime.py"

$checkArgs = @($RuntimeScript, "check", "--run", $RunDir)
$OriginAuthEnv = Join-Path $SecretsDir "demo-origin-auth.env"
if (Test-Path $OriginAuthEnv) {
  $checkArgs += @("--origin-auth-env", $OriginAuthEnv)
}

& $PythonExe @checkArgs
if ($LASTEXITCODE -ne 0) {
  throw "check-demo reported a health or security check failure (exit $LASTEXITCODE)"
}
