$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Resolve-Path "$PSScriptRoot\..")
$logDir = Join-Path (Get-Location) "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$out = Join-Path $logDir "web-8080.out.log"
$err = Join-Path $logDir "web-8080.err.log"
& ".\.venv\Scripts\python.exe" -m pa_agent.web *> $out 2> $err
