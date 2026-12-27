<#
.SYNOPSIS
  Topic in, video out: story, your yes, render, thumbnail, your yes, public upload.
.EXAMPLE
  .\make-video.ps1 "sharing toys"
  .\make-video.ps1 "sharing toys" -Paste     # get the story from any chatbot by copy and paste
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Topic,
    [switch]$Paste,
    [string]$Config
)
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
# STUDIO_PYTHON is for the tests
$py = if ($env:STUDIO_PYTHON) { $env:STUDIO_PYTHON } else { ".\.venv-voice\Scripts\python.exe" }
if (-not $Config) { $Config = if (Test-Path studio.trio.local.json) { "studio.trio.local.json" } else { "studio.local.json" } }

function Invoke-Studio {
    & $py scripts/studio.py --config $Config @args
    if ($LASTEXITCODE) { Write-Host "Stopped. Nothing was uploaded."; exit 1 }
}
function Confirm-Step($question) { (Read-Host "$question (y/n)") -eq "y" }

$name = & $py -c "import sys; sys.path.insert(0, 'scripts'); import studio as s, studio_web as w; print(w.auto_name(sys.argv[1], taken=lambda n: (s.EPISODES / s.safe_slug(n)).exists() or (s.ROOT / 'out' / (s.safe_slug(n) + '.mp4')).exists()))" $Topic
if ($LASTEXITCODE -or -not $name) { Write-Host "Could not start. Is .venv-voice installed?"; exit 1 }

if ($Paste) {
    $prompt = & $py scripts/studio.py --config $Config prompt $Topic
    if ($LASTEXITCODE) { exit 1 }
    Set-Clipboard -Value ($prompt -join "`n")
    Write-Host "The prompt is copied. Paste it into any chatbot, then copy the chatbot's whole reply."
    New-Item -ItemType Directory -Force src/private/drafts | Out-Null
    $draft = "src/private/drafts/$name.json"
    while ($true) {
        if ((Read-Host "Press Enter when the reply is copied (q to quit)") -eq "q") { exit 1 }
        Set-Content -Path $draft -Value (Get-Clipboard -Raw) -Encoding UTF8
        $result = & $py scripts/studio.py --config $Config import --planned $name $draft
        $result | Write-Host
        if (-not $LASTEXITCODE) { break }
        Set-Clipboard -Value ("Fix these problems and return the whole corrected JSON object only:`n" + ($result -join "`n"))
        Write-Host "The problems are copied. Paste them into the same chat, then copy the new reply."
    }
} elseif ((Test-Path run-studio.ps1) -and -not $env:STUDIO_PYTHON) {
    # a local, private launcher that starts your LLM router and sets its key
    & ./run-studio.ps1 --config $Config plan $name $Topic --any-topic
    if ($LASTEXITCODE) { exit 1 }
} else {
    Invoke-Studio plan $name $Topic --any-topic
}

Invoke-Studio shots $name
if (-not (Confirm-Step "Render this story?")) { Write-Host "Not rendered. Saved as $name."; exit 0 }
Invoke-Studio approve $name
Invoke-Studio render $name
Invoke-Studio thumbnail $name

$video = "out/studio-$name.mp4"
$picture = "out/studio-$name-thumbnail.jpg"
foreach ($file in $video, $picture) { if (Test-Path $file) { Invoke-Item $file } }
$meta = "src/private/episodes/studio-$name/metadata.json"
if (Test-Path $meta) { Get-Content $meta -Raw -Encoding UTF8 | Write-Host }
Write-Host "Watch the whole video and look at the thumbnail. Upload sets: made for kids from your channel profile, altered content = no."
if (-not (Confirm-Step "Upload to YouTube as PUBLIC?")) { Write-Host "Not uploaded. Video: $video"; exit 0 }
& $py scripts/youtube_private_upload.py $name --config $Config --privacy public --confirm-upload
exit $LASTEXITCODE
