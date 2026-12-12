$ErrorActionPreference = 'Stop'
$script:CloudTarget = 'ubuntu@172.26.15.235'
$script:CloudSshOptions = @(
    '-4', '-F', 'NUL', '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes',
    '-o', 'ConnectTimeout=8', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'UserKnownHostsFile=C:/Users/User/Desktop/web/AuctionPlatform/backend/.admin-local/deployment/lightsail-private-smoke/known_hosts-auction-prod-01',
    '-o', 'HostKeyAlgorithms=ssh-ed25519',
    '-i', 'C:/Users/User/.ssh/lightsail-auction-prod-01-ap-northeast-1.pem'
)
function Invoke-SrsCloud {
    param([Parameter(Mandatory)][string]$Command)
    & ssh.exe @script:CloudSshOptions $script:CloudTarget $Command
    if ($LASTEXITCODE -ne 0) { throw "Cloud command failed: $LASTEXITCODE" }
}
function Get-SrsLocalPassphrase {
    $line = Get-Content -LiteralPath (Join-Path $PSScriptRoot '../.env') | Where-Object { $_ -match '^SRT_PASSPHRASE=' } | Select-Object -First 1
    if (-not $line) { throw 'SRT_PASSPHRASE is missing.' }
    $value = $line.Substring('SRT_PASSPHRASE='.Length).Trim().Trim('"').Trim("'")
    if ($value.Length -lt 10 -or $value.Length -gt 79) { throw 'Invalid SRT passphrase length.' }
    return $value
}
