<#
.SYNOPSIS
  One command to run OwnClipping Studio: installs dependencies if needed, starts the backend
  and frontend together, and opens the browser. Press Ctrl+C to stop both.
#>
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'
$appUrl = 'http://localhost:5173'
# The backend and the Vite proxy read the same variable.
$backendPort = if ($env:OWNCLIPPING_PORT) { [int]$env:OWNCLIPPING_PORT } else { 8000 }

<# Stops with an explanation when another program already listens on a port the app needs. #>
function Assert-PortFree([int]$port) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $listener) { return }
    $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
    Write-Host "Port $port is already used by $($owner.ProcessName) (process $($listener.OwningProcess))." -ForegroundColor Yellow
    Write-Host 'Is the app already running? Close it first. See "Ports in use" in README.md.'
    exit 1
}

Assert-PortFree $backendPort
Assert-PortFree 5173

& (Join-Path $PSScriptRoot 'check-tools.ps1')
if ($LASTEXITCODE -ne 0) { exit 1 }

<# Creates the backend virtual environment and installs requirements when they changed. #>
function Install-BackendDependencies {
    if (-not (Test-Path $venvPython)) {
        Write-Host 'Creating Python virtual environment...'
        python -m venv (Join-Path $backend '.venv')
    }
    $requirements = Join-Path $backend 'requirements-dev.txt'
    $stamp = Join-Path $backend '.venv\.requirements-hash'
    $hash = (Get-FileHash $requirements).Hash + (Get-FileHash (Join-Path $backend 'requirements.txt')).Hash
    if (-not (Test-Path $stamp) -or (Get-Content $stamp -Raw) -ne $hash) {
        Write-Host 'Installing backend dependencies...'
        & $venvPython -m pip install --quiet --disable-pip-version-check -r $requirements
        if ($LASTEXITCODE -ne 0) { throw 'Backend dependency install failed.' }
        Set-Content -Path $stamp -Value $hash -NoNewline
    }
}

<# Runs `npm ci` when node_modules is missing or older than the lock file. #>
function Install-FrontendDependencies {
    $modules = Join-Path $frontend 'node_modules'
    $lock = Join-Path $frontend 'package-lock.json'
    if (-not (Test-Path $modules) -or (Get-Item $lock).LastWriteTime -gt (Get-Item $modules).LastWriteTime) {
        Write-Host 'Installing frontend dependencies...'
        Push-Location $frontend
        try {
            npm ci
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency install failed.' }
        } finally { Pop-Location }
    }
}

Install-BackendDependencies
Install-FrontendDependencies

# Second check: now the venv exists, so this verifies the yt-dlp package inside it.
& (Join-Path $PSScriptRoot 'check-tools.ps1')
if ($LASTEXITCODE -ne 0) { exit 1 }

$backendProcess = $null
$frontendProcess = $null
try {
    Write-Host "Starting backend on http://127.0.0.1:$backendPort ..."
    $backendProcess = Start-Process -FilePath $venvPython -ArgumentList '-m', 'app' `
        -WorkingDirectory $backend -NoNewWindow -PassThru
    Write-Host "Starting frontend on $appUrl ..."
    $frontendProcess = Start-Process -FilePath 'npm.cmd' -ArgumentList 'run', 'dev', '--', '--host', '127.0.0.1' `
        -WorkingDirectory $frontend -NoNewWindow -PassThru

    Start-Sleep -Seconds 3
    Start-Process $appUrl
    Write-Host 'Running. Press Ctrl+C to stop.'
    while (-not $backendProcess.HasExited -and -not $frontendProcess.HasExited) {
        Start-Sleep -Seconds 1
    }
    Write-Host 'A server stopped unexpectedly; shutting down.' -ForegroundColor Yellow
} finally {
    foreach ($process in @($backendProcess, $frontendProcess)) {
        if ($process -and -not $process.HasExited) {
            # /T also ends child processes (Vite and Uvicorn spawn workers).
            taskkill /PID $process.Id /T /F | Out-Null
        }
    }
}
