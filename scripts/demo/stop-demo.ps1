<#
.SYNOPSIS
  Gracefully stop the ADORA Instructor Demonstration processes (and optionally Docker containers).
.DESCRIPTION
  Stops FastAPI, local Next.js fallback, and the email worker while preserving all PostgreSQL,
  Redis, local media, document, email-sink, and Gemini ledger data on disk.
#>
[CmdletBinding()]
param(
  [string]$RunDir = "F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime",
  [switch]$StopContainers
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PythonExe = Join-Path $RepoRoot "services\api\.venv\Scripts\python.exe"
$RuntimeScript = Join-Path $RepoRoot "scripts\v2_local_runtime.py"

$stopArgs = @($RuntimeScript, "stop", "--run", $RunDir)
if ($StopContainers) { $stopArgs += "--stop-containers" }

& $PythonExe @stopArgs
if ($LASTEXITCODE -ne 0) {
  throw "stop-demo failed (exit $LASTEXITCODE)"
}
