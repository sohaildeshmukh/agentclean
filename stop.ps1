# Stop only processes recorded by start.ps1, after checking PID creation times.
$ErrorActionPreference = 'Stop'
$statePath = Join-Path $PSScriptRoot 'work\local-services.json'
if (-not (Test-Path -LiteralPath $statePath)) {
  Write-Host 'No background services are recorded. If you used run.ps1, press Ctrl+C in its terminal.'
  return
}
$state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
foreach ($property in $state.PSObject.Properties) {
  $entry = $property.Value
  $serviceProcess = Get-Process -Id ([int]$entry.pid) -ErrorAction SilentlyContinue
  if ($serviceProcess -and $serviceProcess.StartTime.ToUniversalTime().Ticks.ToString() -eq [string]$entry.startedTicks) {
    # /T also closes the child interpreter created by Windows virtual environments.
    & taskkill.exe /PID ([string]$entry.pid) /T /F | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not stop recorded $($property.Name) process." }
    Write-Host "Stopped $($property.Name)."
  } else {
    Write-Host "Recorded $($property.Name) process has exited; no unrelated process was stopped."
  }
}
Remove-Item -LiteralPath $statePath -Force
