<#
.SYNOPSIS
Puts a "US Shorts Studio" icon on the desktop that runs scripts/studio-web.ps1 with these settings.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\make-studio-shortcut.ps1 -Config studio.local.json -KeyFile C:\path\to\llm.key
#>
param(
    [string]$Config = "studio.local.json",
    [string]$KeyFile = "",
    [string]$LlmAppId = "",
    [int]$LlmPort = 31415,
    [int]$Port = 8765,
    [string]$OutputDir = "",
    [string]$Name = "US Shorts Studio"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$launcher = Join-Path $PSScriptRoot "studio-web.ps1"

function Quote([string]$s) { '"' + $s + '"' }
$arguments = "-NoProfile -ExecutionPolicy Bypass -File " + (Quote $launcher) + " -Config " + (Quote $Config) + " -LlmPort $LlmPort -Port $Port"
if ($KeyFile) { $arguments += " -KeyFile " + (Quote $KeyFile) }
if ($LlmAppId) { $arguments += " -LlmAppId " + (Quote $LlmAppId) }
if ($OutputDir) { $arguments += " -OutputDir " + (Quote $OutputDir) }

$path = Join-Path ([Environment]::GetFolderPath("Desktop")) ($Name + ".lnk")
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
$link.TargetPath = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$link.Arguments = $arguments
$link.WorkingDirectory = $root
$link.WindowStyle = 7  # minimised: the server window stays on the taskbar, the page opens in its own window
$link.Description = "Open the US Shorts Studio page"
$link.Save()
Write-Host "Desktop icon made: $path"
