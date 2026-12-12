[CmdletBinding()]
param(
    [switch]$Apply,
    [ValidateSet('Private', 'Public')]
    [string]$Endpoint
)
$ErrorActionPreference = 'Stop'
if ($Apply -and -not $Endpoint) {
    throw 'Specify -Endpoint Private or -Endpoint Public when applying a DNS change.'
}
$addresses = @{ Private = '172.26.15.235'; Public = '13.197.25.86' }
$targetAddress = if ($Endpoint) { $addresses[$Endpoint] }
$zone = '186e6909d0015c727fb5d95b871fd201'
$name = 'srt.peterworkuse.stream'
$secure = Import-Clixml -LiteralPath (Join-Path $PSScriptRoot '../secrets/cloudflare-token.xml')
$token = [Net.NetworkCredential]::new('', $secure).Password
$headers = @{Authorization="Bearer $token"}
function Invoke-Cf([string]$Path, [string]$Method = 'GET', $Body = $null) {
    $p = @{Uri="https://api.cloudflare.com/client/v4$Path";Headers=$headers;Method=$Method;TimeoutSec=20}
    if ($Body) { $p.Body = $Body | ConvertTo-Json -Compress; $p.ContentType='application/json' }
    try { $r = Invoke-RestMethod @p } catch { throw 'Cloudflare DNS request failed; credential omitted.' }
    if (-not $r.success) { throw 'Cloudflare rejected the DNS operation.' }
    return $r.result
}
try {
    $records = @(Invoke-Cf "/zones/$zone/dns_records?name=$name")
    $a = @($records | Where-Object type -eq 'A')
    if ($a.Count -ne 1 -or @($records | Where-Object { $_.type -in @('AAAA','CNAME') }).Count -gt 0) {
        throw 'Expected exactly one A record with no AAAA/CNAME. Inspect before changing DNS.'
    }
    if ($Apply -and ($a[0].content -ne $targetAddress -or $a[0].proxied -or $a[0].ttl -ne 300)) {
        if ($a[0].content -notin $addresses.Values) {
            throw 'Current DNS record points outside the known SRT endpoints. Inspect before changing DNS.'
        }
        $backup = Join-Path $PSScriptRoot ('../secrets/dns-before-cloud-' + (Get-Date -Format yyyyMMdd-HHmmss-fff) + '.json')
        $a[0] | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $backup -Encoding utf8
        $null = Invoke-Cf "/zones/$zone/dns_records/$($a[0].id)" PATCH @{content=$targetAddress;proxied=$false;ttl=300}
        $a = @(Invoke-Cf "/zones/$zone/dns_records?name=$name&type=A")
        if ($a.Count -ne 1 -or $a[0].content -ne $targetAddress -or $a[0].proxied -or $a[0].ttl -ne 300) {
            throw 'DNS verification failed.'
        }
    }
    $a | Select-Object name,type,content,proxied,ttl
} finally {
    $token=$null; $headers.Clear(); $secure=$null
}
