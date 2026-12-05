# Start installed local services in the background. Closing VS Code will not stop them.
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$statePath = Join-Path $projectRoot 'work\local-services.json'
New-Item -ItemType Directory -Path (Split-Path $statePath) -Force | Out-Null
$state = @{}
if (Test-Path -LiteralPath $statePath) {
  $saved = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
  foreach ($property in $saved.PSObject.Properties) { $state[$property.Name] = $property.Value }
}
function Save-ServiceState($name, $process) {
  $state[$name] = @{ pid = $process.Id; startedTicks = $process.StartTime.ToUniversalTime().Ticks.ToString() }
  $state | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding UTF8
}
function Wait-Endpoint($url, $process) {
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if ($process -and $process.HasExited) { throw 'Service exited during startup. See the startup error log in the project folder.' }
    try {
      $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 1
      if ($response.StatusCode -eq 200) { return }
    } catch {}
    Start-Sleep -Milliseconds 500
  }
  throw "Service did not become ready: $url. See the startup logs."
}
$apiBusy = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($apiBusy) {
  try { $runtime = Invoke-RestMethod 'http://127.0.0.1:8000/api/runtime' -TimeoutSec 3 }
  catch { throw 'Port 8000 is occupied by an unresponsive or different service. No process was stopped.' }
  if ($runtime.service -ne 'AgentClean') { throw 'Port 8000 belongs to a different service.' }
  Write-Host 'AgentClean backend is already running.'
} else {
  $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
  if (-not (Test-Path -LiteralPath $python)) { throw 'Dependencies are not installed. Run .\run.ps1 for first-time setup.' }
  $api = Start-Process -FilePath $python -ArgumentList @('-B','-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000') -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $projectRoot 'backend-startup.log') -RedirectStandardError (Join-Path $projectRoot 'backend-startup-error.log')
  Save-ServiceState 'backend' $api
  Wait-Endpoint 'http://127.0.0.1:8000/api/runtime' $api
}
$webBusy = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
if ($webBusy) {
  try { $page = Invoke-WebRequest 'http://127.0.0.1:3000/' -TimeoutSec 10 -UseBasicParsing }
  catch { throw 'Port 3000 is occupied but the page is not responding. No process was stopped.' }
  if ($page.Content -notmatch 'AI Agent Clean|AgentClean') { throw 'Port 3000 appears to belong to another app.' }
  Write-Host 'AgentClean frontend is already running.'
} else {
  $webRoot = Join-Path $projectRoot 'web'
  if (-not (Test-Path -LiteralPath (Join-Path $webRoot 'node_modules\next\dist\bin\next'))) { throw 'Frontend packages are missing. Run .\run.ps1 for first-time setup.' }
  $web = Start-Process -FilePath (Get-Command node.exe).Source -ArgumentList @('node_modules/next/dist/bin/next','dev','--hostname','127.0.0.1','--port','3000') -WorkingDirectory $webRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $projectRoot 'web-startup.log') -RedirectStandardError (Join-Path $projectRoot 'web-startup-error.log')
  Save-ServiceState 'frontend' $web
  Wait-Endpoint 'http://127.0.0.1:3000/' $web
}
Write-Host 'AgentClean is ready: http://127.0.0.1:3000/'
Write-Host 'Services remain running after this terminal closes. Use .\stop.ps1 to stop services started by this launcher.'
