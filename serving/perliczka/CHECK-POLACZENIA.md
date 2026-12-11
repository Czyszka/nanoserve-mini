# Sprawdzenie polaczenia z laptopa do serwera

Endpoint (LiteLLM, wystawiony na wszystkich interfejsach):

```
http://10.50.13.1:8100
```

Trasa z sieci biurowej: `10.50.11.254` → `10.50.13.1`.

## PowerShell (Windows)

Gotowy skrypt robi wszystkie trzy kroki po kolei: [`Test-Polaczenie.ps1`](Test-Polaczenie.ps1)

```powershell
powershell -ExecutionPolicy Bypass -File .\Test-Polaczenie.ps1
# albo: .\Test-Polaczenie.ps1 -Model inkling-2-small
```

Kody wyjscia: 0 = OK, 1 = brak polaczenia, 2 = blad klucza, 3 = blad inferencji.
Ponizej te same kroki recznie.

**1. Czy port odpowiada** (bez klucza):

```powershell
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
  $r = Invoke-WebRequest -Uri "http://10.50.13.1:8100/health/liveliness" -TimeoutSec 10 -UseBasicParsing
  "http={0} czas={1} ms" -f $r.StatusCode, $sw.ElapsedMilliseconds
} catch { "BLAD: $($_.Exception.Message)" }
```

**2. Czy klucz dziala** (lista modeli):

```powershell
$h = @{ Authorization = "Bearer <LITELLM_MASTER_KEY>" }
try { (Invoke-RestMethod -Uri "http://10.50.13.1:8100/v1/models" -Headers $h -TimeoutSec 15).data.id }
catch { "BLAD: $($_.Exception.Message)" }
```

**3. Realne wywolanie modelu** (`/v1/messages`, ten sam protokol co Claude Code):

```powershell
$h = @{ Authorization = "Bearer <LITELLM_MASTER_KEY>"; "anthropic-version" = "2023-06-01" }
$body = @{
  model      = "deepseek-v4.1-flash"
  max_tokens = 32
  messages   = @(@{ role = "user"; content = "Odpowiedz jednym slowem: ping" })
} | ConvertTo-Json -Depth 5
try {
  Invoke-RestMethod -Uri "http://10.50.13.1:8100/v1/messages" -Method Post -Headers $h `
    -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 120 |
    ConvertTo-Json -Depth 6
} catch { "BLAD: $($_.Exception.Message)" }
```

Alternatywnie sam TCP: `Test-NetConnection 10.50.13.1 -Port 8100` → `TcpTestSucceeded`.

## Linux / macOS

```bash
curl -sS -o /dev/null -w 'http=%{http_code} connect=%{time_connect}s\n' http://10.50.13.1:8100/health/liveliness

curl -sS -H "Authorization: Bearer <LITELLM_MASTER_KEY>" http://10.50.13.1:8100/v1/models | jq -r '.data[].id'

curl -sS http://10.50.13.1:8100/v1/messages \
  -H "Authorization: Bearer <LITELLM_MASTER_KEY>" -H "content-type: application/json" \
  -H "anthropic-version: 2023-06-01" \
  -d '{"model":"deepseek-v4.1-flash","max_tokens":32,"messages":[{"role":"user","content":"ping"}]}'
```

## Jak czytac wyniki

| objaw | znaczenie |
|---|---|
| krok 1 timeout / brak trasy | siec, firewall lub host — nie LiteLLM |
| krok 1 OK, krok 2 `401` | zly klucz (musi byc rowny `LITELLM_MASTER_KEY` z `.env`) |
| krok 2 OK, krok 3 `500` z `Cannot connect to host vllm-...` | vLLM wystartowuje albo padl — sprawdz `docker ps` na serwerze |
| krok 3 `200` z tekstem | polaczenie i inferencja dzialaja |

Modele: `deepseek-v4.1-flash` (GPU 0-3), `inkling-2-small` (GPU 4-7). Do testu lacznosci bierz deepseek. `glm-5.3-flash` nie jest serwowany przez proxy (rollback w compose).
