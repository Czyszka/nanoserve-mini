# Propozycje wkładu upstream (Karotte / SWE-Sharp-Bench)

**Status:** notatka z 2026-12-22 — do pogłębionej analizy w osobnej sesji.
Nic nie zostało wysłane do repozytoriów zewnętrznych.

## 1. `microsoft/prose` — bugfix harnessu SWE-Sharp-Bench (najmocniejszy kandydat)

- **Problem:** w `misc/SWE-Sharp-Bench/harness/swe_sharp_bench/create_scripts.py`
  warunek `if 'dotnet' in instance:` nigdy nie jest prawdziwy (`instance` to
  dict z kluczami m.in. `repo`), więc `eval.sh` po `--filter` dostaje ścieżki
  plików `.cs` z `test_patch` zamiast filtra testów → `MSB1008`.
  Przy okazji typo na liście wyjątków: `AvaloniaUI__Avalonia` zamiast
  `AvaloniaUI/Avalonia`.
- **Dowód:** patch
  `results/raw/2026-12-16_agent_evals_env/swe-sharp-bench-harness-fix.patch`;
  po poprawce gold **24/24** (`results/raw/2026-12-22_agent_evals_gold/`:
  12 `serilog` + 12 z 6 innych repozytoriów), wcześniej gold `serilog-2116`
  niezaliczony.
- **Zakres PR:** dwa hunk-i w jednym pliku: warunek
  `instance.get("repo") in MAP_REPO_VERSION_TO_SPECS_CS` + poprawka nazwy repo.
- **Do sprawdzenia przed PR:** czy issue/PR już nie istnieje; czy patch
  rebazuje się na aktualny `main`; czy w kodzie nie ma innych warunków
  `'dotnet' in instance`; czy repo ma testy/pre-commit, których trzeba użyć.

## 2. `preferencemodel/karotte` — obsługa sieci docker / lokalnego proxy

- **Obserwacja:** `engine_runtime.py` buduje `docker run` bez opcji
  `--network` / `--add-host` (`run_command`), więc piaskownica ląduje na
  domyślnym bridge. Kontener z bridge nie widzi `host:8100` ani
  `litellm-perliczka:4000` (timeout — hostowy firewall); dopiero sieć
  użytkownika (`perliczka_net`) daje połączenie. Obejście u nas: stały
  sidecar `agent-evals-proxy` (skrypt w `serving/perliczka/agent-evals-proxy.py`,
  ruch kontener→kontener, bez `0.0.0.0` i bez reguł ufw).
- **Kandydat na issue/PR:** flaga `--network` (lub env/config
  `KAROTTE_DOCKER_NETWORK`) do `karotte run --runtime docker`, ewentualnie
  `--add-host` lub wsparcie dla lokalnych, OpenAI-compatible serwerów modeli;
  opcjonalnie `internal` network dla twardego offline. Student i tak jest
  odcinany przez firewall Karotte (`KAROTTE_PROXY_URL` + canary check).
- **Do sprawdzenia:** czy maintainerzy chcą takiej opcji (design CLI vs
  run_config vs env); brak w `engine_runtime.py`/`cli` w 3.0.176; istniejące
  testy runtime'u; wpływ na gVisor/podman.
- **Materiał:** `results/raw/2026-12-22_agent_evals_gold/network_probe.txt`,
  `proxy_container.txt`; nasz skrypt jest host-specific — do upstreamu nadaje
  się raczej kod + testy niż skrypt.

## 3. `preferencemodel/karotte` — przykład/template zadania repo C# + offline NuGet

- **Stan:** `templates/language-toolchains` ma już `Language.CSHARP` (dotnet
  SDK 10.0.302, `NUGET_PACKAGES`, hardening `dotnet`), więc sam toolchain C#
  istnieje. Brakuje repo-level przykładu w stylu SWE-Sharp-Bench: repo na
  `base_commit`, `test_patch`, `FAIL_TO_PASS`/`PASS_TO_PASS`, offline NuGet
  w obrazie, judge `dotnet test`.
- **Materiał (po pilocie `serilog/serilog` w Karotte, §2c planu #52):**
  zadanie `serilog-2116` / 12 zadań serilog, obraz z SDK + cache NuGet,
  skrypt sędziego, instrukcje; zweryfikowany gold 12/12.
- **Do sprawdzenia:** per-repo wersje SDK (Karotte pinuje jeden SDK 10) vs
  cache NuGet; licencja danych zadań; czy to dobry `example` w templates,
  czy osobny PR; zależny od ukończenia pilota.

## Kolejność

1. PR/doc do `prose` — mały, niezależny, gotowy patch i dowód.
2. Issue w `karotte` (sieć/lokalny model) — najpierw minimalne repro i pytanie
   o kierunek, potem PR.
3. Szablon C# w `karotte` — dopiero po pilocie serilog.

Przy publikacji: nie wklejać hostowych informacji ani sekretów; sanitizować
ścieżki i dane środowiskowe.
