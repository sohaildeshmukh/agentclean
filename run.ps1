$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { python -m venv (Join-Path $projectRoot '.venv') }
& $python -m pip install -r (Join-Path $projectRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Python dependencies could not be installed.' }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Install Node.js 20.9 or newer, then reopen PowerShell and run this script again.' }
$nodeVersion = [version](node -p 'process.versions.node')
if ($nodeVersion -lt [version]'20.9') { throw 'This frontend requires Node.js 20.9 or newer. Upgrade Node.js and reopen PowerShell.' }
if (-not (Test-Path (Join-Path $projectRoot 'web\node_modules'))) {
  Push-Location (Join-Path $projectRoot 'web')
  try { npm.cmd install; if ($LASTEXITCODE -ne 0) { throw 'Frontend packages could not be installed.' } }
  finally { Pop-Location }
}
& (Join-Path $projectRoot 'start.ps1')
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw 'Startup failed. Check the service logs.' }
Start-Process 'http://127.0.0.1:3000/dashboard'
