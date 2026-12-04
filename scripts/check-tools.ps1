<#
.SYNOPSIS
  Checks that Python, Node, FFmpeg and Deno are installed, and that the yt-dlp Python package is
  installed in the backend virtual environment (the only yt-dlp the app uses). Prints how to
  install anything that is missing (Windows, winget). Deno is the JavaScript runtime yt-dlp
  needs to read YouTube.
.OUTPUTS
  Exit code 0 when everything is present, 1 otherwise.
#>
$ErrorActionPreference = 'Stop'

$script:Missing = 0

<# Returns the first line printed by a command, or $null when the command does not exist. #>
function Get-ToolVersion {
    param([string]$Command, [string[]]$Arguments)
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) { return $null }
    try {
        $output = & $Command @Arguments 2>&1 | Select-Object -First 1
        return "$output".Trim()
    } catch {
        return $null
    }
}

<# Returns the yt-dlp package version from the backend venv, 'pending' when the venv does not
   exist yet (start.ps1 creates it), or $null when the venv exists but has no yt-dlp. #>
function Get-VenvYtDlpVersion {
    $venvPython = Join-Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'backend') '.venv\Scripts\python.exe'
    if (-not (Test-Path $venvPython)) { return 'pending' }
    $version = & $venvPython -c "from importlib import metadata; print(metadata.version('yt-dlp'))" 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return "$version".Trim()
}

<# Prints one status line and, when the tool is missing, the exact install command. #>
function Write-ToolStatus {
    param([string]$Name, [string]$Version, [string]$InstallHint)
    if ($Version) {
        Write-Host ("  [ok]      {0,-8} {1}" -f $Name, $Version) -ForegroundColor Green
    } else {
        $script:Missing++
        Write-Host ("  [missing] {0,-8} install with:  {1}" -f $Name, $InstallHint) -ForegroundColor Yellow
    }
}

Write-Host 'OwnClipping Studio - tool check'

$python = Get-ToolVersion 'python' @('--version')
if ($python -and $python -notmatch 'Python 3\.12\.') {
    Write-Host "  [wrong]   python   found '$python' but Python 3.12 is required." -ForegroundColor Yellow
    $script:Missing++
} else {
    Write-ToolStatus 'Python' $python 'winget install -e --id Python.Python.3.12'
}

Write-ToolStatus 'Node' (Get-ToolVersion 'node' @('--version')) 'winget install -e --id OpenJS.NodeJS.LTS'
Write-ToolStatus 'FFmpeg' (Get-ToolVersion 'ffmpeg' @('-version')) 'winget install -e --id Gyan.FFmpeg'
Write-ToolStatus 'ffprobe' (Get-ToolVersion 'ffprobe' @('-version')) 'winget install -e --id Gyan.FFmpeg  (ffprobe is included)'
Write-ToolStatus 'Deno' (Get-ToolVersion 'deno' @('--version')) 'winget install -e --id DenoLand.Deno  (needed by yt-dlp for YouTube)'
$ytDlp = Get-VenvYtDlpVersion
if ($ytDlp -eq 'pending') {
    Write-Host '  [pending] yt-dlp   Python package, installed into backend\.venv by start.ps1' -ForegroundColor Cyan
} else {
    Write-ToolStatus 'yt-dlp' $ytDlp 'run scripts\start.ps1 (installs backend\requirements.txt into backend\.venv)'
}

if ($script:Missing -gt 0) {
    Write-Host ''
    Write-Host 'After installing, close this window and open a new PowerShell so PATH is refreshed.'
    exit 1
}
Write-Host 'All tools found.' -ForegroundColor Green
exit 0
