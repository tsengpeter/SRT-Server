[CmdletBinding()]
param()
. (Join-Path $PSScriptRoot 'cloud-common.ps1')
if (Get-Process obs64 -ErrorAction SilentlyContinue) { throw 'Close OBS before updating its saved scene configuration.' }
$scenePath = Join-Path $env:APPDATA 'obs-studio/basic/scenes/無標題.json'
$raw = [IO.File]::ReadAllText($scenePath)
$scene = $raw | ConvertFrom-Json
$sources = @($scene.sources | Where-Object { $_.name -eq 'SRT' -and $_.id -eq 'ffmpeg_source' })
if ($sources.Count -ne 1) { throw 'Expected exactly one SRT media source.' }
$backupDir = Join-Path $PSScriptRoot ('../secrets/obs-backup/cloud-' + (Get-Date -Format yyyyMMdd-HHmmss))
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
Copy-Item -LiteralPath $scenePath -Destination (Join-Path $backupDir 'scene.json')
$passphrase = Get-SrsLocalPassphrase
$url = "srt://srt.peterworkuse.stream:10080?mode=caller&connect_timeout=5000&latency=800000&pkt_size=1128&passphrase=$passphrase&pbkeylen=16&streamid=#!::r=live/livestream,m=request"
$settings = $sources[0].settings
foreach ($entry in @{
    input=$url;is_local_file=$false;reconnect_delay_sec=2;buffering_mb=0;
    ffmpeg_options='rw_timeout=5000000';clear_on_media_end=$true;close_when_inactive=$false
}.GetEnumerator()) { $settings | Add-Member -NotePropertyName $entry.Key -NotePropertyValue $entry.Value -Force }
$newText = $scene | ConvertTo-Json -Depth 100
$null = $newText | ConvertFrom-Json
$tempPath = "$scenePath.srs-migration.tmp"
[IO.File]::WriteAllText($tempPath, $newText, [Text.UTF8Encoding]::new($false))
[IO.File]::Replace($tempPath, $scenePath, (Join-Path $backupDir 'scene-replaced.json'))
$verify = Get-Content -Raw -LiteralPath $scenePath | ConvertFrom-Json
$actual = @($verify.sources | Where-Object name -eq 'SRT')[0].settings
if ($actual.input -ne $url) { throw 'OBS source verification failed.' }
$passphrase=$null; $url=$null
Write-Output 'OBS SRT media source points to the encrypted cloud endpoint; reconnect=2s; standby layer retained.'
Write-Output "Backup: $backupDir"
