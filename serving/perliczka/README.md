# Perliczka — DeepSeek V4.1 + Inkling-2-Small za LiteLLM

| usługa | GPU | port | model (nazwa w LiteLLM) |
|---|---|---|---|
| `litellm-perliczka` | — | 8100 | proxy, `/v1/messages` + `/v1/chat/completions` |
| `vllm-inkling` | 4–7 | 8110 | `inkling-2-small` (profil `inkling`) |
| `vllm-glm53` | 4–7 | 8106 | profil `glm` — **nie serwowany przez proxy** (rollback) |
| `vllm-dsv41` | 0–3 | 8104 | `deepseek-v4.1-flash` |
| `grafana-perliczka` | — | 3101 | dashboardy (vLLM, GPU/DCGM, korelacja) |
| `prometheus-perliczka` | — | 9190 | scrape co 5 s: vLLM + DCGM + IPMI |
| `dcgm-exporter-perliczka` | wszystkie | — | liczniki GPU (tylko w sieci dockera) |
| `ipmi-exporter-perliczka` | — | — | BMC/IPMI: temperatury, wentylatory, moc, health, SEL (tylko w sieci dockera) |

Sieć: `perliczka_net`. Modele: `/sasraid/models/vllm_models`.

GLM-5.3-Flash usunięty z proxy 2026-12-02 (zastąpiony Inklingiem); profil `glm`
i kontener pozostają w compose jako rollback, klienci nie widzą tej nazwy.

Testowy profil `qwen` (Qwen3.8-Flash-Next, wyspa 4–7) — konfiguracja, pomiary i
decyzja: `QWEN3.8-FLASH-NEXT.md`.

## Start (serwer)

```bash
cd serving/perliczka           # katalog z docker-compose.yml
cp .env.example .env          # uzupełnij HF_TOKEN i LITELLM_MASTER_KEY
mkdir -p /home/ubuntusrv2/.vllm/kv_cache
docker compose up -d          # DeepSeek + LiteLLM
docker compose --profile inkling up -d   # Inkling na wyspie 4-7
docker compose ps             # start może trwać ~10-60 min (healthcheck start_period)
```

Stack Kimi (`serving/compose/docker-compose.kimi-k2.6.yml`) zajmuje wszystkie 8 GPU —
przed startem perliczki: `docker compose -f ../compose/docker-compose.kimi-k2.6.yml down`.

Test przez proxy:

```bash
curl http://localhost:8100/v1/chat/completions -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"inkling-2-small","messages":[{"role":"user","content":"2+2?"}],"max_tokens":32}'
```

## Monitoring

Monitoring ma profil `observability` i **domyślnie się nie uruchamia**. To osobna
instancja (własny Prometheus :9190, Grafana :3101, dane i dashboardy) — nie miesza się
ze starym stackiem nanoserve/Kimi (:9090/:3001).

```bash
docker compose --profile observability up -d prometheus grafana dcgm-exporter ipmi-exporter
docker compose --profile observability stop prometheus grafana dcgm-exporter ipmi-exporter   # wyłącz sam monitoring
```

Podawaj nazwy usług — samo `--profile observability up -d` dociąga też modele/LiteLLM
i po zmianie compose może odtworzyć proxy.

Dane: `PROMETHEUS_DATA_DIR` / `GRAFANA_DATA_DIR` z `.env` (domyślnie
`perliczka-observability/{prometheus,grafana}-data`). Katalogi muszą być zapisywalne dla
uid 65534 (prometheus) i 472 (grafana), a `/home/ubuntusrv2` ma ACL przejścia:

```bash
setfacl -m u:65534:x,u:472:x /home/ubuntusrv2
# jeśli katalogi utworzył Docker (właściciel root):
docker run --rm -u 0 -v /home/ubuntusrv2/perliczka_proj/perliczka-observability:/d \
  --entrypoint sh prom/prometheus:latest \
  -c 'chown -R 65534:65534 /d/prometheus-data; chown -R 472:472 /d/grafana-data'
```

**DCGM: jeden exporter na maszynę** (pola profilingowe trzyma jeden klient). Stary stack
Kimi zostaje osobno, ale przed startem monitoringu perliczki zatrzymaj tylko jego
exporter: `docker stop dcgm-exporter`. Wracasz do Kimi → `docker start dcgm-exporter`
i `docker stop dcgm-exporter-perliczka`. Nie uruchamiaj obu naraz.

Po przełączeniu modeli na wyspie 4–7 (GPU reset) DCGM potrafi zgubić subskrypcję pól
`PROF_*` — wtedy panele pokazują `no data` nawet przy zajętych GPU. Naprawa:
`docker compose restart dcgm-exporter`. Panele zbiorcze w *Serving ↔ GPU hardware*
mają `or vector(0)`: brak aktywności = 0, ale **stałe 0 przy realnym obciążeniu** też
oznacza, że eksporter zgubił pola i trzeba go zrestartować.

Grafana: `http://<adres-serwera>:3101` (login z `.env`). Dashboardy (provisioning,
UID `perliczka-*`): *vLLM Phase 1 — perliczka*, *GPU hardware (DCGM) — perliczka*,
*Serving ↔ GPU hardware — perliczka*. Prometheus scrapuje **bezpośrednio** vLLM
(`vllm-dsv41:8104`, `vllm-inkling:8110` — przy powrocie do GLM podmienić na
`vllm-glm53:8106`), DCGM i `ipmi-exporter-perliczka:9290`; LiteLLM nie jest
scrapowany. Cele: `http://<adres-serwera>:9190/targets` — wszystkie cztery `UP`.
Retencja: 30 dni (`PROMETHEUS_RETENTION`).

`ipmi-exporter-perliczka` czyta lokalny KCS `/dev/ipmi0` (konfiguracja
`monitoring/ipmi/ipmi.yml`). Obraz domyślnie działa jako `nobody`, więc w compose
jest `user: "0:0"`, device `/dev/ipmi0` i `cap_add: SYS_RAWIO` — bez tego FreeIPMI
dostaje `permission denied`.

Zakres IPMI: temperatury, wentylatory, moc/DCMI, stan chassis i SEL (liczniki/zdarzenia).
`ipmi_bmc_info` daje firmware BMC i systemu; pełne FRU/inventory i pełne wpisy SEL
wymagają osobnego źródła (textfile z `ipmitool fru print`/`sel list` albo Redfish).
Z laptopa `10.50.11.1` wejdź przez tunel:
`ssh -L 9190:127.0.0.1:9190 -L 3101:127.0.0.1:3101 ubuntusrv2@10.50.13.1`.

## NuGet (test, profil `nuget`)

Testowy proxy NuGet: Nexus + Caddy z wewnętrznym HTTPS. Nie startuje z profilem
`observability` — włączenie:

```bash
docker compose --profile nuget up -d nexus caddy
```

| usługa | adres | rola |
|---|---|---|
| `nexus-nuget` | `10.50.13.1:8081` | Nexus (repo `nuget-group`, proxy `nuget.org-proxy`) |
| `caddy-nuget` | `https://nuget.perliczka.local:8443` | HTTPS przed Nexusem |

Źródło dla VS/NuGet (grupa v3):

```text
https://nuget.perliczka.local:8443/repository/nuget-group/index.json
```

Windows `curl.exe` używa Schannel i dla wewnętrznego CA Caddy wymaga
`--ssl-no-revoke` (brak CRL/OCSP); VS/NuGet działa bez tego obejścia.

Na laptopie dodaj do `C:\Windows\System32\drivers\etc\hosts`:

```text
10.50.13.1 nuget.perliczka.local
```

Zaimportuj certyfikat Caddy (`nuget/caddy-root.crt`, publiczny) do zaufanych:

```powershell
Import-Certificate -FilePath .\caddy-root.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Pierwsze hasło admina Nexusa (zmień po zalogowaniu):

```bash
docker exec nexus-nuget cat /nexus-data/admin.password
```

Anonimowy odczyt jest włączony, więc VS może pobierać paczki bez logowania.
EULA Nexus Community została zaakceptowana przez API — bez tego pobieranie
`.nupkg` kończy się `403`.

## Claude Code (klient)

Klienci (Windows, Linux, macOS) łączą się **wyłącznie** z portem LiteLLM
`http://<adres-serwera>:8100`; porty vLLM `8102`/`8104` nie muszą być wystawione poza
serwer. Te same ustawienia muszą być na **każdym** kliencie — inaczej Claude Code pójdzie
do `api.anthropic.com` albo do niewłaściwego modelu. Test łączności: `CHECK-POLACZENIA.md`
(Windows: `Test-Polaczenie.ps1`).

| zmienna | wartość | rola |
|---|---|---|
| `ANTHROPIC_BASE_URL` | `http://<adres-serwera>:8100` | endpoint LiteLLM |
| `ANTHROPIC_AUTH_TOKEN` | `LITELLM_MASTER_KEY` z `.env` serwera | wysyłany jako `Bearer` |
| `ANTHROPIC_DEFAULT_OPUS_MODEL` | `deepseek-v4.1-flash` | klasa Opus |
| `ANTHROPIC_DEFAULT_SONNET_MODEL` | `inkling-2-small` | klasa Sonnet / model pomocniczy (Inkling-2-Small) |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL` | `deepseek-v4.1-flash` | klasa Haiku |
| `ANTHROPIC_MODEL` | `deepseek-v4.1-flash` | model domyślny sesji |
| `CLAUDE_CODE_SUBAGENT_MODEL` | `deepseek-v4.1-flash` | model subagentów |
| `CLAUDE_CODE_AUTO_MODE_MODEL` | `deepseek-v4.1-flash` | klasyfikator trybu auto, przypięty do wyspy 0–3 (restart modelu na wyspie 4–7 nie odbiera uprawnień narzędzi; wymaga CC ≥ 2.1.302) |
| `CLAUDE_CODE_AUTO_MODE_SERVER` | `0` | wymusza lokalny klasyfikator; bez tego CC raz próbuje server-side review przez gateway, dostaje `server_no_result` i i tak przełącza się na lokalny na resztę sesji |
| `ENABLE_TOOL_SEARCH` | `false` | vLLM 0.33 DeepSeek odrzuca bloki `tool_reference` z tool search (HTTP 400), a requesty klasyfikatora zawierają transkrypt — bez tego każda akcja kończy się „auto mode cannot determine the safety” i promptem |
| `CLAUDE_CODE_MAX_CONTEXT_TOKENS` | `1000000` | okno kontekstu, które CC ma zakładać dla nierozpoznanej nazwy modelu. Bez tego CC zakłada 200k i tam kompaktuje — niezależnie od `--max-model-len` serwera (DeepSeek: 1M) |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW` | `900000` | auto-compact 100k przed oknem; vLLM liczy prompt + output do `max_model_len`, więc trzeba zostawić zapas na odpowiedź |

Dodatkowo `DISABLE_AUTOUPDATER=1`, `DISABLE_TELEMETRY=1`,
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` — zero ruchu do usług Anthropic.

### Auto mode i klasyfikator (offline)

Zgody w auto mode ocenia klasyfikator uruchamiany na `CLAUDE_CODE_AUTO_MODE_MODEL`
(tu `deepseek-v4.1-flash`), przez `ANTHROPIC_BASE_URL` → LiteLLM. Nie musi to być
model Claude — bramka sprawdza tylko `modelSupported=true`. LiteLLM/vLLM nie
implementuje server-side review, więc CC po pierwszej próbie dostaje
`server_no_result` i przełącza się na własne requesty klasyfikatora do końca sesji;
`CLAUDE_CODE_AUTO_MODE_SERVER=0` pomija tę próbę. Sprawdzenie, który model decyduje:

```bash
claude --permission-mode auto --debug-file classifier-debug.log
grep classifier_request_started classifier-debug.log   # model=deepseek-v4.1-flash
```

Jeden znany killer: **tool search / deferred MCP tools**. Claude Code wysyła wtedy
bloki `tool_reference`, których vLLM 0.33 dla DeepSeeka nie przyjmuje (`400: DeepSeek
V4.1 supports text and image content only`). Transkrypt z takim blokiem trafia też do
klasyfikatora — ten nie potrafi orzec, a CC pyta o zgodę na **wszystko**. Dlatego
`ENABLE_TOOL_SEARCH=false` (sprawdzone: debug loguje `mode=standard`).

Auto mode nadal pyta o: `rm` na ścieżkach krytycznych (limit 2 min), akcje oznaczone
jako destrukcyjne, jawne reguły `ask` i hooki, oraz po 3 blokadach klasyfikatora
z rzędu / 20 łącznie — zatwierdzenie jednej prośby wznawia tryb. Klasyfikator sam
odmawia też zmian ustawień zgód (self-modification). Stały tryb auto ustawia się
w `~/.claude/settings.json`: `"permissions": {"defaultMode": "auto"}` (w projektowym
`.claude/settings.json` to nie działa).

### Wariant A — globalnie w `settings.json` (zalecany)

Blok `env` w ustawieniach użytkownika działa we wszystkich projektach i **wygrywa z
eksportami powłoki**. Plik: `~/.claude/settings.json` (Linux/macOS) albo
`%USERPROFILE%\.claude\settings.json` (Windows).

```json
{
  "model": "deepseek-v4.1-flash",
  "env": {
    "ANTHROPIC_BASE_URL": "http://<adres-serwera>:8100",
    "ANTHROPIC_AUTH_TOKEN": "<LITELLM_MASTER_KEY>",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "deepseek-v4.1-flash",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "inkling-2-small",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "deepseek-v4.1-flash",
    "CLAUDE_CODE_AUTO_MODE_MODEL": "deepseek-v4.1-flash",
    "CLAUDE_CODE_AUTO_MODE_SERVER": "0",
    "ENABLE_TOOL_SEARCH": "false",
    "CLAUDE_CODE_SUBAGENT_MODEL": "deepseek-v4.1-flash",
    "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "1000000",
    "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "900000",
    "DISABLE_AUTOUPDATER": "1",
    "DISABLE_TELEMETRY": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"
  }
}
```

Token jest tam jawny — na Linuksie `chmod 600`. Pojedynczy projekt może nadpisać dowolny
klucz w `.claude/settings.local.json` (ma wyższe pierwszeństwo niż ustawienia użytkownika).

### Wariant B — zmienne środowiskowe

Szablon: `claude-code.env.example`. Claude Code **nie czyta** tego pliku sam — trzeba
wpisać zmienne do środowiska:

- Windows: `setx ANTHROPIC_BASE_URL "http://<adres-serwera>:8100"` (i pozostałe),
  potem otwórz **nowy** terminal.
- Linux/macOS: `export NAZWA="wartość"` w `~/.bashrc` / `~/.zshrc`.

Jeśli w `settings.json` jest już blok `env`, ma on pierwszeństwo przed powłoką — nie
mieszaj obu źródeł dla tej samej zmiennej.

Po zmianie zamknij i uruchom `claude` ponownie (model i token są czytane przy starcie).
Komunikat „doesn't recognize the model … assumes 200k tokens” oznacza, że brakuje
`CLAUDE_CODE_MAX_CONTEXT_TOKENS` — bez niego CC kompaktuje sesję przy 200k, choćby
serwer miał większy `--max-model-len` (DeepSeek i Inkling działają teraz z 1M).

## Agent-evals (Karotte): stały proxy do LiteLLM

Karotte uruchamia piaskownice zadań na domyślnym `bridge`, z którego hostowy
firewall blokuje port 8100. Bez reguł ufw rozwiązaniem jest kontener
`agent-evals-proxy` (obraz lokalny `python:3.12-slim`) podłączony do `bridge`
i `perliczka_net`: przekazuje TCP 8100 → `litellm-perliczka:4000`. Skrypt
(`agent-evals-proxy.py`) słucha **tylko** na adresie z sieci bridge (nie
`0.0.0.0`), a port nie jest publikowany na hoście (`docker port
agent-evals-proxy` jest pusty).

```bash
docker create --name agent-evals-proxy --restart unless-stopped \
  --network perliczka_net \
  -v "$PWD/serving/perliczka/agent-evals-proxy.py:/proxy.py:ro" \
  python:3.12-slim python3 -u /proxy.py
docker network connect bridge agent-evals-proxy
docker start agent-evals-proxy
```

Adres proxy dla `karotte run --proxy` (odczytywać po każdym odtworzeniu
kontenera; na bridge to zwykle `172.17.0.2`):

```bash
PROXY="http://$(docker inspect -f '{{(index .NetworkSettings.Networks "bridge").IPAddress}}' agent-evals-proxy):8100"
```

Test z kontenera na bridge: `curl -s -o /dev/null -w '%{http_code}\n'
http://172.17.0.2:8100/v1/models` → `401` (dociera, brak klucza).

## Zastrzeżenia (do sprawdzenia przy pierwszym starcie)

- **GLM-5.3-Flash / DFlash2 (wycofany z proxy).** Drafter `incoai/GLM-5.3-Flash-DFlash2` ma licencję
  **cc-by-nc-nd-4.0** (niekomercyjna). Wymaga vLLM ≥ 0.29 — na starym tagu
  `glm53-flash-x86_64-cu130` kończy się `Model does not support EAGLE3 interface`.
  Na Hopperze KV tylko BF16 (bez `--kv-cache-dtype fp8`). Start:
  `docker compose up -d vllm-glm53`.
- **Obrazy na ruchomych tagach** (np. `latest`): `docker compose pull`
  potrafi podnieść wersję bez zmian w repo. Przy problemie przypnij tag wersji, np.
  `vllm/vllm-openai:v0.33.0`. Sprawdź przy pierwszym starcie zgodność obrazu vLLM ze
  sterownikiem (595.58.03, CUDA 13.2):
  `docker run --rm --gpus all --entrypoint python3 vllm/vllm-openai:latest -c "import torch;print(torch.ones(1).cuda())"`.
  Błąd sterownika → wariant `v0.33.0-cu129` albo nowszy driver.
