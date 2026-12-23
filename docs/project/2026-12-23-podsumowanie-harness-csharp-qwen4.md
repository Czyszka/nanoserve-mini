# Podsumowanie: harness C# (SWE-Sharp-Bench) z Qwen4 — materiał do dokumentacji

**Data:** 2026-12-23 (sesje 2026-12-14 → 2026-12-23)
**Zakres:** #52 — potok Qwen4 w Claude Code / Karotte + SWE-Sharp-Bench (C#),
bez Avalonii. Dokument zbiera fakty, liczby, artefakty i decyzje z całego
etapu przygotowania harnessu (przed LoRA/Etapem II).

## 1. Cel i stan wyjściowy

- Cel: zbudować deterministyczny, offline'owy harness C# do oceny agenta
  `claude-code` (Karotte) na zadaniach z prawdziwych zgłoszeń
  (SWE-Sharp-Bench), porównać Qwen4-35B-A3B-FP8 z modelami odniesienia
  (DeepSeek v4.1 Flash, docelowo Inkling) i dopiero po strojeniu harnessu
  rozważać LoRA.
- Maszyna: `ubuntusrv2`, 8×H200 NVL. Ścieżki: repo
  `~/working/nanoserve-mini`, perliczka `~/perliczka_proj/serving`,
  snapshoty `~/work/swe_sharp_snapshots`, dataset
  `~/work/prose/misc/SWE-Sharp-Bench`.
- Serwowanie (2026-12-22): Qwen4-35B-A3B-FP8 w `vllm/vllm-openai:qwen4`
  na GPU 4–7 jako **DP4×TP1** (Python frontend, `VLLM_USE_RUST_FRONTEND=0`
  dla `/v1/messages`), LiteLLM (`litellm-perliczka`) routuje
  `qwen4-35b-a3b`; DeepSeek `deepseek-v4.1-flash` na GPU 0–3; Inkling
  zatrzymany (na prośbę użytkownika nie przełączany).
- Proxy piaskownicy: stały kontener `agent-evals-proxy` na default bridge,
  nasłuchuje tylko `172.17.0.2:8100` (bez `0.0.0.0`, bez publikacji portu,
  bez reguł ufw), forwarding do `litellm-perliczka:4000`.
- Środowisko Karotte: obrazy offline z .NET SDK/runtime, pytania badawcze
  oddzielone od danych (student dostaje tylko `problem_statement` + czysty
  snapshot repo; sędzia dostaje `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS`
  z allowlisty; `patch`/`hints_text` nigdy nie trafiają do danych ucznia).

## 2. Co zbudowano (chronologicznie)

1. **Środowisko i walidacja datasetu (2026-12-14 → 16):**
   - szablon Karotte, uruchomienie `builtin`/`claude-code` na serwerze,
   - poprawka upstream harnessu SWE-Sharp-Bench (`misc/.../create_scripts.py`:
     zły warunek filtra i typo `AvaloniaUI__Avalonia`) — gold SWE-Sharp
     zaliczony **24/24** (12 serilog + 12 z próby),
   - notatka propozycji upstream: `docs/project/upstream-propozycje.md`.

2. **Kontrolowane dane i offline (2026-12-22):**
   - `serilog_manifest.json`: 12 zadań / 10 snapshotów codeload pinned po
     `base_commit` + sha256; allowlista pól; sędzia odtwarza patch ucznia
     względem zaufanego snapshotu (nie ufa `.git` ucznia), resetuje pliki
     testowe z `test_patch`, uruchamia `dotnet test` + TRX,
   - suita `serilog` w Karotte (12 zadań), obraz offline `.NET SDK 7/8`,
     walidacja: gold **12/12 = 1.0**, pusty **12/12 = 0.0** (`--network none`),
     e2e `claude-code` + DeepSeek = 1.0 (4/4, ~32 s); smoke Qwen4 = 1.0,
   - **pilot zamknięty**: `results/raw/2026-12-22_serilog_karotte/`,
     `docs/plans/2026-12-22-serilog-karotte-pilot.md`.

3. **Runner porównań + baseline (2026-12-22):**
   - `agent-evals/scripts/run_eval_matrix.py`: model × zadanie × powtórzenie,
     `--parallel`, resume, `--dry-run`, per-run katalogi transkryptów
     (naprawiony błąd: wspólny `/out` powodował usuwanie transkryptów przez
     sprzątanie uid 1000), sekret tylko z `LITELLM_MASTER_KEY`.
   - smoke `serilog-2116` Qwen4 = 1.0; próba `reasoning_effort=low` /
     `preserve_thinking=false` nie skróciła przebiegu (643 s, 106k output),
     wrócono do domyślnych.
   - **baseline serilog 12 × 1:** DeepSeek **9/12 (75%)**, Qwen4 **6/12
     (50%)**; Qwen4 ~4× więcej inputu/outputu i ~4,6× czas
     (`results/raw/2026-12-22_qwen4_csharp_eval/`).

4. **Rozszerzenie na 6 repo (2026-12-23):**
   - suita `swe_sharp`: autofac, moq, messagepack, polly, restsharp,
     spectreconsole (12 zadań, Avalonia wykluczona);
     `swe_sharp_manifest.json`, snapshoty, generyczny sędzia, obraz 11,5 GB
     (7 SDK, runtime 3.1/6/7/8, cache NuGet 4,7 GB); `karotte tasks list`
     = 24 zadania.
   - walidacja offline: gold **12/12 = 1.0**, pusty **12/12 = 0.0**
     (`results/raw/2026-12-22_swe_sharp_6repo/validation.md`).

5. **Baseline 24 zadania C# ×1 (2026-12-23):**

   | model | wszystkie 24 | serilog 12 | 6 nowych repo 12 | input | output | tool calls | avg czas |
   |---|---:|---:|---:|---:|---:|---:|---:|
   | deepseek-v4.1-flash | **15/24 (62,5%)** | 9/12 | 6/12 | 26,6 mln | 354k | 619 | 131 s |
   | qwen4-35b-a3b | **12/24 (50%)** | 6/12 | 6/12 | 124,5 mln | 1,37 mln | 1601 | 540 s |

   - Na 12 nowych zadaniach **oba modele mają identyczny wynik 6/12** (te same
     6 zaliczonych i te same 6 niezaliczonych).
   - Koszt Qwen4: ~4,7× input, ~3,9× output, ~2,6× tool-calle, ~4,1× czas.

6. **Strojenie harnessu (2026-12-23, bez reasoning-effort z uwagi na wcześniejszy test):**
   - **Eksperyment 1 — kontekst/kompaktacja** `--context-tokens 200000
     --auto-compact-window 160000`: podzbiór 4 zadań, wynik **2/4** (te same
     co baseline), przebiegi dłuższe (messagepack-2056 3206 s vs 1335 s,
     serilog-1955 1328 s vs 833 s) → wycofane.
   - **Eksperyment 2 — instrukcja** („uruchom `dotnet build`/`dotnet test`,
     nie edytuj testów”): **2/4**, 3/4 przebiegi dłuższe, bez poprawy → wycofane.
   - Wyniki: `results/raw/2026-12-23_qwen4_tuning/NOTES.md` (+ katalogi
     `..._ctx200k`, `..._instr`).

7. **Diagnoza 12 porażek Qwen4 (2026-12-23):**
   - `results/raw/2026-12-23_qwen4_failure_diagnosis/NOTES.md`.
   - To nie błąd sędziego: porażki to compile-errory ukrytego `test_patch` lub
     rzeczywiste failed testy.
   - Dominujący wzorzec: **hidden test patch wymaga dokładnego kontraktu API
     lub zachowania spoza `problem_statement`** — sygnatury konstruktorów
     (`PropertyValueConverter` 7 arg.), nazwy eventów/klas
     (`MinimumLevelChanged`, `FailureAwareBatchScheduler`), typy
     (`ActivityTraceId` vs `string`), walidacja `AddHeader` w restsharp,
     polityka `--version` w spectre.
   - 9 z 12 porażek wspólnych z DeepSeekiem (te same testy) — cecha zadań,
     nie różnica jakości modeli; 3 porażki tylko Qwen4 (`serilog-1906`,
     `1908`, `1955`) to również nietrafienie złotego API.
   - W `messagepack-2057` Qwen4 zobaczył we własnym biegu 5 failed testów
     i zadeklarował sukces.

8. **Filtr zadań API-ambiguous (2026-12-23):**
   - `agent-evals/task_filter.json` wyklucza 7 z 24: `serilog-1890`,
     `serilog-1906`, `serilog-1908`, `serilog-1955`, `serilog-2055`,
     `restsharp-2241`, `spectreconsole-1531`.
   - `run_eval_matrix.py` domyślnie je pomija, `--include-excluded`
     przywraca.
   - Na 17 pozostałych: **DeepSeek 12/17 (70,6%) i Qwen4 12/17 (70,6%)**,
     te same 5 porażek (autofac-1451, messagepack-2056, messagepack-2057,
     polly-2164, serilog-1903) — filtr usuwa różnice z niejednoznacznych
     kontraktów API.

9. **Walidacja pozostałych 85 zadań (2026-12-23):**
   - dodano do manifestu **83 zadania** (2 zadania EF Core `34832`/`34052`
     mają puste listy testów w datasecie → nie da się ocenić); 81 nowych
     snapshotów codeload, 92 paczki z gold/test patchy w `extra_packages`.
   - walidacja offline (`--network none`, obraz `karotte:latest`):
     **80/80 użytecznych gold = 1.0, 80/80 empty = 0.0**.
   - wyłączone 3 niedziałające: `polly-1472` (gold NU1010, empty=1.0),
     `efcore-28261`, `efcore-33106` (testy Cosmos pomijane/nieprzechodzące
     offline — brak emulatora).
   - stan końcowy suite: **104 zadania** (12 serilog + 92 swe_sharp; 87
     snapshotów swe_sharp); domyślny runner z 7-zadaniowym filtrem → 97 zadań.
   - obraz: **41,6 GB** (SDK 7.0.200/8.0.300 w `/usr/share/dotnet`, SDK
     9.0.100 w osobnym `/usr/share/dotnet9` + wrapper `dotnet` dla
     `global.json` 9.x, cache NuGet).
   - wyniki: `results/raw/2026-12-23_swe_sharp_85/validation.md`,
     `validation_gold.json`, `validation_empty.json`,
     `validation_summary.json`; plan zamknięty
     `docs/plans/2026-12-23-walidacja-csharp-85.md`.
   - per repo (nowe zadania): autofac 4/4, benchmarkdotnet 8/8,
     cleanarchitecture 3/3, csvhelper 1/1, efcore 5/5, imagesharp 8/8,
     jellyfin 3/3, messagepack 16/16, moq 2/2, ocelot 4/4, polly 11/11,
     restsharp 3/3, spectreconsole 8/8, stackexchangeredis 3/3,
     terminalgui 1/1 (gold=1, empty=0).

## 3. Zmiany techniczne warte odnotowania

- **Anty-leak / kontrola danych:** manifest + allowlista pól + sha256
  snapshotów; `patch`/`hints_text` nigdy w `root_data`; świeży syntetyczny
  commit bazowy bez historii/remote; sędzia odtwarza patch ucznia z
  zaufanego snapshotu i ignoruje `.git` ucznia.
- **Offline:** `NuGet.Config` z `<clear/>`, build-time restore cache,
  testy `--no-restore` i `docker run --network none`; build-time seeding
  `Microsoft.NETCore.App.Ref` (NU1213 DotnetPlatform), runtime 3.1.32 +
  libssl1.1 dla Moq, `extra_packages` dla wersji podnoszonych przez gold.
- **CRLF:** `scoring_script.py` używa `git apply --ignore-whitespace`
  (CsvHelper ma pliki CRLF, patch datasetu LF).
- **Submoduły:** do snapshotów ImageSharp dołączono pinned
  `shared-infrastructure` (sha256 w manifeście; źródło
  `~/work/swe_sharp_submodules`).
- **Duże repo:** per-task projekt testowy zamiast całego solution tam, gdzie
  test patch/F2P wskazuje jeden projekt (ImageSharp, Jellyfin, BenchmarkDotNet,
  EF Core); `restore_swe_sharp_cache.py` restauruje wszystkie kombinacje
  `(snapshot, solution, flagi)` — Jellyfin ma 2 projekty na jednym snapshocie.
- **`warm_extra_packages.py`:** batche wielu wersji tej samej paczki
  (`NoWarn=NU1605`, `TreatWarningsAsErrors=false`).
- **`imagesharp-2066`:** `--framework=netcoreapp3.1` (projekt nie targetuje
  net6; runtime 3.1 jest w obrazie).
- **Testy harnessu:** `agent-evals` — **100 passed**, `ruff` OK.

## 4. Ważniejsze pliki / artefakty

| obszar | ścieżka |
|---|---|
| plan nadrzędny | `docs/plans/2026-12-11-qwen4-claude-code-potok.md` |
| plan kroku 0 | `docs/plans/2026-12-22-qwen4-csharp-harness-krok0.md` |
| plan walidacji 85 | `docs/plans/2026-12-23-walidacja-csharp-85.md` (closed) |
| pilot serilog | `docs/plans/2026-12-22-serilog-karotte-pilot.md` (closed) |
| stan operacyjny | `docs/operations/agent-state.md` (#52) |
| propozycje upstream | `docs/project/upstream-propozycje.md` |
| domyślny filtr | `agent-evals/task_filter.json` |
| manifesty | `agent-evals/serilog_manifest.json`, `agent-evals/swe_sharp_manifest.json` |
| runner | `agent-evals/scripts/run_eval_matrix.py` |
| sędzia generic | `agent-evals/src/environment/tasks/swe_sharp/scoring_script.py` |
| przygotowanie danych | `agent-evals/scripts/prepare_{serilog,swe_sharp}_data.py` |
| cache/warm | `agent-evals/scripts/restore_swe_sharp_cache.py`, `warm_extra_packages.py` |
| baseline 24 | `results/raw/2026-12-22_qwen4_csharp_eval/` (NOTES.md, summary.*, runs.jsonl) |
| 6 repo walidacja | `results/raw/2026-12-22_swe_sharp_6repo/validation.md` |
| strojenie | `results/raw/2026-12-23_qwen4_tuning/NOTES.md` |
| diagnoza + filtr | `results/raw/2026-12-23_qwen4_failure_diagnosis/NOTES.md` |
| walidacja 85 | `results/raw/2026-12-23_swe_sharp_85/validation.md` |
| serwer perliczki | `~/perliczka_proj/serving/` (`docker-compose.yml`, `litellm-config.yaml`, `agent-evals-proxy.py`) |

## 5. Otwarte / następne kroki

- Decyzja: czy 80 nowych (zwalidowanych) zadań wchodzi do domyślnych
  porównań (obecny `task_filter.json` wyklucza tylko 7 starych
  API-ambiguous; nowe nie były jeszcze oceniane modelami pod kątem
  niejednoznaczności).
- Powtórzenia 5× na wybranym zestawie (na razie odłożone na prośbę
  użytkownika — czas).
- Patche harnessu jako utrzymywany artefakt / ewentualny upstream do
  `microsoft/prose` (`docs/project/upstream-propozycje.md`).
- Dopiero po decyzji o harnessie: Etap II — LoRA/destylacja Qwen4.
- Obraz 41,6 GB — ewentualne późniejsze odchudzenie (SDK/cache) do
  decyzji przy dystrybucji.

## 6. Komendy reprodukcyjne (najważniejsze)

```bash
# runner macierzy (domyślnie pomija 7 zadań z task_filter.json)
cd agent-evals
export LITELLM_MASTER_KEY=$(grep -E '^LITELLM_MASTER_KEY=' ~/perliczka_proj/serving/.env | cut -d= -f2-)
uv run --frozen python scripts/run_eval_matrix.py \
  --models qwen4-35b-a3b,deepseek-v4.1-flash \
  --tasks <id,id,...> --repeats 1 --parallel 2 \
  --out-dir ../results/raw/<data>_eval

# walidacja sędziego offline w obrazie
docker run --rm --network none \
  -v "$PWD/../results/raw/<data>_swe_sharp_85:/val" \
  -v ~/work/prose/misc/SWE-Sharp-Bench/harness/data/tasks/swe-sharp-bench.json:/tmp/dataset.json:ro \
  karotte:latest bash -lc \
  'cd /root && .venv/bin/python /val/validate_judge.py \
    --dataset /tmp/dataset.json --mode gold|empty --instances <ids> --out /val/out.json'
```

## 7. Spostrzeżenia z pracy nad zadaniami C# w Karotte

Poniższe uwagi zebrano przy uruchamianiu 104 zadań i 48 przebiegów baseline;
są to obserwacje techniczne z integracji, nie lista zarzutów.

1. **Izolacja artefaktów per przebieg.** Przy równoległych przebiegach
   dzielących katalog montowany do `/out` sprzątanie plików po stronie sędziego
   (pliki uid 1000) usuwało transkrypty innych przebiegów. Pomogło nadanie
   każdemu przebiegowi własnego katalogu `transcripts/<model>/<task>_r<N>/`
   (`--transcript-file`). Warto, aby domyślny kontrakt przechowywania wyników
   wprost wymuszał izolację per-run albo dokumentował to jako wymóg dla
   orkiestratorów równoległych.

2. **Zadania wieloprojektowe (solution vs pojedynczy projekt).** W repo C#
   jeden `test_patch` często dotyka kilku projektów testowych (np. EF Core
   33106 — 4 projekty, Jellyfin ma dwa różne projekty testowe na tym samym
   snapshocie), a rekord zadania ma jedno `solution` + `test_args`. Dla dużych
   solution uruchomienie całości jest wolne, więc wybieraliśmy projekt
   zawierający oczekiwane testy; cache restore trzeba było zmienić z „raz na
   snapshot” na wszystkie kombinacje `(snapshot, solution, flagi)`.
   Elastyczne pole z listą projektów/komend testowych (lub custom test
   command) uprościłoby takie przypadki i skróciło czas budowy/testu.

3. **Dobór SDK / toolchaina.** Pole `sdk` w konfiguracji zadania jest
   informacyjne, a `dotnet` pochodzi z obrazu. Gdy w jednym
   `/usr/share/dotnet` jest wiele SDK, `global.json` z
   `rollForward: latestMajor/latestFeature` wybiera najwyższą zainstalowaną
   wersję; dodanie SDK 9 do wspólnego roota zmieniłoby wybór dla starszych
   zadań (EF Core/Polly). Rozwiązaniem był osobny `/usr/share/dotnet9` i
   wrapper wybierający go tylko dla `global.json` z wersją 9.x
   (CleanArchitecture-918, `net9.0`). Warto rozważyć task-level wybór
   toolchaina/roota SDK albo udokumentowaną politykę wielu SDK w obrazie.

4. **Sieć runtime docker a lokalne endpointy modeli.** Kontener
   `--runtime docker` startuje na domyślnym bridge i nie widzi hosta ani
   sąsiedniego kontenera LiteLLM (`perliczka_net`) bez dodatkowej konfiguracji.
   U nas działa stały sidecar `agent-evals-proxy` (`172.17.0.2:8100`, ruch
   kontener→kontener, bez `0.0.0.0`, bez publikacji portu, bez reguł ufw).
   Przydatna byłaby konfigurowalna sieć/`--add-host` (lub wsparcie
   lokalnych endpointów OpenAI-compatible) oraz opcja `internal` network dla
   twardego offline — przy zachowaniu obecnych zabezpieczeń studenta
   (firewall uid + canary check).

5. **Cache offline, rozmiar obrazu i czas przebudowy.** Obraz z 104 zadaniami
   C# urósł z 11,5 GB do 41,6 GB (SDK, snapshoty, cache NuGet — głównie
   EFCore/Jellyfin/ImageSharp/Ocelot). `COPY root_data` przed restore
   powoduje, że każda zmiana manifestu/zadania unieważnia warstwę restore
   wszystkich snapshotów i wydłuża rebuild. Pomogłyby: cache mounty BuildKit,
   rozdzielenie restore per repo lub możliwość montowania snapshotów/cache
   bez przebudowy obrazu. Przy okazji: `warm_extra_packages.py` musi
   obsługiwać wiele wersji tej samej paczki (osobne batche, `NoWarn=NU1605`),
   a pakiety DotnetPlatform (`Microsoft.NETCore.App.Ref`) wymagają
   bezpośredniego seedowania (NU1213).

6. **CRLF w repo vs patch z datasetu.** CsvHelper ma pliki CRLF, a `test_patch`
   z datasetu jest znormalizowany do LF — zwykłe `git apply` zwracało
   `patch does not apply`. Sędzia używa teraz
   `git apply --ignore-whitespace`; normalizacja EOL w przygotowaniu danych
   albo domyślne `--ignore-whitespace` w graderze uczyniłoby to niewrażliwym
   na różnice końców linii.

7. **Orkiestracja równoległa.** `karotte run` nie ma wbudowanej macierzy
   model × zadanie × powtórzenie; zewnętrzny runner potrzebował własnej
   numeracji portów WebSocket (`--websocket-port-base`), resume, `--dry-run`
   i wspólnego zapisu JSONL. Przy 4 równoległych kontenerach wystąpił chwilowy
   ENOSPC na `/tmp` (2× działało stabilnie). Automatyczne przydzielanie
   portów, jawne per-run katalogi i limit równoległości/disk guard po stronie
   narzędzia uprościłyby takie przebiegi.

8. **Wzorzec kontrolowanych danych zadania.** Podział `student`
   (`problem_statement`) vs `judge` (`base_commit`, `test_patch`,
   `FAIL_TO_PASS`, `PASS_TO_PASS`), allowlista pól, pinned snapshoty z sha256
   i `ProtectedStore` sprawdził się na 104 zadaniach z jednym generycznym
   sędzią SWE-Sharp. Kompletny przykład repo-level (C#, `base_commit`,
   testy ukryte, offline NuGet, walidacja gold/empty) byłby wartościowym
   uzupełnieniem obecnego szablonu C# w Karotte.
