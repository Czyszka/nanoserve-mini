<#
.SYNOPSIS
    Test polaczenia z laptopa do LiteLLM na serwerze Perliczka.

.DESCRIPTION
    Trzy kroki, od najtanszego:
      1. /health/liveliness bez klucza  -> czy w ogole odpowiada HTTP
      2. /v1/models z kluczem           -> czy klucz jest poprawny
      3. /v1/messages                   -> czy model faktycznie generuje odpowiedz

    Kody wyjscia: 0 = wszystko OK, 1 = brak polaczenia, 2 = blad autoryzacji,
    3 = blad inferencji (np. backend vLLM nie wstal).

.EXAMPLE
    .\Test-Polaczenie.ps1

.EXAMPLE
    .\Test-Polaczenie.ps1 -Model inkling-2-small

.EXAMPLE
    .\Test-Polaczenie.ps1 -BaseUrl http://10.50.13.1:8100 -Token sk-inny-klucz -TimeoutSec 300
#>
[CmdletBinding()]
param(
    [string]$BaseUrl = 'http://10.50.13.1:8100',
    [string]$Token = $env:LITELLM_MASTER_KEY,
    [string]$Model = 'deepseek-v4.1-flash',
    [int]$TimeoutSec = 120
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($Token)) {
    Write-Host 'Brak tokenu: ustaw LITELLM_MASTER_KEY albo podaj -Token.' -ForegroundColor Red
    exit 2
}
$BaseUrl = $BaseUrl.TrimEnd('/')

function Get-HttpStatus {
    param($ErrorRecord)
    try { return [int]$ErrorRecord.Exception.Response.StatusCode } catch { return $null }
}

function Write-Result {
    param([string]$Name, [bool]$Ok, [string]$Detail)
    if ($Ok) {
        Write-Host ('[ OK ] {0}: {1}' -f $Name, $Detail) -ForegroundColor Green
    }
    else {
        Write-Host ('[FAIL] {0}: {1}' -f $Name, $Detail) -ForegroundColor Red
    }
}

Write-Host ('Cel: {0}   model: {1}' -f $BaseUrl, $Model) -ForegroundColor Cyan
Write-Host ''

# --- Krok 1: health, bez klucza -------------------------------------------------
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
    $req = @{ Uri = "$BaseUrl/health/liveliness"; TimeoutSec = 10 }
    if ($PSVersionTable.PSVersion.Major -lt 6) { $req['UseBasicParsing'] = $true }
    $resp = Invoke-WebRequest @req
    $sw.Stop()
    Write-Result 'health (bez klucza)' $true ('http={0}, {1} ms' -f [int]$resp.StatusCode, $sw.ElapsedMilliseconds)
}
catch {
    $sw.Stop()
    Write-Result 'health (bez klucza)' $false $_.Exception.Message
    Write-Host '  Brak polaczenia. Sprawdz: tracert 10.50.13.1, firewall na serwerze,' -ForegroundColor Yellow
    Write-Host '  oraz czy LiteLLM wstal: docker ps --filter name=litellm (na serwerze).' -ForegroundColor Yellow
    exit 1
}

# --- Krok 2: klucz / lista modeli -----------------------------------------------
try {
    $models = (Invoke-RestMethod -Uri "$BaseUrl/v1/models" -Headers @{ Authorization = "Bearer $Token" } -TimeoutSec 30).data.id
    if ($models -isnot [array]) { $models = @($models) }
    Write-Result 'klucz / lista modeli' $true ($models -join ', ')
    if ($models -notcontains $Model) {
        Write-Host ("  Uwaga: model '{0}' nie jest na liscie - krok 3 pewnie zwroci blad." -f $Model) -ForegroundColor Yellow
    }
}
catch {
    $code = Get-HttpStatus $_
    $detail = if ($code) { "http=$code" } else { $_.Exception.Message }
    Write-Result 'klucz / lista modeli' $false $detail
    Write-Host '  401 = klucz nie zgadza sie z LITELLM_MASTER_KEY w .env na serwerze.' -ForegroundColor Yellow
    exit 2
}

# --- Krok 3: realne wywolanie modelu --------------------------------------------
$body = @{
    model      = $Model
    max_tokens = 32
    messages   = @(@{ role = 'user'; content = 'Odpowiedz jednym slowem: ping' })
} | ConvertTo-Json -Depth 5

$msgHeaders = @{
    Authorization       = "Bearer $Token"
    'anthropic-version' = '2023-06-01'
}

$sw = [Diagnostics.Stopwatch]::StartNew()
try {
    $answer = Invoke-RestMethod -Uri "$BaseUrl/v1/messages" -Method Post -Headers $msgHeaders `
        -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec $TimeoutSec
    $sw.Stop()
    $text = ($answer.content | Where-Object { $_.type -eq 'text' } | ForEach-Object { $_.text }) -join ' '
    if (-not $text) { $text = '(brak bloku text w odpowiedzi)' }
    Write-Result ("inferencja ({0})" -f $Model) $true `
        ('"{0}" | in/out: {1}/{2} tok., {3} ms' -f $text.Trim(), $answer.usage.input_tokens, $answer.usage.output_tokens, $sw.ElapsedMilliseconds)
}
catch {
    $sw.Stop()
    $code = Get-HttpStatus $_
    $detail = if ($code) { "http=$code : $($_.Exception.Message)" } else { $_.Exception.Message }
    Write-Result ("inferencja ({0})" -f $Model) $false $detail
    Write-Host '  500 z "Cannot connect to host vllm-..." = backend vLLM wystartowuje albo padl.' -ForegroundColor Yellow
    Write-Host '  Sprawdz na serwerze: docker ps --filter name=vllm-' -ForegroundColor Yellow
    exit 3
}

Write-Host ''
Write-Host 'Wszystkie kroki OK - polaczenie i inferencja dzialaja.' -ForegroundColor Green
exit 0
