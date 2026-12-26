<#
.SYNOPSIS
Starts the US Shorts Studio page on this computer and opens it in the browser.

.DESCRIPTION
Starts the FreeLLMAPI app if -LlmAppId is given and its port is closed, loads the LLM key from
-KeyFile into this window only (never printed), then runs scripts/studio_web.py on 127.0.0.1.
Close the window to stop the studio. See docs/STUDIO-WEB.md.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\studio-web.ps1 -Config studio.local.json
#>
param(
    [string]$Config = "studio.local.json",
    [string]$KeyFile = "",
    [string]$LlmAppId = "",
    [int]$LlmPort = 31415,
    [int]$Port = 8765,
    [string]$OutputDir = ""
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$Host.UI.RawUI.WindowTitle = "US Shorts Studio server - close to stop"

function Test-LocalPort([int]$p) {
    # ConnectAsync with a short wait: a plain Connect to a closed localhost port can hang for seconds on Windows
    $client = New-Object System.Net.Sockets.TcpClient
    try { return ($client.ConnectAsync("127.0.0.1", $p).Wait(500) -and $client.Connected) } catch { return $false } finally { $client.Close() }
}

function Open-StudioPage([string]$url) {
    # Its own app window in Edge, so it does not join a tab strip in an open browser window
    $edge = @("${env:ProgramFiles(x86)}", "$env:ProgramFiles", "$env:LOCALAPPDATA") |
        Where-Object { $_ } | ForEach-Object { Join-Path $_ "Microsoft\Edge\Application\msedge.exe" } |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if ($edge) { Start-Process $edge -ArgumentList "--app=$url", "--window-size=960,1040" } else { Start-Process $url }
}

function Show-Problem([string]$text) {
    # The server window starts minimised, so a problem is shown in a message box as well
    Add-Type -AssemblyName PresentationFramework
    [void][System.Windows.MessageBox]::Show($text, "US Shorts Studio")
}

if (Test-LocalPort $Port) {
    Write-Host "The studio page is already running. Opening it."
    Open-StudioPage "http://127.0.0.1:$Port/"
    exit 0
}

if ($LlmAppId -and -not (Test-LocalPort $LlmPort)) {
    Write-Host "Starting the script writer (FreeLLMAPI)..."
    Start-Process "shell:AppsFolder\$LlmAppId"
    for ($i = 0; $i -lt 30 -and -not (Test-LocalPort $LlmPort); $i++) { Start-Sleep -Seconds 1 }
    if (-not (Test-LocalPort $LlmPort)) { Write-Warning "FreeLLMAPI did not open port $LlmPort yet. Make script may fail until it does." }
}

if ($KeyFile) {
    if (Test-Path -LiteralPath $KeyFile) {
        $env:STUDIO_LLM_API_KEY = (Get-Content -Raw -LiteralPath $KeyFile).Trim()
    } else {
        Write-Warning "Key file not found: $KeyFile. Make script may fail."
    }
}

$py = Join-Path $root ".venv-voice\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) { $py = "python" }
$studioArgs = @("scripts\studio_web.py", "--config", $Config, "--port", $Port)
if ($OutputDir) { $studioArgs += @("--output-dir", $OutputDir) }
& $py @studioArgs
if ($LASTEXITCODE -ne 0) {
    Show-Problem "The studio stopped. Open the 'US Shorts Studio server' window on the taskbar to see why."
    Read-Host "The studio stopped. Press Enter to close this window"
}
