<#
.SYNOPSIS
  Copies the finished Pip's Sunny Forest character art from the private assets\characters folder into
  the public, CC BY 4.0 characters\ folder, ready to commit.

.DESCRIPTION
  Source (private, git-ignored)              ->  Destination (public)
  assets\characters\reference\<name>\*       ->  characters\<name>\reference\
  assets\characters\cutouts\<name>\*         ->  characters\<name>\cutouts\
  assets\characters\poses\<name>\*           ->  characters\<name>\poses\
  assets\characters\poses\<name>\cut\*       ->  characters\<name>\cut\

  Only images (.png .jpg .jpeg .webp) are copied, plus rig.json from a cut\ folder.
  Skipped: *-check.png, calibration.png, anything in a v1 folder, and any other file type.
  Only the six cast folders are read: pip, mimi, bruno, tito, grandma-owl, ducky.
  Nothing is deleted. If the total would exceed -MaxMB, nothing is copied.

  It also saves the official CC BY 4.0 legal code as characters\LEGALCODE.txt if it is missing.

.EXAMPLE
  .\scripts\publish-characters.ps1 -DryRun     # list what would be copied, copy nothing
  .\scripts\publish-characters.ps1             # copy
#>
param(
    [string]$Source = "assets\characters",
    [string]$Dest = "characters",
    [double]$MaxMB = 50,
    [switch]$DryRun,
    [switch]$SkipLegalCode
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$cast = @("pip", "mimi", "bruno", "tito", "grandma-owl", "ducky")
$imageExt = @(".png", ".jpg", ".jpeg", ".webp")

if (-not (Test-Path $Source)) { throw "Source folder not found: $Source (run this from the repository on the laptop that has the art)." }

function Test-Wanted([System.IO.FileInfo]$f, [bool]$allowRig) {
    $name = $f.Name.ToLowerInvariant()
    if ($f.FullName -match '[\\/]v1([\\/]|$)') { return $false }
    if ($name -like "*-check.png" -or $name -eq "calibration.png") { return $false }
    if ($allowRig -and $name -eq "rig.json") { return $true }
    return $imageExt -contains $f.Extension.ToLowerInvariant()
}

# Build the copy plan: source file -> destination file.
$plan = @()
foreach ($c in $cast) {
    $pairs = @(
        @{ From = Join-Path $Source "reference\$c"; To = Join-Path $Dest "$c\reference"; Rig = $false },
        @{ From = Join-Path $Source "cutouts\$c";   To = Join-Path $Dest "$c\cutouts";   Rig = $false },
        @{ From = Join-Path $Source "poses\$c";     To = Join-Path $Dest "$c\poses";     Rig = $false },
        @{ From = Join-Path $Source "poses\$c\cut"; To = Join-Path $Dest "$c\cut";       Rig = $true }
    )
    foreach ($p in $pairs) {
        if (-not (Test-Path $p.From)) { continue }
        # Top level of each folder only; cut\ is handled as its own pair.
        foreach ($f in Get-ChildItem -LiteralPath $p.From -File) {
            if (-not (Test-Wanted $f $p.Rig)) { continue }
            $plan += [pscustomobject]@{ Source = $f.FullName; Target = Join-Path $p.To $f.Name; Bytes = $f.Length }
        }
    }
}

if ($plan.Count -eq 0) { throw "Nothing to copy. Check that $Source has reference\, cutouts\ or poses\ folders for the cast." }

$totalMB = [math]::Round((($plan | Measure-Object Bytes -Sum).Sum) / 1MB, 2)
$plan | Sort-Object Target | ForEach-Object {
    "{0,9:N0} KB  {1}" -f [math]::Ceiling($_.Bytes / 1KB), $_.Target
}
Write-Host ""
Write-Host ("{0} files, {1} MB in total (limit {2} MB)." -f $plan.Count, $totalMB, $MaxMB)

$big = $plan | Where-Object { $_.Bytes -gt 10MB }
if ($big) { Write-Warning ("Files over 10 MB: " + (($big | ForEach-Object { $_.Target }) -join ", ")) }

if ($totalMB -gt $MaxMB) {
    Write-Host "Stopped: $totalMB MB is over the $MaxMB MB limit. Nothing was copied. Shrink or leave out the largest files, or pass -MaxMB." -ForegroundColor Red
    exit 1
}

if ($DryRun) { Write-Host "Dry run: nothing was copied."; exit 0 }

foreach ($item in $plan) {
    $dir = Split-Path -Parent $item.Target
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Copy-Item -LiteralPath $item.Source -Destination $item.Target -Force
}
Write-Host "Copied $($plan.Count) files into $Dest\."

$legal = Join-Path $Dest "LEGALCODE.txt"
if (-not $SkipLegalCode -and -not (Test-Path $legal)) {
    try {
        Invoke-WebRequest -Uri "https://creativecommons.org/licenses/by/4.0/legalcode.txt" -OutFile $legal -UseBasicParsing
        Write-Host "Saved the CC BY 4.0 legal code to $legal."
    } catch {
        Write-Warning "Could not download the legal code ($($_.Exception.Message)). characters\LICENSE already links to it."
    }
}
